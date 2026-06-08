# MediQuery AI (Python)

MediQuery AI is a production-style clinical document assistant built with FastAPI, PostgreSQL + pgvector, Celery, Redis, and OpenAI.  
It supports secure authentication, PDF ingestion, retrieval-augmented generation (RAG), and conversation history.

## Why This Project Stands Out

- End-to-end AI backend architecture (API + async ingestion + vector search)
- Role-based auth (`admin`, `staff`, `viewer`) with JWT
- Audit logging for security-sensitive actions
- Dockerized local setup for fast demo in interviews
- Real-world database design with pgvector-based semantic retrieval

## Tech Stack

- Python 3.11
- FastAPI + Uvicorn
- PostgreSQL 16 + pgvector
- Celery + Redis
- LangChain + OpenAI embeddings/chat models

## Project Structure

```text
mediquery/
├── app/
│   ├── main.py           # FastAPI endpoints
│   ├── auth.py           # Password hashing + JWT verification
│   ├── rag.py            # Retrieval + LLM answer generation
│   ├── ingest.py         # PDF extraction, chunking, embeddings
│   ├── tasks.py          # Celery background jobs
│   ├── db.py             # PostgreSQL query helpers
│   ├── config.py         # Environment settings
│   ├── audit.py          # Audit trail writes
│   └── logger.py         # Structured logging
├── sql/
│   └── schema.sql        # Tables + vector extension setup
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Quick Start (Docker)

1. Create your env file

```bash
cp .env.example .env
```

2. Edit `.env` and set:
- `OPENAI_API_KEY`
- `JWT_SECRET`

3. Start services

```bash
docker-compose up -d --build
```

4. API base URL

```text
http://localhost:5000
```

5. Health check

```bash
curl http://localhost:5000/health
```

## Manual Local Run (Without Docker)

1. Create a virtual environment and install deps

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
```

2. Start PostgreSQL (+ pgvector) and Redis locally.

3. Set env vars from `.env.example`.

4. Run API:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 5000 --reload
```

5. Run worker (new terminal):

```bash
celery -A app.celery_app:celery_app worker --loglevel=info
```

## Main API Endpoints

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`
- `GET /api/documents`
- `POST /api/documents/upload` (admin only)
- `DELETE /api/documents/{document_id}` (admin only)
- `POST /api/chat/conversations`
- `GET /api/chat/conversations`
- `GET /api/chat/conversations/{conversation_id}/messages`
- `POST /api/chat/query`

## Demo Flow for Interview

1. Register/login and copy JWT
2. Upload a sample PDF as admin
3. Show ingestion via Celery worker logs
4. Ask a clinical question using `/api/chat/query`
5. Explain returned sources + confidence score
6. Show audit entries in DB for traceability

## Environment Variables (Important)

- `OPENAI_API_KEY` (required)
- `JWT_SECRET` (required)
- `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- `REDIS_URL`
- `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL`
- `CHUNK_SIZE`, `CHUNK_OVERLAP`, `RETRIEVAL_K`, `MMR_LAMBDA`

## Notes

- Legacy JavaScript backend files were removed; this repository now reflects the active Python backend.
- `frontend/` and dependency folders can be removed separately if you are not using any UI in your demo.
