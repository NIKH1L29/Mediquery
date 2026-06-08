import json
import os
import uuid
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, EmailStr
from starlette.middleware.base import BaseHTTPMiddleware

from .auth import authenticate_user, create_access_token, hash_password, require_role, verify_password
from .config import get_settings
from .db import query
from .logger import get_logger
from .audit import audit_log
from .rag import rag_query
from .celery_app import celery_app
from .tasks import ingest_document_task  # noqa: F401  (ensures task is registered)


settings = get_settings()
logger = get_logger()

app = FastAPI(title="MediQuery AI")


class HelmetLikeMiddleware(BaseHTTPMiddleware):
    """
    Minimal equivalent of Helmet.js defaults.
    """

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "geolocation=()")
        return response


app.add_middleware(HelmetLikeMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.CORS_ORIGIN],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"error": exc.errors()})


class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    name: str
    role: str = "staff"


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class CreateConversationIn(BaseModel):
    title: Optional[str] = None


class ChatQueryIn(BaseModel):
    question: str
    conversationId: Optional[str] = None


api_router_prefix = "/api"


@app.get("/health")
def health():
    try:
        query("SELECT 1")
        return {"status": "ok", "db": "connected", "timestamp": __import__("datetime").datetime.now().isoformat()}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "error", "db": "disconnected"})


@app.get(f"{api_router_prefix}/system/mode")
def system_mode():
    mode = "mock" if settings.MOCK_MODE else "live"
    return {
        "mode": mode,
        "mockMode": settings.MOCK_MODE,
        "openaiConfigured": bool(settings.OPENAI_API_KEY),
    }


# -----------------------------
# Auth
# -----------------------------
@app.post(f"{api_router_prefix}/auth/register", status_code=201)
def register(payload: RegisterIn, request: Request):
    if payload.role not in ("admin", "staff", "viewer"):
        raise HTTPException(status_code=400, detail="Invalid role")

    existing = query("SELECT id FROM users WHERE email = %s", [payload.email])
    if existing:
        return JSONResponse(status_code=409, content={"error": "Email already registered"})

    hashed = hash_password(payload.password)
    rows = query(
        """
        INSERT INTO users (email, password, name, role)
        VALUES (%s, %s, %s, %s)
        RETURNING id, email, name, role
        """,
        [payload.email, hashed, payload.name, payload.role],
    )

    user = rows[0]
    audit_log(
        action="USER_REGISTER",
        resource="users",
        resource_id=str(user["id"]),
        ip_address=request.client.host if request.client else None,
    )

    token = create_access_token(str(user["id"]))
    return {"token": token, "user": user}


@app.post(f"{api_router_prefix}/auth/login")
def login(payload: LoginIn, request: Request):
    rows = query(
        "SELECT * FROM users WHERE email = %s AND is_active = TRUE",
        [payload.email],
    )
    if not rows:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    user_row = rows[0]
    valid = verify_password(payload.password, user_row["password"])
    if not valid:
        audit_log(
            action="LOGIN_FAILED",
            resource="users",
            details={"email": payload.email},
            ip_address=request.client.host if request.client else None,
        )
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_access_token(str(user_row["id"]))
    audit_log(
        user_id=str(user_row["id"]),
        action="LOGIN_SUCCESS",
        resource="users",
        ip_address=request.client.host if request.client else None,
    )

    # Remove password from response
    user = {k: v for k, v in user_row.items() if k != "password"}
    return {"token": token, "user": user}


@app.get(f"{api_router_prefix}/auth/me")
def me(user: Dict[str, Any] = Depends(authenticate_user)):
    return {"user": user}


# -----------------------------
# Documents
# -----------------------------
@app.get(f"{api_router_prefix}/documents")
def list_documents(user: Dict[str, Any] = Depends(authenticate_user)):
    rows = query(
        """
        SELECT d.id, d.original_name, d.category, d.chunk_count,
               d.status, d.file_size, d.created_at,
               u.name AS uploaded_by_name
        FROM documents d
        LEFT JOIN users u ON u.id = d.uploaded_by
        ORDER BY d.created_at DESC
        """
    )
    return {"documents": rows}


@app.get(f"{api_router_prefix}/documents/{{document_id}}")
def get_document(document_id: str, user: Dict[str, Any] = Depends(authenticate_user)):
    rows = query(
        """
        SELECT d.*, u.name AS uploaded_by_name
        FROM documents d
        LEFT JOIN users u ON u.id = d.uploaded_by
        WHERE d.id = %s
        """,
        [document_id],
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"document": rows[0]}


@app.post(f"{api_router_prefix}/documents/upload", status_code=202)
def upload_document(
    request: Request,
    file: UploadFile = File(...),
    category: str = Form("general"),
    user: Dict[str, Any] = Depends(require_role("admin")),
):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    upload_dir = settings.UPLOAD_DIR
    os.makedirs(upload_dir, exist_ok=True)

    # Save file
    contents = file.file.read()
    max_bytes = int(settings.MAX_FILE_SIZE_MB) * 1024 * 1024
    if len(contents) > max_bytes:
        raise HTTPException(status_code=400, detail="File too large")

    ext = os.path.splitext(file.filename)[1].lower()
    stored_filename = f"{uuid.uuid4()}{ext}"
    file_path = os.path.join(upload_dir, stored_filename)
    with open(file_path, "wb") as f:
        f.write(contents)

    rows = query(
        """
        INSERT INTO documents
          (id, filename, original_name, file_size, mime_type, category, uploaded_by, status)
        VALUES
          (%s, %s, %s, %s, %s, %s, %s, 'processing')
        RETURNING *
        """,
        [
            uuid.uuid4(),
            stored_filename,
            file.filename,
            len(contents),
            file.content_type,
            category,
            user["id"],
        ],
    )

    doc = rows[0]

    audit_log(
        user_id=str(user["id"]),
        action="DOCUMENT_UPLOAD",
        resource="documents",
        resource_id=str(doc["id"]),
        details={"filename": doc.get("original_name"), "category": category},
        ip_address=request.client.host if request.client else None,
    )

    # Enqueue ingestion
    celery_app.send_task("tasks.ingest_document", args=[str(doc["id"]), file_path])

    return {"message": "Document uploaded. Ingestion started in background.", "document": doc}


