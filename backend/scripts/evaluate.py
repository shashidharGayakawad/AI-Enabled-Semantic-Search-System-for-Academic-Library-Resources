"""Evaluate keyword, semantic and hybrid search on the labelled queries in data/eval_queries.json.

Run from the project root:  python -m backend.scripts.evaluate
Writes data/eval_results.md and data/eval_results.json.

Metrics (computed per query, then averaged over queries):
  Precision@k  relevant results in the top k, divided by k
  Recall@k     relevant results in the top k, divided by the number of relevant resources
  MRR          1 / rank of the first relevant result (0 if none in the top 10)
Queries labelled "negative" have no relevant resource; for them we report the rejection rate
(share of queries for which the system correctly returned nothing).
"""
import json
import statistics
import time
from pathlib import Path

from sqlalchemy import select

from backend.database import SessionLocal
from backend.models import Resource
from backend.services import search as search_service

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
MODES = ("keyword", "semantic", "hybrid")
KS = (1, 3, 5)
DEPTH = 10  # results retrieved per query


# ------------------------------------------------------------------ metrics

def precision_at_k(ranked: list[int], relevant: set[int], k: int) -> float:
    return len([r for r in ranked[:k] if r in relevant]) / k


def recall_at_k(ranked: list[int], relevant: set[int], k: int) -> float:
    return len([r for r in ranked[:k] if r in relevant]) / len(relevant)


def reciprocal_rank(ranked: list[int], relevant: set[int]) -> float:
    for i, r in enumerate(ranked, start=1):
        if r in relevant:
            return 1.0 / i
    return 0.0


def mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else float("nan")


# ------------------------------------------------------------------ running

def load_queries(db) -> list[dict]:
    spec = json.loads((DATA_DIR / "eval_queries.json").read_text(encoding="utf-8"))["queries"]
    ids = {title: rid for rid, title in db.execute(select(Resource.id, Resource.title))}
    for q in spec:
        missing = [t for t in q["relevant"] if t not in ids]
        if missing:
            raise SystemExit(f"Query {q['id']}: unknown resource(s) {missing}. Run the seed script first.")
        q["relevant_ids"] = {ids[t] for t in q["relevant"]}
    return spec


def run(db, queries: list[dict]) -> dict:
    """Returns {mode: {query_id: {"ranked": [...], "ms": float}}}."""
    search_service.search(db, "warm up the embedding model", "semantic", search_service.Filters())  # load model once
    out: dict = {m: {} for m in MODES}
    for q in queries:
        for mode in MODES:
            t = time.perf_counter()
            res = search_service.search(db, q["query"], mode, search_service.Filters(), page_size=DEPTH)
            out[mode][q["id"]] = {"ranked": [h["id"] for h in res["results"]],
                                  "ms": (time.perf_counter() - t) * 1000}
    return out


def score(queries: list[dict], runs: dict, mode: str, subset=lambda q: True) -> dict | None:
    pos = [q for q in queries if q["relevant_ids"] and subset(q)]
    if not pos:
        return None
    row = {"n": len(pos)}
    for k in KS:
        row[f"P@{k}"] = mean([precision_at_k(runs[mode][q["id"]]["ranked"], q["relevant_ids"], k) for q in pos])
        row[f"R@{k}"] = mean([recall_at_k(runs[mode][q["id"]]["ranked"], q["relevant_ids"], k) for q in pos])
    row["MRR"] = mean([reciprocal_rank(runs[mode][q["id"]]["ranked"], q["relevant_ids"]) for q in pos])
    return row


def rejection_rate(queries: list[dict], runs: dict, mode: str) -> tuple[float, int]:
    neg = [q for q in queries if not q["relevant_ids"]]
    return mean([1.0 if not runs[mode][q["id"]]["ranked"] else 0.0 for q in neg]), len(neg)


# ------------------------------------------------------------------ reporting

