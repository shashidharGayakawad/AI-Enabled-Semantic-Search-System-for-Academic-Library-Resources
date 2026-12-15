# AI-Enabled Semantic Search System for Academic Library Resources

Search a university library by **meaning**, not just keywords. A student can type *"how do computers recognize pictures"* and find *Deep Neural Networks for Image Recognition*, even though the two share no words. The system also finds exact names, titles and ISBN/DOIs, searches inside uploaded full-text documents, recommends similar resources, and answers questions from the library's own content with numbered citations.

**Contents:** [Features](#features) · [Architecture](#architecture) · [How to run](#how-to-run) · [Docker command reference](#docker-command-reference) · [Configuration](#configuration) · [Accounts and roles](#accounts-and-roles) · [API overview](#api-overview) · [Testing](#testing) · [Evaluation and results](#evaluation-and-results) · [Comparison with prior methods](#comparison-with-prior-methods) · [Troubleshooting](#troubleshooting) · [Limitations](#limitations) · [Project structure](#project-structure)

## Features

| Area | What it does |
|---|---|
| **Search** | Semantic (meaning), keyword (exact words, names, ISBN/DOI) and **hybrid** search; filters (type, subject, department, author, year range); sorting; pagination; snippets showing the matching passage |
| **Full text** | Librarians upload PDF/TXT/MD files. Text is extracted, cleaned, split into overlapping chunks and embedded, so details inside a document are searchable |
| **Discovery** | Featured resources and a "You might like" row (based on your bookmarks), resource detail page, "similar resources", bookmarks, per-user search history |
| **AI assistant** | *Ask the library* (retrieval-augmented answers with `[1]`-style citations, which also answers availability questions such as "how many copies of X are available?" from live catalog records), AI summaries of a resource or of a result list, related-search suggestions |
| **Borrowing** | Every resource shows its copies ("2 of 3 available"). Users request to borrow and join a queue; librarians assign copies from the **Loan desk**, choosing who gets one based on availability; the user is notified to collect it; the 15-day loan starts on collection and returns put the copy back on the shelf. A notification bell shows unread updates |
| **Accounts** | Register/login (JWT), three roles: **student**, **librarian**, **admin** |
| **Management** | Librarians add, edit, delete resources and attach files; duplicates (same ISBN/DOI, or same title and year) are rejected; admins manage user roles |
| **Interface** | Dark "frosted glass" design with a pill search bar, tab navigation, a featured-resource carousel and cover cards; responsive down to phone width |
| **Evaluation** | A labelled query set and a script that reports Precision@k, Recall@k and MRR for keyword, semantic and hybrid search, plus a second script that compares the system with methods from prior research (BM25, other dense models, other fusion methods) on the same data |

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React + Tailwind] -->|REST + JWT| A[FastAPI backend]
    A --> S[Search service<br/>keyword / semantic / hybrid]
    A --> I[Ingestion service<br/>extract, clean, chunk, embed]
    A --> R[RAG service<br/>retrieve, prompt, cite]
    A --> LN[Loans + notifications<br/>queue, loan desk, due dates]
    S & I & R --> E[Embedding model<br/>all-MiniLM-L6-v2, local]
    S & I & R & LN --> D[(PostgreSQL 16 + pgvector<br/>HNSW and full-text indexes)]
    R -->|grounded prompt| L[LLM<br/>Gemini / Groq / Ollama / Claude]
    I --> F[(Uploaded files)]
