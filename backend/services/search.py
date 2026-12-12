"""Semantic, keyword and hybrid search over library resources.

Scores returned to the client are in [0, 1]:
  semantic - cosine similarity of the query to the best matching abstract or chunk
  keyword  - Postgres ts_rank_cd, scaled by the best hit in the result set (exact ISBN/DOI = 1.0)
  hybrid   - Reciprocal Rank Fusion of the two rankings, scaled so that rank 1 in both lists = 1.0
"""
import re
from dataclasses import dataclass, field

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, defer

from .. import embeddings
from ..models import Chunk, Resource, ResourceType

CANDIDATES = 100          # max results taken from each retrieval method
RRF_K = 60                # reciprocal rank fusion constant
MIN_SEMANTIC_SCORE = 0.25  # below this cosine similarity a result is considered unrelated
SNIPPET_CHARS = 300

STOPWORDS = frozenset(
    "a an and are as at be by do does for from how in is it of on or that the this to was what when where which who why with".split()
)


@dataclass
class Filters:
    year_min: int | None = None
    year_max: int | None = None
    subject: str | None = None
    type: ResourceType | None = None
    author: str | None = None
    department: str | None = None

    def any(self) -> bool:
        return any(v is not None for v in vars(self).values())

    def conditions(self) -> list:
        c = []
        if self.year_min is not None:
            c.append(Resource.year >= self.year_min)
        if self.year_max is not None:
            c.append(Resource.year <= self.year_max)
        if self.subject:
            c.append(func.lower(Resource.subject) == self.subject.strip().lower())
        if self.type:
            c.append(Resource.type == self.type)
        if self.author:
            c.append(func.array_to_string(Resource.authors, " ").ilike(f"%{self.author.strip()}%"))
        if self.department:
            c.append(func.lower(Resource.department) == self.department.strip().lower())
        return c


@dataclass
class Candidate:
    resource_id: int
    score: float
    source_text: str | None = None     # text the snippet is cut from
    matched_by: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- retrieval

def semantic_candidates(db: Session, query: str, conds: list) -> list[Candidate]:
    qvec = embeddings.get_embedding(query)
    # HNSW returns at most ef_search rows; raise it so filtered queries still fill CANDIDATES.
    db.execute(text("SET LOCAL hnsw.ef_search = 200"))

    abs_dist = Resource.abstract_embedding.cosine_distance(qvec)
    abstracts = db.execute(
        select(Resource.id, Resource.title, Resource.abstract, (1 - abs_dist).label("sim"))
        .where(Resource.abstract_embedding.is_not(None), *conds)
        .order_by(abs_dist).limit(CANDIDATES)
    ).all()

    chunk_dist = Chunk.embedding.cosine_distance(qvec)
    chunks = db.execute(
        select(Chunk.resource_id, Chunk.text, (1 - chunk_dist).label("sim"))
        .join(Resource, Resource.id == Chunk.resource_id)
        .where(*conds)
        .order_by(chunk_dist).limit(CANDIDATES)
    ).all()

    best: dict[int, Candidate] = {}
    for rid, title, abstract, sim in abstracts:
        best[rid] = Candidate(rid, float(sim), abstract or title)
    for rid, chunk_text, sim in chunks:
        cur = best.get(rid)
        if cur is None or sim > cur.score:  # a chunk beats the abstract only if it matches better
            best[rid] = Candidate(rid, float(sim), chunk_text)
    out = [c for c in best.values() if c.score >= MIN_SEMANTIC_SCORE]
    for c in out:
        c.matched_by = ["semantic"]
    return sorted(out, key=lambda c: -c.score)[:CANDIDATES]


def _normalize_identifier(value: str):
    return func.regexp_replace(func.lower(value), r"[\s\-]", "", "g")


def keyword_candidates(db: Session, query: str, conds: list) -> list[Candidate]:
    """Every query term must match (websearch syntax: "phrases", -exclude, OR are supported).
    Strict on purpose: loose any-word matching pulls generic words into the results and, in
    hybrid mode, would outrank genuinely relevant semantic hits."""
    q = query.strip()
    out: dict[int, Candidate] = {}

    # Exact ISBN / DOI / identifier match always ranks first.
    norm_q = re.sub(r"[\s\-]", "", q.lower())
    if norm_q:
        rows = db.execute(
            select(Resource.id, Resource.abstract, Resource.title)
            .where(_normalize_identifier(Resource.identifier) == norm_q, *conds)
        ).all()
        for rid, abstract, title in rows:
            out[rid] = Candidate(rid, float("inf"), abstract or title, ["keyword"])

    tsq = func.websearch_to_tsquery("english", q)
    rank = func.ts_rank_cd(Resource.search_vector, tsq)
    rows = db.execute(
        select(Resource.id, Resource.abstract, Resource.title, rank.label("rank"))
        .where(Resource.search_vector.op("@@")(tsq), *conds)
        .order_by(rank.desc()).limit(CANDIDATES)
    ).all()
    for rid, abstract, title, r in rows:
        out.setdefault(rid, Candidate(rid, float(r), abstract or title, ["keyword"]))

    ranked = sorted(out.values(), key=lambda c: -c.score)
    finite = [c.score for c in ranked if c.score != float("inf")]
    top = max(finite) if finite else 0.0
    for c in ranked:  # scale to [0, 1]
        c.score = 1.0 if c.score == float("inf") else (c.score / top if top else 0.0)
    return ranked


