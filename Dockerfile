# API image: FastAPI + sentence-transformers (CPU only).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/opt/hf \
    UPLOAD_DIR=/app/uploads

WORKDIR /app

# CPU-only PyTorch first: the default wheel bundles CUDA and is several GB larger.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install -r requirements.txt

# Bake the embedding model into the image so the container never downloads it at start-up.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY alembic.ini .
COPY backend ./backend
COPY data ./data
COPY docker/entrypoint.sh /entrypoint.sh

RUN useradd --create-home app \
    && mkdir -p /app/uploads \
    && chown -R app:app /app /opt/hf \
    && chmod -R u+rwX /app \
    && sed -i 's/\r$//' /entrypoint.sh \
    && chmod +x /entrypoint.sh
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/', timeout=4)"

ENTRYPOINT ["/entrypoint.sh"]
