# AI-Enabled Semantic Search System for Academic Library Resources

Search a university library by **meaning**, not just keywords. A student can type *"how do computers recognize pictures"* and find *Deep Neural Networks for Image Recognition*, even though the two share no words. The system also finds exact names, titles and ISBN/DOIs, searches inside uploaded full-text documents, recommends similar resources, and answers questions from the library's own content with numbered citations.

## Features

| Area | What it does |
|---|---|
| **Search** | Semantic (meaning), keyword (exact words, names, ISBN/DOI) and **hybrid** search; filters (type, subject, department, author, year range); sorting; pagination; snippets showing the matching passage |
| **Full text** | Librarians upload PDF/TXT/MD files. Text is extracted, cleaned, split into overlapping chunks and embedded, so details inside a document are searchable |
| **Discovery** | Resource detail page, "similar resources", bookmarks, per-user search history |
| **AI assistant** | *Ask the library* (retrieval-augmented answers with `[1]`-style citations), AI summaries of a resource or of a result list, related-search suggestions |
| **Accounts** | Register/login (JWT), three roles: **student**, **librarian**, **admin** |
| **Management** | Librarians add, edit, delete resources and attach files; duplicates (same ISBN/DOI, or same title and year) are rejected; admins manage user roles |
| **Evaluation** | A labelled query set and a script that reports Precision@k, Recall@k and MRR for keyword, semantic and hybrid search |

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React + Tailwind] -->|REST + JWT| A[FastAPI backend]
    A --> S[Search service<br/>keyword / semantic / hybrid]
    A --> I[Ingestion service<br/>extract, clean, chunk, embed]
    A --> R[RAG service<br/>retrieve, prompt, cite]
    S & I & R --> E[Embedding model<br/>all-MiniLM-L6-v2, local]
    S & I & R --> D[(PostgreSQL 16 + pgvector<br/>HNSW and full-text indexes)]
    R -->|grounded prompt| L[LLM<br/>Gemini / Groq / Ollama / Claude]
    I --> F[(Uploaded files)]
```

**How a search works.** The query is embedded and compared with every abstract and every document chunk using cosine similarity (pgvector, HNSW index). In parallel, Postgres full-text search matches exact words and identifiers. *Hybrid* merges the two rankings with Reciprocal Rank Fusion, so exact matches are never lost and paraphrased questions still work.

**How an AI answer works.** The question is embedded and the best passages are retrieved. Only those passages go to the language model, with instructions to answer from them alone and cite them. If nothing relevant is found, the model is not called and the user is told so. Retrieved text is treated as data, never as instructions.

## Tech stack

Python 3.12/3.13 · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 + pgvector · sentence-transformers (`all-MiniLM-L6-v2`, 384 dimensions) · PyMuPDF · JWT (python-jose) + bcrypt · React 19 · Vite · React Router · Tailwind CSS 4 · Vitest · pytest · Docker

## Quick start (local development)

Prerequisites: Docker Desktop, Python 3.12+, Node.js 20+.

```bash
# 1. Configuration
cp .env.example .env            # then edit: see "Configuration" below

# 2. Database (PostgreSQL + pgvector on host port 5433)
docker compose up -d

# 3. Backend
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head                                  # create tables and indexes
python -m backend.scripts.seed_admin                  # admin account from .env
python -m backend.scripts.seed_data                   # 54 sample resources (optional)
uvicorn backend.main:app --reload --port 8000

# 4. Frontend (new terminal)
cd frontend && npm install && npm run dev             # http://localhost:5173
```

Sign in with the admin account from `.env` (default `admin@university.edu` / `admin12345`; **change it**). Anyone can register; self-registration always creates a *student*.

> **Windows + OneDrive tip.** Keep the Python virtual environment and `node_modules` *outside* a OneDrive-synced folder. OneDrive's on-demand files make Python imports and npm builds fail with `OSError: [Errno 22]`.
>
> **Port 5432 already used?** A local PostgreSQL service often owns it. The compose database deliberately uses host port **5433**.

### Run everything in Docker

```bash
docker compose --profile app up -d --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:8080 |
| API + interactive docs | http://localhost:8000 · http://localhost:8000/docs |
| Database | localhost:5433 |

On first start the API container applies migrations, creates the admin account and (when `SEED_DEMO_DATA=1`, the default) loads the sample library. The first image build downloads CPU-only PyTorch and the embedding model, so it takes several minutes and a few GB; later builds are cached.

## Configuration