def fuse(semantic: list[Candidate], keyword: list[Candidate]) -> list[Candidate]:
    fused: dict[int, Candidate] = {}
    for results in (semantic, keyword):
        for rank, cand in enumerate(results, start=1):
            contribution = 1.0 / (RRF_K + rank)
            cur = fused.get(cand.resource_id)
            if cur is None:
                fused[cand.resource_id] = Candidate(
                    cand.resource_id, contribution, cand.source_text, list(cand.matched_by))
            else:
                cur.score += contribution
                for m in cand.matched_by:
                    if m not in cur.matched_by:
                        cur.matched_by.append(m)
                if "semantic" in cand.matched_by:  # prefer the semantic passage for the snippet
                    cur.source_text = cand.source_text
    scale = 2.0 / (RRF_K + 1)  # best possible: rank 1 in both lists
    for c in fused.values():
        c.score = min(c.score / scale, 1.0)
    return sorted(fused.values(), key=lambda c: -c.score)


# ---------------------------------------------------------------- snippets

def _terms(query: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", query.lower()) if t not in STOPWORDS and len(t) > 1}


def make_snippet(source: str | None, query: str, limit: int = SNIPPET_CHARS) -> str | None:
    """Pick the sentence(s) of `source` that overlap the query terms most, up to `limit` chars."""
    if not source:
        return None
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", source.strip()) if s.strip()]
    if not sentences:
        return None
    terms = _terms(query)

    def overlap(s: str) -> int:
        words = set(re.findall(r"[a-z0-9]+", s.lower()))
        return sum(1 for t in terms if any(w.startswith(t[:5]) or t.startswith(w[:5]) for w in words if len(w) > 2))

    best = max(range(len(sentences)), key=lambda i: (overlap(sentences[i]), -i))
    snippet = sentences[best]
    i = best + 1
    while i < len(sentences) and len(snippet) + 1 + len(sentences[i]) <= limit:
        snippet += " " + sentences[i]
        i += 1
    if len(snippet) > limit:
        snippet = snippet[: limit - 1].rsplit(" ", 1)[0] + "…"
    elif best > 0:
        snippet = "… " + snippet
    return snippet


# ---------------------------------------------------------------- entry point

def search(
    db: Session,
    query: str,
    mode: str,
    filters: Filters,
    sort: str = "relevance",
    order: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> dict:
    query = query.strip()
    conds = filters.conditions()
    browsing = not query

    if browsing:
        ids = db.scalars(select(Resource.id).where(*conds).limit(1000)).all()
        candidates = [Candidate(rid, 0.0) for rid in ids]
    elif mode == "semantic":
        candidates = semantic_candidates(db, query, conds)
    elif mode == "keyword":
        candidates = keyword_candidates(db, query, conds)
    else:
        candidates = fuse(
            semantic_candidates(db, query, conds),
            keyword_candidates(db, query, conds),
        )

    resources = {}
    if candidates:
        rows = db.scalars(
            select(Resource)
            .where(Resource.id.in_([c.resource_id for c in candidates]))
            .options(defer(Resource.abstract_embedding), defer(Resource.search_vector))
        ).all()
        resources = {r.id: r for r in rows}
    candidates = [c for c in candidates if c.resource_id in resources]

    if sort == "relevance" and not browsing:
        # candidates are already ordered by score; break ties by newest first
        candidates.sort(key=lambda c: (-c.score, -(resources[c.resource_id].year or 0)))
    elif sort == "title":
        candidates.sort(key=lambda c: resources[c.resource_id].title.lower(), reverse=(order == "desc"))
    else:  # year, or relevance while browsing
        reverse = order != "asc"  # newest first by default; resources without a year always go last
        known = [c for c in candidates if resources[c.resource_id].year is not None]
        unknown = [c for c in candidates if resources[c.resource_id].year is None]
        known.sort(key=lambda c: resources[c.resource_id].year, reverse=reverse)
        candidates = known + unknown

    total = len(candidates)
    start = (page - 1) * page_size
    results = []
    for c in candidates[start:start + page_size]:
        r = resources[c.resource_id]
        hit = {
            "id": r.id, "title": r.title, "authors": r.authors, "abstract": r.abstract, "year": r.year,
            "subject": r.subject, "type": r.type, "identifier": r.identifier, "department": r.department,
            "has_file": r.has_file, "created_at": r.created_at, "updated_at": r.updated_at,
            "total_copies": r.total_copies, "available_copies": r.available_copies,
            "score": None if browsing else round(c.score, 4),
            "snippet": make_snippet(c.source_text or r.abstract, query) if not browsing else make_snippet(r.abstract, ""),
            "matched_by": c.matched_by,
        }
        results.append(hit)

    message = None
    if total == 0:
        message = (
            "No resources match your filters." if browsing
            else f'No results found for "{query}". Try different words, a broader topic or fewer filters.'
        )
    return {"query": query, "mode": mode, "total": total, "page": page, "page_size": page_size,
            "results": results, "message": message}