@app.delete(f"{api_router_prefix}/documents/{{document_id}}")
def delete_document(
    document_id: str,
    request: Request,
    user: Dict[str, Any] = Depends(require_role("admin")),
):
    rows = query("SELECT filename FROM documents WHERE id = %s", [document_id])
    if not rows:
        raise HTTPException(status_code=404, detail="Document not found")

    upload_dir = settings.UPLOAD_DIR
    file_path = os.path.join(upload_dir, rows[0]["filename"])
    if os.path.exists(file_path):
        os.remove(file_path)

    query("DELETE FROM documents WHERE id = %s", [document_id])

    audit_log(
        user_id=str(user["id"]),
        action="DOCUMENT_DELETE",
        resource="documents",
        resource_id=document_id,
        ip_address=request.client.host if request.client else None,
    )

    return {"message": "Document deleted successfully"}


# -----------------------------
# Chat
# -----------------------------
@app.post(f"{api_router_prefix}/chat/conversations")
def create_conversation(
    payload: CreateConversationIn,
    user: Dict[str, Any] = Depends(authenticate_user),
):
    title = payload.title or "New Conversation"
    rows = query(
        "INSERT INTO conversations (user_id, title) VALUES (%s, %s) RETURNING *",
        [user["id"], title],
    )
    return {"conversation": rows[0]}


@app.get(f"{api_router_prefix}/chat/conversations")
def list_conversations(user: Dict[str, Any] = Depends(authenticate_user)):
    rows = query(
        """
        SELECT c.*,
               (SELECT content
                  FROM messages
                 WHERE conversation_id = c.id
                 ORDER BY created_at DESC
                 LIMIT 1) AS last_message
        FROM conversations c
        WHERE c.user_id = %s
        ORDER BY c.updated_at DESC
        """,
        [user["id"]],
    )
    return {"conversations": rows}


@app.get(f"{api_router_prefix}/chat/conversations/{{conversation_id}}/messages")
def get_messages(
    conversation_id: str,
    user: Dict[str, Any] = Depends(authenticate_user),
):
    conv = query(
        "SELECT id FROM conversations WHERE id = %s AND user_id = %s",
        [conversation_id, user["id"]],
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    rows = query(
        "SELECT * FROM messages WHERE conversation_id = %s ORDER BY created_at ASC",
        [conversation_id],
    )
    return {"messages": rows}


@app.post(f"{api_router_prefix}/chat/query")
async def chat_query(
    payload: ChatQueryIn,
    request: Request,
    user: Dict[str, Any] = Depends(authenticate_user),
):
    question = (payload.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required")

    conv_id = payload.conversationId
    if not conv_id:
        rows = query(
            "INSERT INTO conversations (user_id, title) VALUES (%s, %s) RETURNING id",
            [user["id"], question[:60]],
        )
        conv_id = str(rows[0]["id"])

    history_rows = query(
        """
        SELECT role, content
        FROM messages
        WHERE conversation_id = %s
        ORDER BY created_at DESC
        LIMIT 10
        """,
        [conv_id],
    )
    chat_history = list(reversed(history_rows))

    query(
        "INSERT INTO messages (conversation_id, role, content) VALUES (%s, 'user', %s)",
        [conv_id, question],
    )

    rag = await rag_query(question, chat_history=chat_history, k=settings.RETRIEVAL_K)
    answer = rag["answer"]
    sources = rag["sources"]
    confidence = rag["confidence"]

    message_rows = query(
        """
        INSERT INTO messages (conversation_id, role, content, sources, confidence)
        VALUES (%s, 'assistant', %s, %s::jsonb, %s)
        RETURNING *
        """,
        [conv_id, answer, json.dumps(sources), confidence],
    )

    query("UPDATE conversations SET updated_at = NOW() WHERE id = %s", [conv_id])

    audit_log(
        user_id=str(user["id"]),
        action="CHAT_QUERY",
        resource="conversations",
        resource_id=conv_id,
        details={
            "question": question[:100],
            "confidence": confidence,
            "sourceCount": len(sources),
        },
        ip_address=request.client.host if request.client else None,
    )

    return {
        "conversationId": conv_id,
        "message": message_rows[0],
        "answer": answer,
        "sources": sources,
        "confidence": confidence,
    }


@app.delete(f"{api_router_prefix}/chat/conversations/{{conversation_id}}")
def delete_conversation(
    conversation_id: str,
    user: Dict[str, Any] = Depends(authenticate_user),
):
    rows = query(
        "DELETE FROM conversations WHERE id = %s AND user_id = %s RETURNING id",
        [conversation_id, user["id"]],
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"message": "Conversation deleted"}

