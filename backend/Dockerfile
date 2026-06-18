FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application source
COPY app ./app

# Alembic migration config and version files — required by init_db() at startup
COPY alembic.ini .
COPY migrations/ ./migrations/

RUN mkdir -p /app/data

EXPOSE 8000

# UVICORN_WORKERS=1: the in-process SnapshotCache and ImageProcessingQueue are
# per-worker. Multiple workers would each hold an independent cache, causing
# redundant upstream fetches and duplicate CLAHE work.
# Scale-out path: migrate cache/queue to Redis, then increase workers freely.
ENV UVICORN_WORKERS=1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-1}"]
