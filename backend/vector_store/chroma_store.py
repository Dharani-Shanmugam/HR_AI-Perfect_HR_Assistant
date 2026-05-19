from __future__ import annotations

import hashlib
from typing import Optional

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from backend.config import settings

_embeddings: Optional[HuggingFaceEmbeddings] = None
_vectorstore: Optional[Chroma] = None


def get_embeddings() -> HuggingFaceEmbeddings:
    global _embeddings
    if _embeddings is None:
        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings


def get_vectorstore() -> Chroma:
    global _vectorstore
    if _vectorstore is None:
        _vectorstore = Chroma(
            collection_name=settings.collection_name,
            embedding_function=get_embeddings(),
            persist_directory=settings.chroma_persist_dir,
        )
    return _vectorstore


def add_documents(texts: list[str], metadatas: list[dict], ids: Optional[list[str]] = None):
    store = get_vectorstore()
    if ids is None:
        ids = [hashlib.md5((t + str(m)).encode()).hexdigest() for t, m in zip(texts, metadatas)]
    store.add_texts(texts=texts, metadatas=metadatas, ids=ids)


def similarity_search(query: str, k: int = 10, filter_dict: Optional[dict] = None) -> list[dict]:
    store = get_vectorstore()
    kwargs = {"k": k}
    if filter_dict:
        if len(filter_dict) > 1:
            kwargs["filter"] = {"$and": [{key: {"$eq": val}} for key, val in filter_dict.items()]}
        else:
            key, val = next(iter(filter_dict.items()))
            kwargs["filter"] = {key: {"$eq": val}}
    # Use similarity_search (no scores) — ChromaDB returns negative relevance scores
    # with sentence-transformers which breaks score-based filtering.
    # Ranking is handled by the LLM reranker.
    docs = store.similarity_search(query, **kwargs)
    return [
        {
            "content": doc.page_content,
            "metadata": doc.metadata,
            "score": 1.0,
        }
        for doc in docs
    ]


def delete_by_metadata(filter_dict: dict):
    store = get_vectorstore()
    # ChromaDB requires explicit $eq operator for equality in .get() where clauses
    eq_filter = {k: {"$eq": v} for k, v in filter_dict.items()}
    if len(eq_filter) > 1:
        where_filter = {"$and": [{k: v} for k, v in eq_filter.items()]}
    else:
        where_filter = eq_filter
    results = store.get(where=where_filter)
    if results and results["ids"]:
        store.delete(ids=results["ids"])


def purge_orphaned_chunks(valid_document_ids: list[int]):
    """Delete all ChromaDB chunks whose document_id is not in valid_document_ids."""
    store = get_vectorstore()
    all_results = store.get()
    if not all_results or not all_results.get("ids"):
        return 0
    ids_to_delete = []
    for doc_id, metadata in zip(all_results["ids"], all_results["metadatas"]):
        doc_id_in_meta = metadata.get("document_id")
        if doc_id_in_meta not in valid_document_ids:
            ids_to_delete.append(doc_id)
    if ids_to_delete:
        store.delete(ids=ids_to_delete)
    return len(ids_to_delete)


def get_document_chunks(document_id: int) -> list[dict]:
    store = get_vectorstore()
    results = store.get(where={"document_id": {"$eq": document_id}})
    return [
        {"content": doc, "metadata": meta}
        for doc, meta in zip(results.get("documents", []), results.get("metadatas", []))
    ]
