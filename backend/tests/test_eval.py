import json
from collections import Counter

import pytest

from backend.scripts.evaluate import (
    DATA_DIR, build_report, mean, precision_at_k, recall_at_k, rejection_rate, reciprocal_rank, score,
)

# ---- metric definitions, checked by hand ---------------------------------------

def test_precision_recall_mrr_hand_computed():
    ranked, relevant = [5, 1, 9, 2, 7], {1, 2, 3}
    assert precision_at_k(ranked, relevant, 1) == 0.0
    assert precision_at_k(ranked, relevant, 2) == 0.5
    assert precision_at_k(ranked, relevant, 5) == pytest.approx(2 / 5)
    assert recall_at_k(ranked, relevant, 2) == pytest.approx(1 / 3)
    assert recall_at_k(ranked, relevant, 5) == pytest.approx(2 / 3)
    assert reciprocal_rank(ranked, relevant) == 0.5          # first hit at rank 2
    assert reciprocal_rank([5, 9], relevant) == 0.0          # no hit
    assert reciprocal_rank([2], relevant) == 1.0


def test_short_result_lists_are_penalised_not_inflated():
    # Fewer than k results: missing slots count as non-relevant, so precision stays hits / k.
    assert precision_at_k([1], {1}, 5) == pytest.approx(1 / 5)
    assert recall_at_k([], {1, 2}, 3) == 0.0


def test_score_and_rejection_rate():
    queries = [
        {"id": "a", "relevant_ids": {1}}, {"id": "b", "relevant_ids": {2, 3}}, {"id": "n", "relevant_ids": set()},
    ]
    runs = {"m": {"a": {"ranked": [1, 4]}, "b": {"ranked": [9, 3]}, "n": {"ranked": []}}}
    row = score(queries, runs, "m")
    assert row["n"] == 2                                   # negatives are excluded
    assert row["P@1"] == pytest.approx(0.5) and row["MRR"] == pytest.approx((1 + 0.5) / 2)
    assert row["R@3"] == pytest.approx((1 + 0.5) / 2)
    assert rejection_rate(queries, runs, "m") == (1.0, 1)
    runs["m"]["n"]["ranked"] = [4]
    assert rejection_rate(queries, runs, "m") == (0.0, 1)
    assert mean([]) != mean([])  # nan


def test_report_builds_from_synthetic_runs():
    queries = [
        {"id": "a", "category": "keyword", "query": "q", "relevant": ["T1"], "relevant_ids": {1}},
        {"id": "b", "category": "paraphrase", "query": "q2", "relevant": ["T2"], "relevant_ids": {2}, "seen_in_dev": True},
        {"id": "n", "category": "negative", "query": "zzz", "relevant": [], "relevant_ids": set()},
    ]
    runs = {m: {"a": {"ranked": [1], "ms": 1.0}, "b": {"ranked": [9, 8, 7], "ms": 2.0}, "n": {"ranked": [], "ms": 1.0}}
            for m in ("keyword", "semantic", "hybrid")}
    report, summary = build_report(queries, runs, {1: "T1", 2: "T2", 9: "X", 8: "Y", 7: "Z"})
    assert "Overall" in report and "Held-out only" in report and "did not answer in its top 3" in report
    assert '**b** "q2"' in report                              # the miss is listed
    assert summary["labelled_queries"] == 2 and summary["negative_queries"] == 1
    assert summary["held_out"]["hybrid"]["n"] == 1


# ---- the labelled query file ------------------------------------------------------

def test_eval_file_is_consistent_with_seed_data():
    spec = json.loads((DATA_DIR / "eval_queries.json").read_text(encoding="utf-8"))["queries"]
    seed_titles = {e["title"] for e in json.loads((DATA_DIR / "seed.json").read_text(encoding="utf-8"))}

    ids = [q["id"] for q in spec]
    assert len(ids) == len(set(ids)), "duplicate query ids"
    assert len({q["query"] for q in spec}) == len(spec), "duplicate query text"
    for q in spec:
        assert q["query"].strip()
        assert q["category"] in {"paraphrase", "keyword", "topical", "fulltext", "negative"}
        assert set(q["relevant"]) <= seed_titles, f"{q['id']} references an unknown title"
        assert len(q["relevant"]) == len(set(q["relevant"]))
        assert (q["category"] == "negative") == (not q["relevant"])
    counts = Counter(q["category"] for q in spec)
    assert counts["negative"] >= 3 and sum(v for c, v in counts.items() if c != "negative") >= 25
