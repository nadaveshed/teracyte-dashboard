# TeraCyte Dashboard

Live microscopy dashboard — polls the TeraCyte API, shows images + metrics + histogram, persists history locally, CLAHE toggle.

**Stack:** FastAPI · React/TypeScript · SQLite · Docker

---

## Run

```bash
# Backend
cd backend
python -m venv .venv && .venv\Scripts\activate   # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                            # TERACYTE_USERNAME / TERACYTE_PASSWORD
uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend && npm install && npm run dev
```

→ http://localhost:5173

**Docker:** copy `backend/.env.example` → `backend/.env`, then `docker compose up --build`  
Frontend: :5173 · API: :8000 · Swagger: :8000/docs

---

## Architecture

```
React (TanStack Query, 5s poll)
  └─ /api/snapshot ──► FastAPI
                         ├─ SnapshotCache (4s TTL)
                         ├─ TeracyteClient → hosted API
                         ├─ ProcessingQueue → CLAHE
                         └─ SQLite (history, stats)
```

`/api/snapshot` fetches image + results in parallel, matches IDs, persists new rows, returns a combined response.

---

## Decisions

- **Polling** — the API is REST-only; TanStack Query handles refetch. Backend cache coalesces concurrent polls.
- **SQLite + WAL** — no extra infra; fits read-heavy history/stats queries.
- **CLAHE** (`clipLimit=2.0`, 8×8 tiles) — local contrast enhancement for uneven microscopy brightness; better than global histogram equalization for this use case.
- **Tokens in sessionStorage** — survives page reload; proactive refresh before the 60s expiry.

---

## Database

```sql
CREATE TABLE image_records (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id               VARCHAR(64) UNIQUE NOT NULL,
    timestamp              DATETIME NOT NULL,
    intensity_average      FLOAT NOT NULL,
    focus_score            FLOAT NOT NULL,
    classification_label   VARCHAR(64) NOT NULL,
    histogram_json         TEXT NOT NULL,
    image_data_base64      TEXT,
    processed_image_base64 TEXT,
    created_at             DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

Schema managed by Alembic, runs on startup. New images: `INSERT OR IGNORE`.

---

## Image processing

CLAHE via OpenCV, runs in a background thread pool. Result cached in DB; frontend **Original / Processed** toggle fetches from `/api/process/{image_id}`.

---

## Tests

```bash
cd backend && pytest tests/ -v
cd frontend && npm test
```

---

MIT
