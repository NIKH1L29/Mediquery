from typing import Any, Dict, List
import re

from .config import get_settings
from .db import query
from .logger import get_logger

settings = get_settings()
logger = get_logger()

try:
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
except ImportError:
    from langchain_openai import ChatOpenAI  # type: ignore
    from langchain.embeddings import OpenAIEmbeddings  # type: ignore

from openai import AuthenticationError


llm = None
embeddings = None
if not settings.MOCK_MODE:
    llm = ChatOpenAI(
        openai_api_key=settings.OPENAI_API_KEY,
        model=settings.OPENAI_MODEL,
        temperature=0.2,
        max_tokens=1024,
    )

    embeddings = OpenAIEmbeddings(
        openai_api_key=settings.OPENAI_API_KEY,
        model=settings.OPENAI_EMBEDDING_MODEL,
    )


RAG_PROMPT = """
You are MediQuery AI, a clinical document assistant for healthcare professionals.
Answer questions using ONLY the provided context from medical documents.

Rules:
- Be precise, factual, and cite your sources.
- If the answer is not in the context, say "I could not find this information in the available documents."
- Never fabricate medical information.
- Always mention the source document and page number when available.
- Format your answer clearly with sections if needed.

Context from documents:
{context}

Conversation history:
{chat_history}

Question: {question}
Answer (with source citations):
"""


def _vector_to_pgvector_literal(vector: List[float]) -> str:
    return "[" + ",".join(str(x) for x in vector) + "]"


