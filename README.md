# Semantic Note Finder

This project is a semantic note search application using React, FastAPI, and PostgreSQL with pgvector.

## Prerequisites

- Docker & Docker Compose
- Python 3.8+
- Node.js & npm

## Getting Started

### 1. Start the Database

The database runs in a Docker container.

```bash
docker-compose up -d
```

This starts a PostgreSQL instance with `pgvector` extension on port `5432`.

### 2. Start the Backend

Open a new terminal.

1.  Navigate to the root directory (if not already there).
2.  Create a virtual environment (optional but recommended):
    ```bash
    python -m venv .venv
    # Windows
    .venv\Scripts\activate
    # Mac/Linux
    source .venv/bin/activate
    ```
3.  Install dependencies:
    ```bash
    pip install -r backend/requirements.txt
    ```
4.  Run the server (from the **root** directory):
    ```bash
    uvicorn backend.main:app --reload
    ```

The backend API will be available at `http://localhost:8000`.
API Documentation: `http://localhost:8000/docs`

### 3. Start the Frontend

Open a new terminal.

1.  Navigate to the frontend directory:
    ```bash
    cd frontend
    ```
2.  Install dependencies:
    ```bash
    npm install
    ```
3.  Start the development server:
    ```bash
    npm run dev
    ```

The frontend will be available at `http://localhost:5173` (or the port shown in the terminal).
