"""Experience memory: kNN estimate smoothed toward the prior, merge by key, persistence, CV exclusion."""

import numpy as np

from app.routing.memory import ExperienceMemory


def _vec(seed: int, dim: int = 8) -> np.ndarray:
    v = np.random.default_rng(seed).normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def test_memory_moves_estimate_toward_evidence_and_respects_prior_when_far():
    mem = ExperienceMemory(dim=8, embedder_name="test", min_similarity=0.5)
    prior = {"T0": 0.9, "T1": 0.95, "T2": 0.98, "T3": 0.99}
    v = _vec(1)
    for i in range(5):  # five near-identical past requests where T0 failed and T1 succeeded
        mem.add(v + 0.01 * _vec(100 + i), {"T0": 0.0, "T1": 1.0}, source="test")
    est = mem.estimate(v, prior)
    assert est is not None and est.p_correct["T0"] < 0.3 and est.p_correct["T1"] > 0.9
    assert est.p_correct["T2"] >= est.p_correct["T1"]  # monotone up the ladder
    assert mem.estimate(-v, prior) is None  # nothing similar → caller falls back to the prior


def test_memory_merges_by_key_and_persists(tmp_path):
    path = tmp_path / "experience.npz"
    mem = ExperienceMemory(dim=8, embedder_name="test", path=path)
    mem.add(_vec(1), {"T0": 1.0}, source="verifier", key="tr_1")
    mem.add(_vec(1), {"T0": 0.0}, source="feedback", key="tr_1")  # feedback overrides, no duplicate
    assert len(mem) == 1
    mem.save()
    again = ExperienceMemory.load(path, dim=8, embedder_name="test")
    assert len(again) == 1 and again.stats()["per_tier"]["T0"]["solve_rate"] == 0.0
    # A memory built with a different embedder is ignored rather than mis-used.
    assert len(ExperienceMemory.load(path, dim=8, embedder_name="other")) == 0


def test_memory_exclude_keys_hides_items():
    mem = ExperienceMemory(dim=8, embedder_name="test")
    mem.add(_vec(1), {"T0": 0.0}, source="bench", key="a")
    assert mem.estimate(_vec(1), {"T0": 0.9}) is not None
    assert mem.estimate(_vec(1), {"T0": 0.9}, exclude_keys={"a"}) is None
