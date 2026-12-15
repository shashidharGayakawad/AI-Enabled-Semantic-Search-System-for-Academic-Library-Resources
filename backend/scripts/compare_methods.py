"""Compare this system's retrieval with methods from the literature, on the same collection and queries.

Run from the project root (needs the seeded database):  python -m backend.scripts.compare_methods
Writes data/comparison_results.json.

Methods (all scored on data/eval_queries.json, top 10 results per query):
  bm25            Okapi BM25 (k1=1.2, b=0.75) over title, authors, identifier, abstract and full text [Robertson]
  pg_fts          this system's keyword mode (PostgreSQL full-text search + exact identifier match)
  minilm          this system's semantic mode (all-MiniLM-L6-v2, Sentence-BERT family)
  mpnet           all-mpnet-base-v2, a larger Sentence-BERT model (max over abstract and chunks, no cutoff)
  multiqa         multi-qa-MiniLM-L6-cos-v1, trained on question-answer pairs (DPR-style dense retrieval)
  convex          convex score fusion of pg_fts and minilm (Bruch et al.), alpha swept 0..1
  bm25_minilm_rrf RRF of BM25 and minilm
  hybrid          this system's hybrid mode (RRF of pg_fts and minilm, k=60)
Also sweeps the RRF constant k and the semantic similarity cutoff.
"""
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

from sqlalchemy import select

from backend.database import SessionLocal
from backend.models import Chunk, Resource
from backend.scripts.evaluate import load_queries, recall_at_k, reciprocal_rank
from backend.services import search as S

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DEPTH = 10


# ------------------------------------------------------------------ metrics

def ndcg_at_k(ranked, relevant, k=10):
    dcg = sum(1 / math.log2(i + 2) for i, r in enumerate(ranked[:k]) if r in relevant)
    idcg = sum(1 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return dcg / idcg if idcg else 0.0


def scores(queries, ranked_by_q, subset=lambda q: True):
    pos = [q for q in queries if q["relevant_ids"] and subset(q)]
    m = lambda f: statistics.fmean(f(ranked_by_q[q["id"]], q["relevant_ids"]) for q in pos)  # noqa: E731
    return {
        "n": len(pos),
        "P@1": m(lambda r, rel: 1.0 if r[:1] and r[0] in rel else 0.0),
        "R@5": m(lambda r, rel: recall_at_k(r, rel, 5)),
        "MRR": m(reciprocal_rank),
        "nDCG@10": m(ndcg_at_k),
    }


def rejection(queries, ranked_by_q):
    neg = [q for q in queries if not q["relevant_ids"]]
    return sum(1 for q in neg if not ranked_by_q[q["id"]]) / len(neg)


# ------------------------------------------------------------------ BM25

TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text):
    return [t for t in TOKEN.findall((text or "").lower()) if t not in S.STOPWORDS]


class BM25:
    def __init__(self, docs: dict[int, str], k1=1.2, b=0.75):
        self.k1, self.b = k1, b
        self.tf = {rid: Counter(tokens(t)) for rid, t in docs.items()}
        self.len = {rid: sum(c.values()) for rid, c in self.tf.items()}
        self.avg = statistics.fmean(self.len.values())
        df = Counter(t for c in self.tf.values() for t in c)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def rank(self, query):
        q = tokens(query)
        out = {}
        for rid, c in self.tf.items():
            s = 0.0
            for t in q:
                if t in c:
                    f = c[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[rid] / self.avg))
            if s > 0:
                out[rid] = s
        return sorted(out, key=lambda r: -out[r])


# ------------------------------------------------------------------ dense (in memory, other models)

def dense_ranker(model_name, sources: list[tuple[int, str]]):
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name)
    rids = [r for r, _ in sources]
    mat = model.encode([t for _, t in sources], batch_size=32, normalize_embeddings=True)

    def rank(query):
        q = model.encode([query], normalize_embeddings=True)[0]
        sims = mat @ q
        best = {}
        for rid, s in zip(rids, sims):
            best[rid] = max(best.get(rid, -1.0), float(s))
        return sorted(best, key=lambda r: -best[r])

    return rank


def rrf(lists, k=60):
    agg = {}
    for lst in lists:
        for rank, rid in enumerate(lst, start=1):
            agg[rid] = agg.get(rid, 0.0) + 1.0 / (k + rank)
    return sorted(agg, key=lambda r: -agg[r])


# ------------------------------------------------------------------ main