```

**How a search works.** The query is embedded and compared with every abstract and every document chunk using cosine similarity (pgvector, HNSW index). In parallel, Postgres full-text search matches exact words and identifiers. *Hybrid* merges the two rankings with Reciprocal Rank Fusion, so exact matches are never lost and paraphrased questions still work.

**How an AI answer works.** The question is embedded and the best passages are retrieved. Only those passages go to the language model, with instructions to answer from them alone and cite them. If nothing relevant is found, the model is not called and the user is told so. Retrieved text is treated as data, never as instructions. For questions about copies or availability, live catalog records (copies owned, available, people waiting) are added to the prompt.

**How borrowing works.** A student requests a book and joins its queue. A librarian assigns a copy on the Loan desk, which reserves it and notifies the student. The 15-day loan starts when the book is collected, and returning it puts the copy back. Available copies are computed from the loans table, so they can never drift out of sync.

**Tech stack:** Python 3.12/3.13 · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 + pgvector · sentence-transformers (`all-MiniLM-L6-v2`, 384 dimensions) · PyMuPDF · JWT (python-jose) + bcrypt · React 19 · Vite · React Router · Tailwind CSS 4 · Vitest · pytest · Docker

---

## How to run

There are two ways. **Option A (Docker)** is the easiest: one command starts everything. **Option B (local development)** runs the backend and frontend directly on your machine, which is better for editing code.

Prerequisites: **Docker Desktop** (start it and wait until it says it is running). Option B also needs **Python 3.12+** and **Node.js 20+**.

### First, create your settings file

```bash
# macOS / Linux / Git Bash
cp .env.example .env
```
```powershell
# Windows PowerShell
Copy-Item .env.example .env
```

Open `.env`. For a first run you can leave everything as is. To enable the AI features, put a free [Google AI Studio](https://aistudio.google.com) key on the `GEMINI_API_KEY=` line (see [Configuration](#configuration)). Search, bookmarks and management work without any key.

### Option A: everything in Docker (recommended)

```bash
docker compose --profile app up -d --build
```

The first run builds two images (it downloads CPU-only PyTorch and the embedding model), so it takes **several minutes and a few GB**; later runs start in seconds. Then open:

| What | Address |
|---|---|
| **Web app** | http://localhost:8080 |
| API + interactive docs | http://localhost:8000 · http://localhost:8000/docs |
| Database (for tools like DBeaver) | `localhost:5433`, user `user`, password `password`, database `vectordb` |

On first start the API container applies the database migrations, creates the admin account and loads the 54 sample resources. Sign in with **`admin@university.edu` / `admin12345`** (change it, see [Accounts](#accounts-and-roles)).

**Ports already taken by another project?** Set `API_PORT`, `WEB_PORT` and `DB_PORT` in `.env` (for example `8002`, `8082`, `5434`), set `PUBLIC_API_URL` and `CORS_ORIGINS` to match, and run the start command again. See [Configuration](#configuration).

To stop everything: `docker compose --profile app stop` (data is kept). See the [command reference](#docker-command-reference) for more.

### Option B: local development (database in Docker, code on your machine)

**1. Start only the database** (PostgreSQL + pgvector, on host port 5433):

```bash
docker compose up -d
```

**2. Backend** (from the project root):

```bash
python -m venv venv
source venv/bin/activate              # Windows PowerShell: venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # first run downloads PyTorch: several minutes

alembic upgrade head                  # create tables and indexes
python -m backend.scripts.seed_admin  # create the admin account from .env
python -m backend.scripts.seed_data   # load 54 sample resources (optional)