def fmt_table(title: str, queries, runs, subset=lambda q: True) -> str:
    header = "| Mode | n | " + " | ".join([f"P@{k}" for k in KS] + [f"R@{k}" for k in KS] + ["MRR"]) + " |"
    lines = [f"### {title}", "", header, "|" + "---|" * (len(KS) * 2 + 3)]
    for mode in MODES:
        r = score(queries, runs, mode, subset)
        if r is None:
            return ""
        cells = [f"{r[f'P@{k}']:.2f}" for k in KS] + [f"{r[f'R@{k}']:.2f}" for k in KS] + [f"{r['MRR']:.2f}"]
        lines.append(f"| {mode} | {r['n']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def build_report(queries, runs, id_to_title) -> tuple[str, dict]:
    categories = ["paraphrase", "keyword", "topical", "fulltext"]
    parts = ["# Search evaluation results", ""]
    n_pos = sum(1 for q in queries if q["relevant_ids"])
    n_neg = len(queries) - n_pos
    n_resources = len(id_to_title)
    parts += [
        f"Collection: {n_resources} resources. Queries: {n_pos} with labelled relevant resources, {n_neg} out-of-collection.",
        f"Each query retrieves up to {DEPTH} results; metrics are averaged over queries.",
        "", fmt_table("Overall (all labelled queries)", queries, runs),
        fmt_table("Held-out only (queries not used while building the system)", queries, runs,
                  lambda q: not q.get("seen_in_dev")),
    ]
    for cat in categories:
        parts.append(fmt_table(f"Category: {cat}", queries, runs, lambda q, c=cat: q["category"] == c))

    parts += ["### Out-of-collection queries (should return nothing)", "", "| Mode | Rejected correctly |", "|---|---|"]
    for mode in MODES:
        rate, n = rejection_rate(queries, runs, mode)
        parts.append(f"| {mode} | {rate:.0%} of {n} |")

    parts += ["", "### Speed (retrieval only, local database)", "", "| Mode | Mean ms/query | Median ms |", "|---|---|---|"]
    for mode in MODES:
        ms = [runs[mode][q["id"]]["ms"] for q in queries]
        parts.append(f"| {mode} | {mean(ms):.0f} | {statistics.median(ms):.0f} |")

    parts += ["", "### Labelled queries that hybrid search did not answer in its top 3", ""]
    misses = []
    for q in queries:
        if not q["relevant_ids"]:
            continue
        top3 = runs["hybrid"][q["id"]]["ranked"][:3]
        if not (set(top3) & q["relevant_ids"]):
            got = ", ".join(id_to_title[r] for r in top3) or "(nothing)"
            misses.append(f"- **{q['id']}** \"{q['query']}\": expected {q['relevant']}; got {got}")
    parts += misses or ["None."]

    parts += ["", "### Notes", "",
              "- Labels were written from the documents' abstracts and full text before running the system.",
              "- Queries marked `seen_in_dev` were run by hand while choosing the semantic similarity cutoff; use the held-out table as the honest figure.",
              f"- The collection is small ({n_resources} resources), so these numbers show the methods work and how they compare. They are not a general benchmark.",
              "- Keyword mode requires every query term to match, which is why it scores 0 on paraphrased questions."]

    summary = {"collection_size": n_resources, "labelled_queries": n_pos, "negative_queries": n_neg,
               "overall": {m: score(queries, runs, m) for m in MODES},
               "held_out": {m: score(queries, runs, m, lambda q: not q.get("seen_in_dev")) for m in MODES},
               "by_category": {c: {m: score(queries, runs, m, lambda q, c=c: q["category"] == c) for m in MODES}
                               for c in categories},
               "rejection_rate": {m: rejection_rate(queries, runs, m)[0] for m in MODES}}
    return "\n".join(parts) + "\n", summary


def main() -> None:
    with SessionLocal() as db:
        queries = load_queries(db)
        id_to_title = dict(db.execute(select(Resource.id, Resource.title)).all())
        runs = run(db, queries)
    report, summary = build_report(queries, runs, id_to_title)
    (DATA_DIR / "eval_results.md").write_text(report, encoding="utf-8")
    (DATA_DIR / "eval_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
