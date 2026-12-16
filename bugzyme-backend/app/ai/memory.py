
import logging
import os
import re
from threading import Lock

from sqlalchemy.orm import Session

from app.models import UserMemory
from app.ai.provider_controls import sanitize_provider_text
from app.ai.cloud_inference import (
    EmbeddingBatch, EmbeddingProfile, get_cloud_inference, inference_mode,
)
from app.ai.provider_controls import AIProviderConsentRequired, AIProviderUnavailable

logger = logging.getLogger(__name__)


EMBEDDING_MODEL_NAME = (
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
RERANKER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Similarity values are model-dependent. Tune this threshold using
# your own retrieval tests rather than treating it as universal.
DEFAULT_MIN_SIMILARITY = 0.30


# ---------------------------------------------------------
# MODELS (lazy, CPU-only; no heavyweight import at startup)
# ---------------------------------------------------------

_EMBEDDING_MODEL = None
_RERANKER_MODEL = None
_MODEL_LOCK = Lock()


def _is_heavy_ml_enabled() -> bool:
    """Preserve production semantic AI by default; allow an explicit low-memory mode."""
    return inference_mode() == 'local' and os.getenv("ENABLE_HEAVY_AI", "true").strip().lower() in {"true", "1", "yes"}


def get_embedding_model():
    """Load the embedding model on first use, or return None when disabled."""
    global _EMBEDDING_MODEL
    if not _is_heavy_ml_enabled():
        return None
    with _MODEL_LOCK:
        if _EMBEDDING_MODEL is None:
            try:
                from sentence_transformers import SentenceTransformer

                options = {'device': 'cpu'}
                if os.getenv('LOCAL_EMBEDDING_REVISION'):
                    options['revision'] = os.environ['LOCAL_EMBEDDING_REVISION']
                _EMBEDDING_MODEL = SentenceTransformer(EMBEDDING_MODEL_NAME, **options)
            except Exception as exc:
                logger.warning("Embedding model unavailable: %s", exc)
                return None
    return _EMBEDDING_MODEL


def get_reranker_model():
    """Load the reranker model on first use, or return None when disabled."""
    global _RERANKER_MODEL
    if not _is_heavy_ml_enabled():
        return None
    with _MODEL_LOCK:
        if _RERANKER_MODEL is None:
            try:
                from sentence_transformers import CrossEncoder

                options = {'device': 'cpu'}
                if os.getenv('LOCAL_RERANK_REVISION'):
                    options['revision'] = os.environ['LOCAL_RERANK_REVISION']
                _RERANKER_MODEL = CrossEncoder(RERANKER_MODEL_NAME, **options)
            except Exception as exc:
                logger.warning("Reranker model unavailable: %s", exc)
                return None
    return _RERANKER_MODEL


# ---------------------------------------------------------
# EMBEDDINGS
# ---------------------------------------------------------

def generate_embedding(text: str) -> list[float] | None:
    """Legacy local column only. Cloud vectors must never be written here."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Text cannot be empty.")

    model = get_embedding_model()
    if model is None:
        return None

    try:
        embedding = model.encode(
            text.strip(),
            normalize_embeddings=True,
        )
        return embedding.tolist()
    except Exception as exc:
        logger.warning("Embedding generation failed: %s", exc)
        return None


# ---------------------------------------------------------
# MEMORY STORAGE
# ---------------------------------------------------------

def save_memory(
    db: Session,
    user_id: int,
    memory_text: str,
    memory_type: str = "general",
    confidence: float = 0.8,
    source_message_id: int | None = None,
) -> UserMemory:
    """Save a memory for one user, avoiding exact duplicates."""

    if not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("user_id must be a positive integer.")

    if not isinstance(memory_text, str) or not memory_text.strip():
        raise ValueError("Memory text cannot be empty.")

    if not 0.0 <= confidence <= 1.0:
        raise ValueError("confidence must be between 0 and 1.")

    if not isinstance(memory_type, str) or not memory_type.strip():
        raise ValueError("memory_type cannot be empty.")

    normalized_text = memory_text.strip()

    existing_memory = (
        db.query(UserMemory)
        .filter(
            UserMemory.user_id == user_id,
            UserMemory.memory_text.ilike(normalized_text),
        )
        .first()
    )

    if existing_memory:
        if source_message_id is not None and existing_memory.source_message_id is None:
            existing_memory.source_message_id = source_message_id
            db.commit()
        return existing_memory

    embedding = generate_embedding(normalized_text)

    memory = UserMemory(
        user_id=user_id,
        memory_text=normalized_text,
        memory_type=memory_type.strip().lower(),
        confidence=confidence,
        source_message_id=source_message_id,
        embedding=embedding,
    )

    try:
        db.add(memory)
        db.commit()
        db.refresh(memory)
        return memory
    except Exception:
        db.rollback()
        raise


def extract_and_save_opt_in_memories(db: Session, user, messages) -> int:
    """Extract a small set of durable, non-sensitive memories after consent."""
    if not getattr(user, "ai_memory_enabled", False):
        return 0

    cursor = user.ai_memory_processed_through_message_id
    new_own_messages = [
        item for item in messages
        if item.get("sender_id") == user.id
        and (cursor is None or item.get("message_id", 0) > cursor)
        and item.get("content", "").strip()
    ]
    if not new_own_messages:
        return 0
    batch = new_own_messages[:30]

    # Do not retain inferred behavior, relationship labels, or sensitive facts.
    eligible_types = {"preference", "interest", "communication_style", "goal", "project"}
    from app.ai.extraction import extract_memories

    transcript = "\n".join(
        f"You: {sanitize_provider_text(item['content'])}" for item in batch
    )
    extracted = extract_memories(transcript)
    source_message_id = max(item["message_id"] for item in batch)
    saved = 0
    for item in extracted:
        memory_type = item.get("memory_type")
        confidence = item.get("confidence", 0)
        if memory_type not in eligible_types or confidence < 0.7:
            continue
        save_memory(
            db, user.id, item.get("memory_text", ""), memory_type,
            confidence, source_message_id=source_message_id,
        )
        saved += 1
    user.ai_memory_processed_through_message_id = source_message_id
    db.add(user)
    db.commit()
    return saved


# ---------------------------------------------------------
# TOPIC DETECTION
# ---------------------------------------------------------

TOPIC_KEYWORDS = {
    "sports": [
        "sport", "sports", "football", "soccer", "cricket",
        "badminton", "basketball", "tennis", "volleyball",
        "hockey", "swimming", "athletics", "chess",
        "table tennis", "running", "cycling",
    ],
    "music": [
        "music", "song", "songs", "singing", "singer",
        "indie music", "pop music", "rock music",
        "classical music", "playlist", "playlists",
    ],
    "travel": [
        "travel", "travelling", "traveling", "trip", "trips",
        "holiday", "holidays", "vacation", "vacations",
        "exploring places",
    ],
    "food": [
        "food", "cooking", "cuisine", "restaurant",
        "restaurants", "foodie", "baking", "coffee",
        "cafe", "cafes", "café", "cafés",
    ],
    "movies": [
        "movie", "movies", "film", "films", "cinema",
        "sitcom", "sitcoms", "tv show", "tv shows",
        "web series",
    ],
    "reading": [
        "reading", "read books", "books", "novels",
        "fiction", "nonfiction",
    ],
    "technology": [
        "technology", "tech", "programming", "coding",
        "artificial intelligence", "machine learning",
        "software development",
    ],
    "career": [
        "career", "job", "jobs", "profession",
        "career goals", "professional goals",
    ],
}

# Words indicating that the user is asking about personal interests.
INTEREST_WORDS = [
    "interest", "interests", "hobby", "hobbies",
    "like", "likes", "enjoy", "enjoys",
    "favorite", "favourite", "prefer", "preferences",
]


def contains_keyword(text: str, keywords: list[str]) -> bool:
    """Match complete words or phrases, ignoring case."""

    text = text.casefold()

    for keyword in keywords:
        pattern = (
            r"(?<!\w)"
            + re.escape(keyword.casefold())
            + r"(?!\w)"
        )

        if re.search(pattern, text):
            return True

    return False


def detect_topic(query: str) -> str | None:
    """Identify a specific topic mentioned in the query."""

    for topic, keywords in TOPIC_KEYWORDS.items():
        if contains_keyword(query, keywords):
            return topic

    return None


def memory_matches_topic(memory_text: str, topic: str) -> bool:
    """Check whether the actual memory text mentions the topic."""

    keywords = TOPIC_KEYWORDS.get(topic, [])
    return contains_keyword(memory_text, keywords)


# ---------------------------------------------------------
# SEMANTIC MEMORY SEARCH
# ---------------------------------------------------------

def _stem(term: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(term) > 4 and term.endswith(suffix):
            return term[: -len(suffix)]
    return term


def _search_memories_without_embeddings(
    db: Session, user_id: int, query: str, limit: int, min_similarity: float
) -> list[dict]:
    """Lightweight, user-scoped text search used when heavy ML is disabled."""
    lowered = query.casefold()
    terms = {_stem(term) for term in re.findall(r"\w+", lowered) if len(term) > 2}
    preference_query = contains_keyword(lowered, ("prefer", "style", "communicat", "like"))
    rows = (
        db.query(UserMemory)
        .filter(UserMemory.user_id == user_id)
        .order_by(UserMemory.created_at.desc(), UserMemory.id.desc())
        .limit(100)
        .all()
    )
    results = []
    for memory in rows:
        memory_terms = {
            _stem(term)
            for term in re.findall(r"\w+", (memory.memory_text or "").casefold())
            if len(term) > 2
        }
        overlap = len(terms & memory_terms)
        category_match = preference_query and memory.memory_type in {
            "preference", "communication_style"
        }
        if not overlap and not category_match:
            continue
        score = round(
            min(1.0, overlap / max(len(terms), 1) + (0.3 if category_match else 0.0)),
            4,
        )
        if score < min_similarity:
            continue
        results.append({
            "id": memory.id,
            "memory_text": memory.memory_text,
            "memory_type": memory.memory_type,
            "confidence": memory.confidence,
            "similarity": score,
            "created_at": memory.created_at,
        })
        if len(results) >= limit:
            break
    return results


def _search_cloud_memories(db, user_id, query, limit):
    """Re-embed bounded user-scoped text; never compare legacy stored vectors."""
    # A model-specific quality gate prevents reusing the old 0.30 threshold.
    if os.getenv('CLOUDFLARE_QUALITY_VALIDATED', 'false').lower() != 'true':
        return _search_memories_without_embeddings(db, user_id, query, limit, DEFAULT_MIN_SIMILARITY)
    try:
        from app.ai.provider_controls import assert_provider_consent
        assert_provider_consent()
        threshold = float(os.environ['CLOUDFLARE_MIN_SIMILARITY'])
        if not -1 <= threshold <= 1:
            raise ValueError('Invalid cloud similarity threshold')
        rows = (
            db.query(UserMemory).filter(UserMemory.user_id == user_id)
            .order_by(UserMemory.created_at.desc(), UserMemory.id.desc()).limit(100).all()
        )
        if not rows:
            return []
        client = get_cloud_inference()
        batch = client.embed([query] + [row.memory_text for row in rows], scope=f'user:{user_id}')
        query_batch = EmbeddingBatch(batch.profile, batch.vectors[:1])
        scores = query_batch.similarities(EmbeddingBatch(batch.profile, batch.vectors[1:]))
        results = [dict(id=row.id, memory_text=row.memory_text, memory_type=row.memory_type,
                        confidence=row.confidence, similarity=round(score, 4), created_at=row.created_at,
                        embedding_profile=batch.profile.identity, _ai_scope=f'user:{user_id}')
                   for row, score in zip(rows, scores) if score >= threshold]
        return sorted(results, key=lambda row: (-row['similarity'], row['id']))[:limit]
    except (AIProviderUnavailable, AIProviderConsentRequired, ValueError, KeyError):
        # Do not log exception bodies: provider responses may contain private text.
        return _search_memories_without_embeddings(db, user_id, query, limit, DEFAULT_MIN_SIMILARITY)


def _search_local_memories(db, user_id, query, limit, min_similarity):
    """Recompute a single local model space; legacy vectors have no provenance."""
    model = get_embedding_model()
    if model is None:
        return _search_memories_without_embeddings(db, user_id, query, limit, min_similarity)
    rows = (
        db.query(UserMemory).filter(UserMemory.user_id == user_id)
        .order_by(UserMemory.created_at.desc(), UserMemory.id.desc()).limit(100).all()
    )
    if not rows:
        return []
    try:
        vectors = model.encode([query] + [row.memory_text for row in rows], normalize_embeddings=True, batch_size=8)
        profile = EmbeddingProfile(EMBEDDING_MODEL_NAME, os.getenv('LOCAL_EMBEDDING_REVISION', 'pretrained-config'), 'pretrained-config')
        batch = EmbeddingBatch(profile, tuple(tuple(float(x) for x in row) for row in vectors))
        scores = EmbeddingBatch(profile, batch.vectors[:1]).similarities(EmbeddingBatch(profile, batch.vectors[1:]))
        result = [dict(id=row.id, memory_text=row.memory_text, memory_type=row.memory_type,
                       confidence=row.confidence, similarity=round(score, 4), created_at=row.created_at,
                       embedding_profile=profile.identity)
                  for row, score in zip(rows, scores) if score >= min_similarity]
        return sorted(result, key=lambda row: (-row['similarity'], row['id']))[:limit]
    except (ValueError, RuntimeError):
        return _search_memories_without_embeddings(db, user_id, query, limit, min_similarity)


def search_memories(
    db: Session,
    user_id: int,
    query: str,
    limit: int = 10,
    min_similarity: float = DEFAULT_MIN_SIMILARITY,
) -> list[dict]:
    """
    Retrieve semantically similar memories for one user.

    The threshold removes weak matches. Topic-specific filtering
    is performed later by rerank_memories().
    """

    if not isinstance(user_id, int) or user_id <= 0:
        raise ValueError("user_id must be a positive integer.")

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if limit < 1:
        raise ValueError("Limit must be at least 1.")

    if not -1.0 <= min_similarity <= 1.0:
        raise ValueError("min_similarity must be between -1 and 1.")

    if inference_mode() == 'cloudflare':
        return _search_cloud_memories(db, user_id, query.strip(), limit)

    return _search_local_memories(db, user_id, query.strip(), limit, min_similarity)


# ---------------------------------------------------------
# MEMORY RERANKING
# ---------------------------------------------------------

def rerank_memories(
    memories: list[dict],
    query: str,
    top_k: int = 5,
) -> list[dict]:
    """
    Rerank candidate memories.

    When a query identifies a specific topic, only memories whose
    text matches that topic can receive intent_match=1.

    For general queries, semantic relevance is used without
    automatically claiming a specific topic match.
    """

    if not memories or not isinstance(query, str) or not query.strip():
        return []

    if top_k < 1:
        return []

    query = query.strip()
    target_topic = detect_topic(query)
    asks_about_interests = contains_keyword(query, INTEREST_WORDS)

    # Deduplicate candidate memories.
    unique_memories = []
    seen_texts = set()

    for memory in memories:
        if not isinstance(memory, dict):
            continue

        text = memory.get("memory_text")

        if not isinstance(text, str) or not text.strip():
            continue

        normalized_text = text.strip().casefold()

        if normalized_text in seen_texts:
            continue

        seen_texts.add(normalized_text)
        unique_memories.append(memory)

    if not unique_memories:
        return []

    # For a specific topic query, discard candidates that do not
    # mention that topic before running the more expensive reranker.
    if target_topic is not None and asks_about_interests:
        unique_memories = [
            memory
            for memory in unique_memories
            if memory_matches_topic(
                memory["memory_text"],
                target_topic,
            )
        ]

    if not unique_memories:
        return []

    scores = [float(item.get("similarity", 0.0)) for item in unique_memories]
    mode = inference_mode()
    model = get_reranker_model() if mode == 'local' else None
    if mode == 'cloudflare' and os.getenv('CLOUDFLARE_QUALITY_VALIDATED', 'false').lower() == 'true':
        scopes = {item.get('_ai_scope') for item in unique_memories}
        if len(scopes) == 1 and None not in scopes:
            try:
                scores = get_cloud_inference().rerank(query, [item['memory_text'] for item in unique_memories], scope=scopes.pop())
            except (AIProviderUnavailable, AIProviderConsentRequired):
                pass  # Stable similarity order, no local heavyweight fallback.
    elif model is not None:
        pairs = [
            [query, memory["memory_text"].strip()]
            for memory in unique_memories
        ]
        scores = model.predict(pairs)

    reranked = []

    for memory, score in zip(unique_memories, scores):
        item = memory.copy()
        item["rerank_score"] = float(score)

        if target_topic is not None:
            topic_match = memory_matches_topic(
                item["memory_text"],
                target_topic,
            )
            intent_match = topic_match
        elif asks_about_interests:
            intent_match = (
                item.get("memory_type") == "interest"
            )
        else:
            # No specific topic was detected. Keep the candidate
            # available, but do not falsely mark its intent as matched.
            intent_match = False

        item["intent_match"] = int(intent_match)

        item["final_score"] = (
            int(intent_match),
            float(score),
            float(item.get("similarity", 0.0)),
        )

        reranked.append(item)

    reranked.sort(
        key=lambda item: item["final_score"],
        reverse=True,
    )

    return reranked[:top_k]