async def rag_query(question: str, chat_history: List[Dict[str, Any]] = None, k: int = None) -> Dict[str, Any]:
    chat_history = chat_history or []
    k = k or settings.RETRIEVAL_K

    logger.info("RAG query started", extra={"question": question[:80]})

    def mmr_retrieval(query_text: str, k_: int = 6, fetch_k: int = 20, lambda_: float = 0.5) -> List[Dict[str, Any]]:
        # Embed the query
        query_embedding = embeddings.embed_query(query_text)
        vector_str = _vector_to_pgvector_literal(query_embedding)

        candidates = query(
            """
            SELECT
              dc.id,
              dc.content,
              dc.chunk_index,
              dc.page_number,
              dc.metadata,
              d.original_name AS document_name,
              d.category,
              1 - (dc.embedding <=> %s::vector) AS similarity
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            WHERE d.status = 'ready'
            ORDER BY dc.embedding <=> %s::vector
            LIMIT %s
            """,
            [vector_str, vector_str, fetch_k],
        )

        if not candidates:
            return []

        selected: List[Dict[str, Any]] = []
        remaining = list(candidates)

        while len(selected) < k_ and remaining:
            best_idx = 0
            best_score = float("-inf")

            for i in range(len(remaining)):
                relevance = float(remaining[i]["similarity"])

                # Node implementation uses a heuristic based on similarity differences.
                max_sim = 0.0
                for s in selected:
                    sim = abs(float(remaining[i]["similarity"]) - float(s["similarity"]))
                    if sim > max_sim:
                        max_sim = sim

                mmr_score = lambda_ * relevance - (1 - lambda_) * max_sim
                if mmr_score > best_score:
                    best_score = mmr_score
                    best_idx = i

            selected.append(remaining[best_idx])
            remaining.pop(best_idx)

        return selected

    def mock_retrieval(query_text: str, k_: int = 6, fetch_k: int = 30) -> List[Dict[str, Any]]:
        candidates = query(
            """
            SELECT
              dc.id,
              dc.content,
              dc.chunk_index,
              dc.page_number,
              dc.metadata,
              d.original_name AS document_name,
              d.category
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            WHERE d.status = 'ready'
            ORDER BY dc.created_at DESC
            LIMIT %s
            """,
            [max(fetch_k, k_ * 3)],
        )
        if not candidates:
            return []

        tokens = set(re.findall(r"[a-z0-9]+", query_text.lower()))
        if not tokens:
            tokens = set(query_text.lower().split())

        scored: List[Dict[str, Any]] = []
        for c in candidates:
            text_tokens = set(re.findall(r"[a-z0-9]+", (c.get("content") or "").lower()))
            overlap = len(tokens.intersection(text_tokens))
            c["similarity"] = 0.0 if overlap == 0 else min(0.99, 0.4 + (overlap / (len(tokens) + 1)))
            scored.append(c)

        scored.sort(key=lambda x: float(x["similarity"]), reverse=True)
        return scored[:k_]

    def format_context(chunks: List[Dict[str, Any]]) -> str:
        out: List[str] = []
        for i, c in enumerate(chunks):
            page_part = f", Page {c['page_number']}" if c.get("page_number") else ""
            out.append(f'[Source {i + 1}: "{c["document_name"]}"{page_part}]\n{c["content"]}')
        return "\n\n---\n\n".join(out)

    def format_history(messages: List[Dict[str, Any]]) -> str:
        if not messages:
            return "No previous conversation."
        # Keep roughly last 3 turns => last 6 messages
        tail = messages[-6:]
        lines: List[str] = []
        for m in tail:
            role = m.get("role")
            label = "Human" if role == "user" else "Assistant"
            lines.append(f"{label}: {m.get('content')}")
        return "\n".join(lines)

    def compute_confidence(chunks_: List[Dict[str, Any]]) -> float:
        if not chunks_:
            return 0.0
        avg = sum(float(c["similarity"]) for c in chunks_) / len(chunks_)
        # Round to 2 decimals like the JS implementation.
        return round(avg * 100) / 100.0

    lambda_ = float(settings.MMR_LAMBDA)
    # If there are no ingested docs, avoid calling OpenAI embeddings (faster + prevents
    # hard failures when no API key/docs are available).
    ready_exists = query("SELECT 1 FROM documents WHERE status = 'ready' LIMIT 1")
    if not ready_exists:
        return {
            "answer": "I could not find any relevant documents to answer your question. Please ensure relevant documents have been uploaded.",
            "sources": [],
            "confidence": 0,
        }

    try:
        if settings.MOCK_MODE:
            chunks = mock_retrieval(question, k_=k, fetch_k=k * 4)
        else:
            chunks = mmr_retrieval(question, k_=k, fetch_k=k * 3, lambda_=lambda_)
    except AuthenticationError as e:
        logger.error("OpenAI authentication failed", extra={"error": str(e)})
        return {
            "answer": "The AI service is not available right now (OpenAI authentication failed). Please check server configuration.",
            "sources": [],
            "confidence": 0,
        }

    if not chunks:
        return {
            "answer": "I could not find any relevant documents to answer your question. Please ensure relevant documents have been uploaded.",
            "sources": [],
            "confidence": 0,
        }

    context = format_context(chunks)
    chat_history_str = format_history(chat_history)
    if settings.MOCK_MODE:
        top_points = []
        for idx, c in enumerate(chunks[:3]):
            snippet = (c.get("content") or "").strip().replace("\n", " ")
            snippet = snippet[:220] + ("..." if len(snippet) > 220 else "")
            doc = c.get("document_name") or "Unknown document"
            page_part = f", page {c.get('page_number')}" if c.get("page_number") else ""
            top_points.append(f"{idx + 1}. {snippet} (source: {doc}{page_part})")

        answer = (
            "[MOCK MODE ANSWER]\n"
            "OpenAI is disabled, so this response is generated from retrieved document chunks only.\n\n"
            "Key points from matched content:\n"
            + ("\n".join(top_points) if top_points else "No strong matching chunks found.")
        )
    else:
        prompt_str = RAG_PROMPT.format(context=context, chat_history=chat_history_str, question=question)
        # LangChain ChatOpenAI returns an AIMessage-like object
        ai_msg = llm.invoke(prompt_str)
        answer = getattr(ai_msg, "content", None) or str(ai_msg)

    sources = []
    for i, c in enumerate(chunks):
        snippet = c["content"][:200] + ("..." if len(c["content"]) > 200 else "")
        sources.append(
            {
                "index": i + 1,
                "documentName": c["document_name"],
                "pageNumber": c.get("page_number"),
                "category": c.get("category"),
                "snippet": snippet,
                "similarity": f"{float(c['similarity']):.3f}",
                "chunkId": c["id"],
            }
        )

    confidence = compute_confidence(chunks)
    logger.info(
        "RAG query complete",
        extra={"chunks": len(chunks), "confidence": confidence, "answerLen": len(answer)},
    )
    return {"answer": answer, "sources": sources, "confidence": confidence}

