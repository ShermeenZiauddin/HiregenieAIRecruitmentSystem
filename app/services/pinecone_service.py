import logging
import os
import sys

from dotenv import load_dotenv
from pinecone import Pinecone
from sentence_transformers import SentenceTransformer

load_dotenv()

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from src.helper import EMBEDDING_MODEL_NAME, EMBEDDING_DIMENSIONS

logger         = logging.getLogger(__name__)
_JD_INDEX_NAME = "jd-templates"


_embed_model: SentenceTransformer | None = None
_pinecone_index = None


def _get_embed_model() -> SentenceTransformer:
    global _embed_model
    if _embed_model is None:
        _embed_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    return _embed_model


def _get_pinecone_index():
    global _pinecone_index
    if _pinecone_index is None:
        api_key = os.getenv("PINECONE_API_KEY")
        if not api_key:
            raise RuntimeError("PINECONE_API_KEY not set.")
        pc = Pinecone(api_key=api_key)
        _pinecone_index = pc.Index(_JD_INDEX_NAME)
    return _pinecone_index


def _namespace(company_id: int) -> str:
    return f"company_{company_id}"


def _embed(text: str) -> list[float]:
    return _get_embed_model().encode(text, normalize_embeddings=True).tolist()


def _jd_to_document(jd: dict) -> str:
    def listify(val) -> str:
        if isinstance(val, list):
            return ", ".join(str(v) for v in val if v)
        return str(val) if val else ""

    lines = [
        f"Role: {jd.get('role', '')}",
        f"Department: {jd.get('department', '')}",
        f"Experience: {jd.get('experience', '')}",
        f"Job Mode: {jd.get('jobMode', jd.get('job_mode', ''))}",
        f"Job Type: {jd.get('jobType', jd.get('job_type', ''))}",
        f"Minimum Education: {jd.get('minimumEducation', jd.get('minimum_education', ''))}",
        f"Salary: {jd.get('salary', '')}",
        f"Location: {jd.get('address', '')}",
        f"Summary: {jd.get('summary', '')}",
        f"Skills: {listify(jd.get('skills', []))}",
        f"Resume Keywords: {listify(jd.get('resumeKeywords', jd.get('resume_keywords', [])))}",
        f"Benefits: {listify(jd.get('benefitsOffered', jd.get('benefits_offered', [])))}",
    ]
    return "\n".join(line for line in lines if not line.endswith(": "))


def upsert_jd_to_pinecone(jd_id: str, jd: dict, company_id: int) -> None:
    try:
        doc_text = _jd_to_document(jd)
        vector   = _embed(doc_text)

        _get_pinecone_index().upsert(
            vectors=[{
                "id":     f"jd_{jd_id}",
                "values": vector,
                "metadata": {
                    "role":       jd.get("role", ""),
                    "department": jd.get("department", ""),
                    "skills":     jd.get("skills", []),
                    "job_mode":   jd.get("jobMode", jd.get("job_mode", "")),
                    "source":     "hiregenie_posted",
                    "company_id": company_id,
                },
            }],
            namespace=_namespace(company_id),
        )
        logger.info(f"[Pinecone] JD '{jd_id}' → {_JD_INDEX_NAME}/company_{company_id}")

    except Exception as e:
        logger.error(f"[Pinecone] JD upsert failed for '{jd_id}': {e}")