def main():
    out = {}
    with SessionLocal() as db:
        queries = load_queries(db)
        resources = db.execute(select(Resource.id, Resource.title, Resource.authors, Resource.identifier,
                                      Resource.abstract)).all()
        chunks = db.execute(select(Chunk.resource_id, Chunk.text)).all()
        full = {}
        for rid, text in chunks:
            full.setdefault(rid, []).append(text)

        bm25 = BM25({rid: " ".join([title, " ".join(authors or []), identifier or "", abstract or "",
                                    " ".join(full.get(rid, []))])
                     for rid, title, authors, identifier, abstract in resources})
        sources = [(rid, f"{title}. {abstract or ''}".strip()) for rid, title, _, _, abstract in resources]
        sources += [(rid, t) for rid, t in chunks]

        # Raw candidate lists from this system, with the semantic cutoff disabled so it can be swept.
        S.search(db, "warm up", "semantic", S.Filters())
        S.MIN_SEMANTIC_SCORE = -1.0
        sem_raw, kw_raw = {}, {}
        for q in queries:
            sem_raw[q["id"]] = [(c.resource_id, c.score) for c in S.semantic_candidates(db, q["query"], [])]
            kw_raw[q["id"]] = [(c.resource_id, c.score) for c in S.keyword_candidates(db, q["query"], [])]
            db.rollback()

    def system(cut=0.25, k=60):
        sem = {qid: [r for r, s in v if s >= cut] for qid, v in sem_raw.items()}
        kw = {qid: [r for r, _ in v] for qid, v in kw_raw.items()}
        hyb = {qid: rrf([sem[qid], kw[qid]], k) for qid in sem}
        return sem, kw, hyb

    sem, kw, hyb = system()
    runs = {"pg_fts": kw, "minilm": sem, "hybrid": hyb,
            "bm25": {q["id"]: bm25.rank(q["query"]) for q in queries}}
    runs["bm25_minilm_rrf"] = {qid: rrf([runs["bm25"][qid], sem[qid]]) for qid in sem}
    for name, model in (("mpnet", "all-mpnet-base-v2"), ("multiqa", "multi-qa-MiniLM-L6-cos-v1")):
        rank = dense_ranker(model, sources)
        runs[name] = {q["id"]: rank(q["query"]) for q in queries}

    def convex(alpha):
        res = {}
        for qid in sem_raw:
            agg = {}
            for r, s in sem_raw[qid]:
                if s >= 0.25:
                    agg[r] = agg.get(r, 0.0) + alpha * s
            for r, s in kw_raw[qid]:
                agg[r] = agg.get(r, 0.0) + (1 - alpha) * s
            res[qid] = sorted(agg, key=lambda r: -agg[r])
        return res

    alphas = [round(a * 0.1, 1) for a in range(11)]
    held = lambda q: not q.get("seen_in_dev")  # noqa: E731
    out["convex_sweep"] = {str(a): scores(queries, convex(a), held)["MRR"] for a in alphas}
    best_alpha = max(alphas, key=lambda a: out["convex_sweep"][str(a)])
    runs["convex"] = convex(0.5)
    out["convex_best_alpha_heldout"] = best_alpha

    cats = ["paraphrase", "keyword", "topical", "fulltext"]
    out["methods"] = {}
    for name, r in runs.items():
        r10 = {qid: v[:DEPTH] for qid, v in r.items()}
        out["methods"][name] = {
            "heldout": scores(queries, r10, held),
            "all": scores(queries, r10),
            "by_category": {c: scores(queries, r10, lambda q, c=c: q["category"] == c) for c in cats},
            "rejection": rejection(queries, r10),
        }

    out["rrf_k_sweep"] = {}
    for k in (1, 5, 10, 20, 40, 60, 100, 200):
        _, _, h = system(k=k)
        out["rrf_k_sweep"][str(k)] = scores(queries, {q: v[:DEPTH] for q, v in h.items()}, held)["MRR"]

    out["cutoff_sweep"] = {}
    for cut in (0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45):
        s, _, h = system(cut=cut)
        out["cutoff_sweep"][f"{cut:.2f}"] = {
            "semantic_mrr": scores(queries, s, held)["MRR"], "hybrid_mrr": scores(queries, h, held)["MRR"],
            "semantic_rejection": rejection(queries, s), "hybrid_rejection": rejection(queries, h),
        }

    path = DATA_DIR / "comparison_results.json"
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {path}")
    for name, m in out["methods"].items():
        h = m["heldout"]
        print(f"{name:16s} P@1 {h['P@1']:.2f}  R@5 {h['R@5']:.2f}  MRR {h['MRR']:.2f}  nDCG@10 {h['nDCG@10']:.2f}"
              f"  rejected {m['rejection']:.0%}")
    print("convex alpha sweep (held-out MRR):", out["convex_sweep"])
    print("rrf k sweep:", out["rrf_k_sweep"])
    print("cutoff sweep:", out["cutoff_sweep"])


if __name__ == "__main__":
    main()
