"""Verified-answer cache guards."""


from app.cache.semantic_cache import AnswerCache
from app.routing.embeddings import HashingEmbedder


def test_cache_rejects_semantic_hits_with_different_numbers_or_entities():
    emb = HashingEmbedder()
    cache = AnswerCache(threshold=0.5)
    q = "What is the refund for a plan costing 50 dollars?"
    cache.store([{"role": "user", "content": q}], q, emb.embed([q])[0], "auto", "answer-50", {"trace_id": "tr_a"})
    near = "What is the refund for a plan costing 500 dollars?"
    assert cache.lookup([{"role": "user", "content": near}], near, emb.embed([near])[0], "auto") is None
    assert cache.stats["guard_rejections"] == 1
    other = "What is the refund for a plan costing 50 dollars in Germany?"
    assert cache.lookup([{"role": "user", "content": other}], other, emb.embed([other])[0], "auto") is None
    hit = cache.lookup([{"role": "user", "content": q}], q, emb.embed([q])[0], "auto")
    assert hit and hit.kind == "exact" and hit.entry.answer == "answer-50"
    assert cache.lookup([{"role": "user", "content": q}], q, emb.embed([q])[0], "quality") is None
