import re
import os
from typing import List

from langchain_community.document_loaders import PyPDFLoader, DirectoryLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain.schema import Document

EMBEDDING_MODEL_NAME = "BAAI/bge-large-en-v1.5"
EMBEDDING_DIMENSIONS = 1024

_embeddings = None


def download_embeddings() -> HuggingFaceEmbeddings:
    """
    Return a shared LangChain-compatible HuggingFaceEmbeddings instance.
    Used by memory.py → PineconeVectorStore retriever.

    Replaces OpenAI text-embedding-3-small:
      - bge-large-en-v1.5 scores higher on MTEB English retrieval (63.6 vs 62.3)
      - Completely free — no API calls, runs locally
      - normalize_embeddings=True is required for correct cosine similarity
    """
    global _embeddings
    if _embeddings is None:
        _embeddings = HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL_NAME,
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings



def load_pdf_file(data):
    loader = DirectoryLoader(data, glob="*.pdf", loader_cls=PyPDFLoader)
    return loader.load()



def clean_text(text: str) -> str:
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\n+', ' ', text)
    text = text.replace("", "").strip()
    return text


def classify_chunk(text: str) -> str:
    if re.search(r"\b(Professor|Lecturer|Faculty|Email|Phone|Department)\b", text, re.I):
        return "faculty"
    if len(text.split()) < 12:
        return "short_note"
    return "general_paragraph"


def filter_to_minimal_docs(docs: List[Document]) -> List[Document]:
    output_docs = []
    for doc in docs:
        cleaned = clean_text(doc.page_content)
        output_docs.append(
            Document(
                page_content=cleaned,
                metadata={
                    "source": doc.metadata.get("source"),
                    "page":   doc.metadata.get("page"),
                    "type":   classify_chunk(cleaned),
                    "text":   cleaned,   # stored explicitly so migration can re-embed
                }
            )
        )
    return output_docs


def text_split(docs: List[Document]) -> List[Document]:
    splitter_general = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=300)
    splitter_faculty = RecursiveCharacterTextSplitter(chunk_size=600,  chunk_overlap=100)

    final_chunks = []
    for d in docs:
        splitter = splitter_faculty if d.metadata.get("type") == "faculty" else splitter_general
        final_chunks.extend(splitter.split_documents([d]))

    return final_chunks