uvicorn backend.main:app --reload --port 8000
```

The API is now at http://localhost:8000 (docs at `/docs`). The first search takes a few extra seconds while the embedding model loads.

**3. Frontend** (a second terminal):

```bash
cd frontend
npm install
npm run dev                           # http://localhost:5173
```

Open http://localhost:5173 and sign in as the admin.

**4. Check the AI connection** (optional, needs a key in `.env`):

```bash
python -m backend.scripts.check_llm
```

> **Windows + OneDrive.** If the project folder is synced by OneDrive, create the Python virtual environment and `node_modules` *outside* it (for example `python -m venv C:\venvs\library`). OneDrive's on-demand files make imports and npm builds fail with `OSError: [Errno 22]`.
>
> **Use only one backend at a time.** The Docker `api` and a local `uvicorn` both want port 8000. Stop one before starting the other.

---

## Docker command reference

The stack has three services: `db` (PostgreSQL + pgvector), `api` (FastAPI) and `web` (React served by nginx). `api` and `web` belong to the `app` profile, so plain `docker compose up -d` starts **only the database**, while `--profile app` starts all three.

Tip: set the profile once per terminal and drop `--profile app` from the commands below:

```bash
export COMPOSE_PROFILES=app          # PowerShell: $env:COMPOSE_PROFILES = "app"
```

### Start, stop, status

| Task | Command |
|---|---|
| Start everything (build if needed) | `docker compose --profile app up -d --build` |
| Start only the database | `docker compose up -d` |
| Show running services and health | `docker compose --profile app ps` |
| Stop (keeps all data) | `docker compose --profile app stop` |
| Start again after a stop | `docker compose --profile app start` |
| Remove containers (keeps data volumes) | `docker compose --profile app down` |
| **Remove containers and the database** (uploaded files stay in the `uploads/` folder) | `docker compose --profile app down -v` |

### Logs and debugging

| Task | Command |
|---|---|
| Follow API logs | `docker compose --profile app logs -f api` |
| Last 100 lines from all services | `docker compose --profile app logs --tail 100` |
| Open a shell inside the API container | `docker compose --profile app exec api sh` |
| Open a SQL shell on the database | `docker compose exec db psql -U user -d vectordb` |

Useful SQL: `\dt` lists tables, `select count(*) from resources;` counts resources, `\q` quits.

### After you change code

| You changed | Run |
|---|---|
| Backend code | `docker compose --profile app up -d --build api` |
| Frontend code | `docker compose --profile app up -d --build web` |
| Only `.env` values | `docker compose --profile app up -d --force-recreate api` |
| `PUBLIC_API_URL` (the API address the browser uses) | rebuild the web image: `docker compose --profile app up -d --build web` (the address is baked in at build time) |

### Data tasks inside the running stack

| Task | Command |
|---|---|
| Re-load the sample resources (safe to repeat; skips existing ones) | `docker compose --profile app exec api python -m backend.scripts.seed_data` |
| Create the admin account again | `docker compose --profile app exec api python -m backend.scripts.seed_admin` |
| Run the search evaluation | `docker compose --profile app exec api python -m backend.scripts.evaluate` |
| Compare with methods from prior research (downloads two extra models, about 500 MB, on first run) | `docker compose --profile app exec api python -m backend.scripts.compare_methods` |
| Copy results out of the container (`data/` is part of the image, not shared with your folder) | `docker compose --profile app cp api:/app/data/comparison_results.json data/` |
| Test the AI connection | `docker compose --profile app exec api python -m backend.scripts.check_llm` |
| Back up the database to a file (Git Bash, macOS, Linux) | `docker compose exec -T db pg_dump -U user vectordb > backup.sql` |

### Start completely fresh

```bash
docker compose --profile app down -v          # deletes the database (also empty the uploads/ folder for a clean slate)
docker compose --profile app up -d --build    # recreates everything, including the sample data
```

### Free up disk space

```bash
docker image prune        # remove unused image layers
docker builder prune      # clear the build cache (the next build is slow again)
```

### Where the data lives

Your data lives in two places that survive restarts: the `library_pgdata` Docker volume (the database) and the project's `uploads/` folder (uploaded files). Local development and the Docker stack share both, so files attached in either setup work in the other: the database stores only file *names*, which each setup looks up in its own `UPLOAD_DIR`. The database volume is deleted only by `down -v` or `docker volume rm`; the `uploads/` folder is never deleted by Docker.

### Deploying on a server

Set these in `.env` before the first `up`:

```bash
APP_ENV=production                    # the API refuses to start with default secrets
JWT_SECRET=<random 32+ characters>    # e.g. output of: openssl rand -hex 32
ADMIN_PASSWORD=<a strong password>
PUBLIC_API_URL=https://api.example.com        # API address as seen from users' browsers
CORS_ORIGINS=https://library.example.com      # the address users open the web app at
SEED_DEMO_DATA=0                      # do not load the sample resources
```

Then run `docker compose --profile app up -d --build`. Put a reverse proxy with HTTPS (Caddy, nginx, Traefik) in front of ports 8080 and 8000, and do not expose the database port publicly.

---

## Configuration

All settings are environment variables, read from `.env` (see `.env.example`).

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string (local development) | `postgresql://user:password@localhost:5433/vectordb` |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database credentials used by Docker | `user`, `password`, `vectordb` |
| `APP_ENV` | `production` makes the API refuse to start with the default `JWT_SECRET` or admin password | `development` |
| `JWT_SECRET` | Signs login tokens. Use 32+ random characters in production | dev placeholder |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Account created by `seed_admin` | `admin@university.edu` / `admin12345` |
| `LLM_PROVIDER` | `gemini`, `groq`, `ollama` or `anthropic` | `gemini` |
| `GEMINI_API_KEY` | Free key from [Google AI Studio](https://aistudio.google.com) | empty (AI features return a clear "not configured" error) |
| `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` | Main model, and the lighter one used if the main model is overloaded. If *Ask the library* times out, set `GEMINI_MODEL=gemini-flash-lite-latest`: the default is a "thinking" model that can take close to a minute per answer | `gemini-flash-latest`, `gemini-flash-lite-latest` |
| `AI_RATE_LIMIT_PER_MIN` | AI requests per user per minute (protects free-tier quotas) | `10` |
| `UPLOAD_DIR`, `MAX_UPLOAD_MB` | Where uploaded files are stored, and the size limit | `uploads`, `20` |
| `CORS_ORIGINS` | Comma-separated browser origins allowed to call the API | `http://localhost:5173,http://127.0.0.1:5173` (Docker: `http://localhost:8080,...`) |
| `SEED_DEMO_DATA` | Docker only: load the sample resources on start | `1` |
| `PUBLIC_API_URL` | Docker only: API address used by the browser | `http://localhost:8000` |
| `VITE_API_URL` | Frontend dev server: API address used by the browser | `http://localhost:8000` |
| `API_PORT`, `WEB_PORT`, `DB_PORT` | Docker only: host ports for the API, the web app and the database. Change them if another project already uses the defaults, and update `PUBLIC_API_URL`, `CORS_ORIGINS` and `DATABASE_URL` to match | `8000`, `8080`, `5433` |

Search, bookmarks, history and management work **without any API key**. Only the AI features (ask, summaries, suggestions) need an LLM provider. Free options: Gemini and Groq have free tiers, and Ollama runs locally.

## Accounts and roles

| Role | Can do |
|---|---|
| **student** | Search, view resources, bookmarks, history, AI features, request to borrow and follow their loans (**My loans** page). Everyone who registers becomes a student. |
| **librarian** | Everything a student can, plus add/edit/delete resources and attach files (**Manage** page) and run the **Loan desk**: assign copies, decline requests, mark books collected and returned |
| **admin** | Everything a librarian can, plus change roles and delete accounts (**Users** page) |

**Managing accounts (admin, on the Users page)**
- **Make a librarian:** the person registers, then an admin changes their role to *librarian*.
- **Remove an account** (for example a student who registered by mistake or with the wrong email): click **Delete**. Their bookmarks and search history are removed with it.
- **Hand over as admin:** (1) the new person registers, (2) the current admin sets their role to *admin*, (3) the old admin sets their own role to *student* or *librarian*, or deletes their own account. The app asks for confirmation first and applies the change immediately.
- **The last admin is protected:** the only remaining admin cannot be demoted or deleted by anyone, so the system always has an admin. Their role and Delete controls are disabled until another admin exists.

The first admin comes from `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `.env`, so set a strong password there **before the first start**. There is no "change password" screen. If you forget the admin password, create a second admin with a different email, sign in as it, and remove the old account on the **Users** page:

```bash
# Docker
docker compose --profile app exec -e ADMIN_EMAIL=new.admin@university.edu -e ADMIN_PASSWORD='a-strong-password' api python -m backend.scripts.seed_admin

# Local development: set ADMIN_EMAIL and ADMIN_PASSWORD in .env, then
python -m backend.scripts.seed_admin
```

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
| `POST /loans`, `GET /loans/mine`, `POST /loans/{id}/cancel` | user | Request to borrow (join the queue), see your own loans, withdraw a request |
| `GET /loans`, `GET /loans/counts`, `POST /loans/{id}/assign`, `…/reject`, `…/collect`, `…/return` | librarian, admin | Loan desk: the queue per resource, assign a copy, decline, mark collected (starts the 15-day loan), mark returned |
| `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all` | user | Notifications: copy ready to collect, borrowed with its due date, request declined or cancelled, return confirmed |
| `GET /users`, `PATCH /users/{id}/role`, `DELETE /users/{id}` | admin | User management |

## Testing

```bash
# Backend (needs the database running: docker compose up -d)
pytest backend/tests

# Frontend
cd frontend
npm test            # component and API-client tests
npm run lint
npm run build
```

Backend tests run against the real database and clean up after themselves; the first run downloads the embedding model. The AI endpoints are tested with a fake model and with mocked HTTP for the provider clients, so no API key or network access is needed.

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
- Median retrieval time in the latest run (`data/eval_results.md`): about 15 ms (keyword), 500 ms (semantic), 500 ms (hybrid). Timings vary between machines.

**Read these numbers with care.** The collection is small and the queries and labels were written by the system's author, so they show that the approach works and how the methods compare; they are not a general benchmark. Having a librarian label additional queries would be stronger evidence. One known weakness: the out-of-collection query *"marathon training plan for beginners"* wrongly matched the Machine Learning textbook ("training", "beginners"), just above the 0.25 similarity cutoff (3 of 4 such queries were rejected correctly by semantic and hybrid search, all 4 by keyword).

## Comparison with prior methods

```bash
python -m backend.scripts.compare_methods     # writes data/comparison_results.json
```

Numbers published in other papers come from different datasets, so they cannot be placed beside ours fairly. Instead, this script re-implements methods from the research the project builds on and runs them on **the same 54 resources and labelled queries**:

| Method (23 held-out queries) | Source | P@1 | Recall@5 | MRR | nDCG@10 | Off-topic rejected |
|---|---|---|---|---|---|---|
| PostgreSQL full-text search alone | this system's keyword mode | 0.57 | 0.50 | 0.57 | 0.51 | 4 of 4 |
| BM25 (k1 = 1.2, b = 0.75) | Robertson & Zaragoza | 0.87 | 0.93 | 0.91 | 0.91 | 1 of 4 |
| all-MiniLM-L6-v2 (dense) | Sentence-BERT, MiniLM | 0.87 | 0.85 | 0.87 | 0.86 | 3 of 4 |
| all-mpnet-base-v2 (larger dense) | Sentence-BERT, MPNet | 0.83 | 0.91 | 0.88 | 0.91 | 0 of 4 |
| multi-qa-MiniLM-L6-cos-v1 (QA-trained dense) | DPR-style training | 0.87 | 0.89 | 0.89 | 0.89 | 0 of 4 |
| BM25 + MiniLM, Reciprocal Rank Fusion | the usual hybrid recipe | 0.91 | 0.98 | 0.96 | 0.96 | 1 of 4 |
| Convex score fusion (α = 0.5) | Bruch et al. | 1.00 | 0.98 | 1.00 | 0.99 | 3 of 4 |
| **Proposed hybrid** (full-text + MiniLM, RRF) | this system | **1.00** | **0.98** | **1.00** | **0.99** | **3 of 4** |

What the comparison shows:

- **A bigger embedding model does not fix exact look-ups.** On name, title and ISBN/DOI queries every dense model scores 0.47 to 0.56 MRR; fusion with a lexical signal fixes it.
- **Strict full-text search is a better fusion partner than BM25** (1.00 vs. 0.96 MRR). BM25 matches any single query word, so it also rejects only 1 of 4 off-topic queries.
- **The fusion method hardly matters here:** convex fusion ties RRF, and both stay at 1.00 for every RRF constant k from 1 to 200 and every weight α from 0 to 1. The query set is too easy to separate them, so this is not evidence that RRF is better.
- **The similarity cutoff does matter.** 0.20 to 0.30 is a stable range (0.25 is used). 0.35 would reject all 4 off-topic queries at a cost of 0.04 MRR.

The same caveats apply as above: a small collection and labels written by the author.

The design, evaluation and this comparison are also written up as an IEEE-style paper, *AI-Enabled Semantic Search for Academic Library Resources: Hybrid Retrieval with Citation-Grounded Generation* (not included in this repository).

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| `failed to connect to the docker API` / `dockerDesktopLinuxEngine` not found | Docker Desktop is not running. Start it, wait until it reports "running", and retry. |
| Port 5432 is already used | A local PostgreSQL owns it. The project's database deliberately uses host port **5433**, so no change is needed. |
| `port is already allocated` on 8000, 8080 or 5433 | Another program (often a local `uvicorn`, a running Docker `api`, or another Docker project) uses it. Stop that one, or pick free ports with `API_PORT`, `WEB_PORT` and `DB_PORT` in `.env` (see [Configuration](#configuration)). `docker ps` shows which container holds a port. |
| `password authentication failed for user "user"` in local development | `DATABASE_URL` points at the wrong server. It must use the Docker database's host port (`DB_PORT`, default **5433**), not 5432. |
| `OSError: [Errno 22] Invalid argument` when importing Python packages or running npm | The virtual environment or `node_modules` is inside a OneDrive folder. Create them outside it. |
| Web app shows "Cannot reach the server" | The API is not running, or the browser's origin is missing from `CORS_ORIGINS`. Check `docker compose --profile app ps` and the API logs. |
| After changing `PUBLIC_API_URL` the web app still calls the old address | It is baked into the web image. Rebuild: `docker compose --profile app up -d --build web`. |
| AI features say "not configured" | No key for the selected provider. Set `GEMINI_API_KEY` in `.env`, then `docker compose --profile app up -d --force-recreate api` (or restart `uvicorn`). |
| AI features say the service is overloaded or rate-limited | Free tiers have limits and are sometimes busy. Wait a minute and retry; the client already falls back to a lighter model once. |
| *Ask the library* fails with "Could not reach Gemini: ReadTimeout" | The main model took longer than the 60 s limit (the default `gemini-flash-latest` is a slow "thinking" model). Set `GEMINI_MODEL=gemini-flash-lite-latest` in `.env`, then `docker compose --profile app up -d --force-recreate api`. The fallback model is only used on "overloaded" errors, not on timeouts. |
| API container exits at start with "Refusing to start in production" | `APP_ENV=production` with the default secrets. Set a real `JWT_SECRET` (32+ characters) and `ADMIN_PASSWORD`. |
| First search is slow | The embedding model loads on first use (a few seconds). Later searches take milliseconds. |
| A resource's PDF download returns 404 | Its file is missing from the `uploads/` folder (for example after emptying it). Re-attach the file on the Manage page, or reset with `down -v` and an empty `uploads/` folder. |
| Forgot the admin password | Create a second admin with a different email (see [Accounts and roles](#accounts-and-roles)), sign in as it and remove the old one. No data is lost. |
| Cannot demote or delete an admin ("only admin account") | The last remaining admin is protected. Make another user an admin first, then change or remove this one. |

## Limitations

- Hybrid scores come from rank fusion, so they order results but are not a meaningful "% match"; the UI shows the score only for semantic and keyword modes.
- The embedding model is small and English-focused. Other languages will work poorly.
- Scanned PDFs without a text layer are rejected (no OCR).
- AI answers depend on the retrieved passages and on the language model; always check the cited sources. Free LLM tiers have rate limits and are sometimes overloaded (the client retries once with a lighter model).
- The JWT is stored in the browser's `localStorage`, which is simple but exposed to XSS; the frontend never renders model or document text as HTML.
- Search history stores only the query text, not the filters used.
- Resources have generated gradient covers because the library data contains no cover images.

## Project structure

```
backend/
  main.py, config.py, database.py, models.py, schemas.py, auth.py, embeddings.py
  routers/     auth, users, resources, search, bookmarks, history, ai, loans, notifications
  services/    ingestion (extract/clean/chunk/embed), search, rag, llm
  scripts/     seed_admin, seed_data, evaluate, compare_methods, check_llm
  alembic/     database migrations
  tests/       pytest suites
frontend/      React app (src/pages, src/components, src/test), Dockerfile, nginx.conf
data/          seed.json, docs/ (long sample texts), eval_queries.json, eval_results.*, comparison_results.json
docker/        container entrypoint
Dockerfile     API image · docker-compose.yml  database (+ api, web with --profile app)
requirements.txt (runtime, pinned) · requirements-dev.txt (adds pytest) · .env.example
```
