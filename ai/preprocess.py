import logging
import os
import sys

from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec
from sentence_transformers import SentenceTransformer

load_dotenv()

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "src"))
from src.helper import EMBEDDING_MODEL_NAME, EMBEDDING_DIMENSIONS

logger     = logging.getLogger(__name__)
_INDEX_NAME = "resumes"



_embedding_model: SentenceTransformer | None = None
_index = None


def _get_embedding_model() -> SentenceTransformer:
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = SentenceTransformer(
            EMBEDDING_MODEL_NAME,
        )
    return _embedding_model


def _get_index():
    global _index
    if _index is not None:
        return _index

    api_key = os.getenv("PINECONE_API_KEY")
    if not api_key:
        raise ValueError("PINECONE_API_KEY not found in environment.")

    pc               = Pinecone(api_key=api_key)
    existing_indexes = pc.list_indexes().names()

    if _INDEX_NAME not in existing_indexes:
        logger.info(f"Creating Pinecone index '{_INDEX_NAME}' ({EMBEDDING_DIMENSIONS} dims)...")
        pc.create_index(
            name=_INDEX_NAME,
            dimension=EMBEDDING_DIMENSIONS,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )

    _index = pc.Index(_INDEX_NAME)
    logger.info(f"Connected to Pinecone index: {_INDEX_NAME}")
    return _index


def _namespace(company_id: int) -> str:
    return f"company_{company_id}"


# ── Public API ────────────────────────────────────────────────

def embed(text: str) -> list[float]:
    return _get_embedding_model().encode(
        text,
        normalize_embeddings=True,
    ).tolist()


def upsert_resume(resume_id: str, resume_text: str,
                  metadata: dict, company_id: int) -> None:
    vector = embed(resume_text)
    _get_index().upsert(
        vectors=[{"id": resume_id, "values": vector, "metadata": metadata}],
        namespace=_namespace(company_id),
    )


def vector_search(job_description: str, company_id: int,
                  top_k: int = 10, metadata_filter: dict = None) -> list[dict]:
    query_text = f"Represent this sentence for searching relevant passages: {job_description}"
    query_vec  = embed(query_text)

    query_kwargs = dict(
        vector=query_vec,
        top_k=top_k,
        include_metadata=True,
        namespace=_namespace(company_id),
    )
    if metadata_filter:
        query_kwargs["filter"] = metadata_filter

    return _get_index().query(**query_kwargs)["matches"]