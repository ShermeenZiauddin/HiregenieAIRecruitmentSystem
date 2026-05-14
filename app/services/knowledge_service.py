"""
knowledge_service.py
Handles extraction and indexing of company JD templates into Pinecone.
Onboarding docs are stored directly in B2 (no Pinecone indexing needed).
Runs in a background thread so the HTTP request returns immediately.
"""
import io
import logging
import os
import threading
import uuid
from typing import Literal

from flask import current_app

logger = logging.getLogger(__name__)

# ── in-memory job tracker ──────────────────────────────────────────────────
# { job_id: { "status": "processing"|"done"|"error", "message": str, "file": str } }
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()


def get_job_status(job_id: str) -> dict | None:
    with _jobs_lock:
        return _jobs.get(job_id)


def _set_job(job_id: str, status: str, message: str = "", filename: str = ""):
    with _jobs_lock:
        _jobs[job_id] = {"status": status, "message": message, "file": filename}


# ── text extraction ────────────────────────────────────────────────────────

def _extract_text(file_bytes: bytes, filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        return _extract_pdf(file_bytes)
    elif ext in ("docx", "doc"):
        return _extract_docx(file_bytes)
    else:
        try:
            return file_bytes.decode("utf-8", errors="ignore")
        except Exception:
            return ""


def _extract_pdf(data: bytes) -> str:
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
        return "\n".join(text_parts)
    except ImportError:
        pass
    try:
        import pypdf
        reader = pypdf.PdfReader(io.BytesIO(data))
        return "\n".join(p.extract_text() or "" for p in reader.pages)
    except Exception as e:
        logger.error(f"[KnowledgeService] PDF extract failed: {e}")
        return ""


def _extract_docx(data: bytes) -> str:
    try:
        import docx
        doc = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    except Exception as e:
        logger.error(f"[KnowledgeService] DOCX extract failed: {e}")
        return ""


# ── chunking ───────────────────────────────────────────────────────────────

def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    words = text.split()
    chunks, i = [], 0
    while i < len(words):
        chunk = " ".join(words[i:i + chunk_size])
        if chunk.strip():
            chunks.append(chunk)
        i += chunk_size - overlap
    return chunks


# ── Pinecone indexing (JD templates only) ─────────────────────────────────

def _index_chunks(chunks: list[str], doc_id: str, doc_type: str,
                  company_id: int, filename: str) -> None:
    """Embed and upsert chunks into Pinecone (JD templates only)."""
    from app.services.pinecone_service import _get_embed_model, _get_pinecone_index

    index = _get_pinecone_index()
    namespace = f"company_{company_id}"
    model = _get_embed_model()
    vectors = []
    for i, chunk in enumerate(chunks):
        vec = model.encode(chunk, normalize_embeddings=True).tolist()
        vectors.append({
            "id": f"{doc_type}_{doc_id}_chunk_{i}",
            "values": vec,
            "metadata": {
                "doc_id": doc_id,
                "doc_type": doc_type,
                "filename": filename,
                "company_id": company_id,
                "chunk_index": i,
                "text": chunk[:500],
            }
        })

    for batch_start in range(0, len(vectors), 100):
        batch = vectors[batch_start:batch_start + 100]
        index.upsert(vectors=batch, namespace=namespace)

    logger.info(f"[KnowledgeService] Indexed {len(vectors)} chunks for {doc_type} doc '{filename}' "
                f"(company {company_id})")


# ── public API ─────────────────────────────────────────────────────────────

def process_document_async(
    file_bytes: bytes,
    filename: str,
    doc_type: Literal["jd", "onboarding"],
    company_id: int,
) -> str:
    """
    Kick off background processing. Returns a job_id immediately.
    Poll /api/knowledge/status/<job_id> for progress.

    - doc_type="jd"        → extract text, index in Pinecone
    - doc_type="onboarding"→ upload raw file to B2 only (no Pinecone)
    """
    job_id = str(uuid.uuid4())
    _set_job(job_id, "processing", f"Processing {filename}…", filename)

    # Capture the app instance here (in the request context) so the
    # background thread can push its own application context.
    app = current_app._get_current_object()

    def _run():
        with app.app_context():
            try:
                # ── Onboarding: straight to B2, no Pinecone ────────────────────
                if doc_type == "onboarding":
                    from app.services.storage import (
                        upload_onboarding_template, delete_onboarding_template,
                        onboarding_template_exists,
                    )
                    from app.services.db_service import (
                        save_onboarding_template_key, get_onboarding_template_key,
                    )
                    # Delete old template from B2 if one exists
                    old_key, _ = get_onboarding_template_key(company_id)
                    if old_key and onboarding_template_exists(old_key):
                        try:
                            delete_onboarding_template(old_key)
                        except Exception as _de:
                            logger.warning(f"[KnowledgeService] Could not delete old template {old_key}: {_de}")

                    # Upload raw bytes directly — no extraction, no chunking
                    b2_key = upload_onboarding_template(
                        io.BytesIO(file_bytes), filename, company_id
                    )
                    save_onboarding_template_key(company_id, b2_key, filename)
                    logger.info(f"[KnowledgeService] Onboarding template uploaded to B2: {b2_key}")
                    _set_job(job_id, "done", f"✅ Template '{filename}' uploaded.", filename)
                    return

                # ── JD template: extract text → Pinecone ──────────────────────
                text = _extract_text(file_bytes, filename)
                if not text.strip():
                    _set_job(job_id, "error", f"Could not extract text from {filename}.", filename)
                    return

                chunks = _chunk_text(text)
                if not chunks:
                    _set_job(job_id, "error", "Document appears empty.", filename)
                    return

                doc_id = str(uuid.uuid4())
                _index_chunks(chunks, doc_id, doc_type, company_id, filename)
                _set_job(job_id, "done",
                         f"✅ '{filename}' indexed ({len(chunks)} chunks).", filename)

            except Exception as e:
                logger.error(f"[KnowledgeService] Background job failed: {e}")
                _set_job(job_id, "error", f"Failed to process '{filename}': {e}", filename)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return job_id