All settings are environment variables, read from `.env` (see `.env.example`).

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://user:password@localhost:5433/vectordb` |
| `APP_ENV` | `production` makes the API refuse to start with the default `JWT_SECRET` or admin password | `development` |
| `JWT_SECRET` | Signs login tokens. Use 32+ random characters in production | dev placeholder |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Account created by `seed_admin` | `admin@university.edu` / `admin12345` |
| `LLM_PROVIDER` | `gemini`, `groq`, `ollama` or `anthropic` | `gemini` |
| `GEMINI_API_KEY` | Free key from [Google AI Studio](https://aistudio.google.com) | empty (AI features return a clear "not configured" error) |
| `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | Main model, and the lighter one used if the main model is overloaded | `gemini-flash-latest`, `gemini-flash-lite-latest` |
| `AI_RATE_LIMIT_PER_MIN` | AI requests per user per minute (protects free-tier quotas) | `10` |
| `UPLOAD_DIR`, `MAX_UPLOAD_MB` | Where uploaded files are stored, and the size limit | `uploads`, `20` |
| `CORS_ORIGINS` | Comma-separated browser origins allowed to call the API | `http://localhost:5173,http://127.0.0.1:5173` |
| `VITE_API_URL` | (frontend) API address used by the browser | `http://localhost:8000` |

Search, bookmarks, history and management work **without any API key**. Only the AI features (ask, summaries, suggestions) need an LLM provider. Verify yours with `python -m backend.scripts.check_llm`.

## API overview

Interactive documentation is served at `/docs`. All endpoints except register and login require a `Bearer` token.

| Endpoint | Who | Description |
|---|---|---|
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | anyone / user | Accounts and tokens |
| `GET /search?q=&mode=&type=&subject=&year_min=&…` | user | Hybrid, semantic or keyword search with filters, sorting, pagination |
| `GET /resources`, `GET /resources/{id}`, `GET /resources/{id}/similar`, `GET /resources/{id}/file` | user | Browse, detail, "more like this", download |
| `POST/PATCH/DELETE /resources`, `POST /resources/{id}/file` | librarian, admin | Manage resources and attach files |
| `GET/PUT/DELETE /bookmarks…` | user | Saved resources |
| `GET/DELETE /history…` | user | Search history |
| `POST /ai/ask`, `GET /ai/summary/{id}`, `POST /ai/summarize-results`, `GET /ai/suggestions` | user | AI features |
| `GET /users`, `PATCH /users/{id}/role`, `DELETE /users/{id}` | admin | User management |

## Testing

```bash
pytest backend/tests          # backend: needs the database running; loads the embedding model
cd frontend && npm test       # frontend component and API-client tests
cd frontend && npm run lint && npm run build
```

Backend tests run against the real database and clean up after themselves. The AI endpoints are tested with a fake model and with mocked HTTP for the provider clients, so no API key or network access is needed.

## Evaluation and results

```bash
python -m backend.scripts.evaluate     # writes data/eval_results.md and data/eval_results.json
```

The collection has 54 sample resources (fictional titles and authors, `SAMPLE-xxxx` identifiers). `data/eval_queries.json` holds 30 queries with labelled relevant resources and 4 out-of-collection queries. Relevance was judged from the documents' text, not from search output.

Results on the **23 held-out queries** (those not used while building the system):

| Method | Precision@1 | Recall@3 | Recall@5 | MRR |
|---|---|---|---|---|
| Keyword | 0.57 | 0.50 | 0.50 | 0.57 |
| Semantic | 0.87 | 0.85 | 0.85 | 0.87 |
| **Hybrid** | **1.00** | **0.98** | **0.98** | **1.00** |

- Keyword search scores 0 on paraphrased questions and 0.17 MRR on details found only inside documents, because it needs the same words.
- Semantic search cannot look up an exact identifier (MRR 0.50 on name/title/ID queries). Hybrid search handles both, which is why it is the default.
- Median retrieval time on a laptop: about 15 ms (keyword), 200 ms (semantic), 240 ms (hybrid).

**Read these numbers with care.** The collection is small and the queries and labels were written by the system's author, so they show that the approach works and how the methods compare; they are not a general benchmark. Having a librarian label additional queries would be stronger evidence. One known weakness: the out-of-collection query *"marathon training plan for beginners"* wrongly matched the Machine Learning textbook ("training", "beginners"), just above the 0.25 similarity cutoff (3 of 4 such queries were rejected correctly by semantic and hybrid search, all 4 by keyword).

## Limitations

- Hybrid scores come from rank fusion, so they order results but are not a meaningful "% match"; the UI shows the score only for semantic and keyword modes.
- The embedding model is small and English-focused. Other languages will work poorly.
- Scanned PDFs without a text layer are rejected (no OCR).
- AI answers depend on the retrieved passages and on the language model; always check the cited sources. Free LLM tiers have rate limits and are sometimes overloaded (the client retries once with a lighter model).
- The JWT is stored in the browser's `localStorage`, which is simple but exposed to XSS; the frontend never renders model or document text as HTML.
- Search history stores only the query text, not the filters used.

## Project structure

```
backend/
  main.py, config.py, database.py, models.py, schemas.py, auth.py, embeddings.py
  routers/     auth, users, resources, search, bookmarks, history, ai
  services/    ingestion (extract/clean/chunk/embed), search, rag, llm
  scripts/     seed_admin, seed_data, evaluate, check_llm
  alembic/     database migrations
  tests/       pytest suites
frontend/      React app (src/pages, src/components, src/test), Dockerfile, nginx.conf
data/          seed.json, docs/ (long sample texts), eval_queries.json, eval_results.*
docker/        container entrypoint
Dockerfile     API image · docker-compose.yml  database (+ api, web with --profile app)
```
