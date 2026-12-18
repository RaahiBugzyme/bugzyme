"""Phase 5 regression tests for opt-in, low-memory AI loading."""

import re
import sys
import types
import uuid

from app import models
from app.ai import memory
from app.database import SessionLocal


def _fake_sentence_transformers(calls):
    module = types.ModuleType("sentence_transformers")

    class SentenceTransformer:
        def __init__(self, name, *, device):
            assert device == "cpu"
            calls.append(("embedding", name))

        def encode(self, text, normalize_embeddings=False):
            class _Vector(list):
                def tolist(self):
                    return [0.1, 0.2, 0.3]

            return _Vector()

    class CrossEncoder:
        def __init__(self, name, *, device):
            assert device == "cpu"
            calls.append(("reranker", name))

        def predict(self, pairs):
            return [0.5 for _ in pairs]

    module.SentenceTransformer = SentenceTransformer
    module.CrossEncoder = CrossEncoder
    return module


def _reset_models(monkeypatch):
    monkeypatch.setattr(memory, "_EMBEDDING_MODEL", None)
    monkeypatch.setattr(memory, "_RERANKER_MODEL", None)


def test_heavy_models_are_not_loaded_when_disabled(monkeypatch):
    monkeypatch.setenv("ENABLE_HEAVY_AI", "false")
    _reset_models(monkeypatch)
    calls = []
    monkeypatch.setitem(
        sys.modules, "sentence_transformers", _fake_sentence_transformers(calls)
    )

    assert memory._is_heavy_ml_enabled() is False
    assert memory.get_embedding_model() is None
    assert memory.get_reranker_model() is None
    assert memory.generate_embedding("hello") is None
    assert calls == []


def test_heavy_models_load_lazily_and_only_when_enabled(monkeypatch):
    monkeypatch.setenv("ENABLE_HEAVY_AI", "true")
    _reset_models(monkeypatch)
    calls = []
    monkeypatch.setitem(
        sys.modules, "sentence_transformers", _fake_sentence_transformers(calls)
    )

    first = memory.get_embedding_model()
    assert first is memory.get_embedding_model()
    assert memory.get_reranker_model() is memory.get_reranker_model()
    assert calls == [
        ("embedding", memory.EMBEDDING_MODEL_NAME),
        ("reranker", memory.RERANKER_MODEL_NAME),
    ]
    assert memory.generate_embedding("hello") == [0.1, 0.2, 0.3]


def test_memories_stay_usable_without_embeddings_and_remain_user_scoped(monkeypatch):
    monkeypatch.setenv("ENABLE_HEAVY_AI", "false")
    _reset_models(monkeypatch)
    with SessionLocal() as db:
        suffix = uuid.uuid4().hex
        owner = models.User(
            username=f"lazy_owner_{suffix[:12]}",
            email=f"lazy_owner_{suffix}@example.test",
            hashed_password="test-only",
        )
        outsider = models.User(
            username=f"lazy_other_{suffix[:12]}",
            email=f"lazy_other_{suffix}@example.test",
            hashed_password="test-only",
        )
        db.add_all([owner, outsider])
        db.commit()

        owner_memory = memory.save_memory(
            db, owner.id, "I prefer quiet mountain trails", memory_type="interest"
        )
        memory.save_memory(
            db, outsider.id, "I prefer quiet mountain trails", memory_type="interest"
        )
        assert owner_memory.embedding is None

        results = memory.search_memories(db, owner.id, "quiet mountain trails")
        assert results
        assert {item["id"] for item in results} == {owner_memory.id}

        reranked = memory.rerank_memories(results, "quiet mountain trails")
        assert reranked
        assert all("rerank_score" in item for item in reranked)


def test_provider_text_sanitization_guard_is_retained():
    source = open(memory.__file__, encoding="utf-8").read()
    assert re.search(r"sanitize_provider_text\(item\[[\"']content[\"']\]\)", source)
    assert "app.ai.provider_controls" in source
