import json
import os
import hashlib
from typing import Any, Dict, List, Tuple

from pypdf import PdfReader
from openai import OpenAIError, RateLimitError

from .config import get_settings
from .db import query
from .logger import get_logger


logger = get_logger()
settings = get_settings()

try:
    # Newer LangChain packaging
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except ImportError:
    from langchain.text_splitter import RecursiveCharacterTextSplitter

try:
    from langchain_openai import OpenAIEmbeddings
except ImportError:
    # Fallback to old import path (depending on LangChain version)
    from langchain.embeddings import OpenAIEmbeddings  # type: ignore


embeddings = None
if not settings.MOCK_MODE:
    embeddings = OpenAIEmbeddings(
        openai_api_key=settings.OPENAI_API_KEY,
        model=settings.OPENAI_EMBEDDING_MODEL,
    )

splitter = RecursiveCharacterTextSplitter(
    chunk_size=settings.CHUNK_SIZE,
    chunk_overlap=settings.CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", " ", ""],
)


def extract_pdf_text(file_path: str) -> Dict[str, Any]:
    """
    Extract text from a PDF file.
    """
    reader = PdfReader(file_path)
    page_texts: List[str] = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        page_texts.append(txt)
    full_text = "\n".join(page_texts)
    return {
        "fullText": full_text,
        "pageCount": len(reader.pages),
        "info": {},
    }


def chunk_text(text: str, metadata: Dict[str, Any] = None) -> List[Any]:
    metadata = metadata or {}
    docs = splitter.create_documents([text], [metadata])
    return docs


def _vector_to_pgvector_literal(vector: List[float]) -> str:
    # pgvector expects a string literal like: [0.1,0.2,...]
    return "[" + ",".join(str(x) for x in vector) + "]"


def _mock_embedding(content: str, dim: int = 1536) -> List[float]:
    """
    Deterministic local embedding generator for interview/demo mode.
    """
    out: List[float] = []
    seed = content.encode("utf-8")
    while len(out) < dim:
        seed = hashlib.sha256(seed).digest()
        for b in seed:
            out.append((b / 127.5) - 1.0)
            if len(out) >= dim:
                break
    return out


def _embed_chunk_content(content: str) -> List[float]:
    """
    Embed one chunk and normalize OpenAI errors into actionable messages.
    """
    if settings.MOCK_MODE:
        return _mock_embedding(content)

    try:
        return embeddings.embed_documents([content])[0]
    except RateLimitError as err:
        # Distinguish quota exhaustion from temporary rate limits.
        err_msg = str(err)
        if "insufficient_quota" in err_msg:
            raise RuntimeError(
                "OpenAI embedding quota exhausted. Update OPENAI_API_KEY billing/quota "
                "or switch to a key with available credits."
            ) from err
        raise RuntimeError(
            "OpenAI rate limit hit while creating embeddings. Retry later or reduce ingestion concurrency."
        ) from err
    except OpenAIError as err:
        raise RuntimeError(f"OpenAI embedding request failed: {err}") from err


def store_chunks(document_id: str, chunks: List[Any]) -> int:
    stored = 0
    for i, chunk in enumerate(chunks):
        content = (chunk.page_content or "").strip()
        if not content:
            continue

        # Node does per-chunk embedding; we keep that behavior for parity.
        vector = _embed_chunk_content(content)

        query(
            """
            INSERT INTO document_chunks
              (document_id, chunk_index, content, page_number, embedding, metadata)
            VALUES
              (%s, %s, %s, %s, %s::vector, %s)
            """,
            [
                document_id,
                i,
                content,
                chunk.metadata.get("page_number") if getattr(chunk, "metadata", None) else None,
                _vector_to_pgvector_literal(vector),
                json.dumps(getattr(chunk, "metadata", None) or {}),
            ],
        )

        stored += 1
        if stored % 20 == 0:
            logger.info(f"Embedded {stored}/{len(chunks)} chunks", extra={"documentId": document_id})

    return stored


def ingest_document(document_id: str, file_path: str) -> Dict[str, Any]:
    logger.info("Starting ingestion", extra={"documentId": document_id, "filePath": file_path})

    try:
        extracted = extract_pdf_text(file_path)
        full_text = extracted["fullText"]
        page_count = extracted["pageCount"]
        logger.info("PDF extracted", extra={"documentId": document_id, "pageCount": page_count, "chars": len(full_text)})

        if not full_text.strip():
            raise RuntimeError("PDF appears to be empty or scanned without extractable text")

        chunks = chunk_text(full_text, {"documentId": document_id, "source": os.path.basename(file_path)})
        logger.info("Text chunked", extra={"documentId": document_id, "chunkCount": len(chunks)})

        stored = store_chunks(document_id, chunks)

        query(
            """
            UPDATE documents
               SET status = 'ready', chunk_count = %s, updated_at = NOW()
             WHERE id = %s
            """,
            [stored, document_id],
        )
        logger.info("Ingestion complete", extra={"documentId": document_id, "stored": stored})
        return {"success": True, "chunkCount": stored}

    except Exception as err:
        # Mark document as failed
        try:
            query(
                """
                UPDATE documents
                   SET status = 'failed', updated_at = NOW()
                 WHERE id = %s
                """,
                [document_id],
            )
        except Exception as update_err:
            logger.error("Failed to mark ingestion failed", extra={"documentId": document_id, "error": str(update_err)})

        logger.error("Ingestion failed", extra={"documentId": document_id, "error": str(err)})
        return {"success": False, "error": str(err)}

