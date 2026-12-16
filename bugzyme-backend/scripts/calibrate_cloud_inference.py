"""Explicit live test using only built-in synthetic data, never application DBs.

Requires company credentials and verified free plan. Does not enable any flag or
write thresholds. A passing small smoke dataset is not a production quality audit.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ai.cloud_inference import EmbeddingBatch, get_cloud_inference
from app.ai.provider_controls import provider_consent_scope

PAIRS = [
    ('I enjoy hiking in the mountains', 'Walking on mountain trails is my hobby', True),
    ('I enjoy hiking in the mountains', 'I like debugging database queries', False),
    ('I play the guitar and enjoy music', 'Playing musical instruments makes me happy', True),
    ('I play the guitar and enjoy music', 'I grow vegetables in my garden', False),
    ('Reading science fiction is my hobby', 'I enjoy science fiction novels', True),
    ('Reading science fiction is my hobby', 'I prefer playing football outdoors', False),
    ('I like cooking vegetarian meals', 'I enjoy preparing vegetarian food', True),
    ('I like cooking vegetarian meals', 'I enjoy photographing wildlife', False),
]
MULTILINGUAL = [
    ('I enjoy music', 'मुझे संगीत पसंद है'),
    ('I enjoy reading books', 'எனக்கு புத்தகங்கள் படிக்க பிடிக்கும்'),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Allow synthetic HTTPS calls to Cloudflare')
    args = parser.parse_args()
    if not args.live:
        parser.error('No requests sent. Pass --live to test with built-in synthetic text.')
    client = get_cloud_inference()
    with provider_consent_scope(lambda: True):  # This scope covers only synthetic literals.
        texts = [text for left, right, _ in PAIRS for text in (left, right)]
        batch = client.embed(texts, scope='synthetic:calibration-v1')
        scores = [EmbeddingBatch(batch.profile, batch.vectors[i:i+1]).similarities(
            EmbeddingBatch(batch.profile, batch.vectors[i+1:i+2]))[0] for i in range(0, len(texts), 2)]
        thresholds = [-1.0] + sorted(set(scores)) + [1.0]
        def metrics(threshold):
            positives = [score >= threshold for score, (_, _, label) in zip(scores, PAIRS) if label]
            negatives = [score >= threshold for score, (_, _, label) in zip(scores, PAIRS) if not label]
            recall, fpr = sum(positives) / len(positives), sum(negatives) / len(negatives)
            return recall, fpr
        threshold = max(thresholds, key=lambda t: (metrics(t)[0] - metrics(t)[1], t))
        recall, fpr = metrics(threshold)
        reciprocal_ranks = []
        for i in range(0, len(PAIRS), 2):
            query, positive, _ = PAIRS[i]
            negative = PAIRS[i + 1][1]
            ranks = client.rerank(query, [negative, positive], scope='synthetic:calibration-v1')
            reciprocal_ranks.append(1.0 if ranks[1] > ranks[0] else 0.5)
        multilingual_scores = []
        for left, right in MULTILINGUAL:
            vectors = client.embed([left, right], scope='synthetic:calibration-v1')
            multilingual_scores.append(EmbeddingBatch(vectors.profile, vectors.vectors[:1]).similarities(
                EmbeddingBatch(vectors.profile, vectors.vectors[1:]))[0])
    mrr = sum(reciprocal_ranks) / len(reciprocal_ranks)
    result = dict(profile=client.profile.__dict__, profile_identity=client.profile.identity,
                  candidate_threshold=threshold, synthetic_recall=recall, synthetic_false_positive_rate=fpr,
                  rerank_mrr=mrr, multilingual_similarities=multilingual_scores,
                  smoke_passed=recall >= 0.85 and fpr <= 0.15 and mrr >= 0.75,
                  production_quality_validated=False,
                  note='Small synthetic smoke only. Review held-out multilingual results before manually enabling quality flag.')
    print(json.dumps(result, indent=2))
    return 0 if result['smoke_passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
