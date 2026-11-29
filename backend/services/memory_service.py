"""
Vector memory layer backed by ChromaDB with built-in local embeddings.

Uses ChromaDB's DefaultEmbeddingFunction (local ONNX-based embeddings)
so no external API key is required for embeddings.

The MemoryManager stores email embeddings and retrieves semantically
similar historical emails to provide RAG context for LangGraph agents.

Collection name: emails_<user_id>  — one collection per user for isolation
"""

from __future__ import annotations

import logging
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

from backend.core.config import get_settings

logger = logging.getLogger(__name__)

_TOP_K_DEFAULT = 5


class MemoryManager:
    """Manages email vector embeddings in ChromaDB for RAG retrieval."""

    def __init__(self) -> None:
        app_settings = get_settings()
        self._chroma = chromadb.PersistentClient(
            path=app_settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._ef = DefaultEmbeddingFunction()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _collection(self, user_id: str):
        """Return (or create) the per-user ChromaDB collection."""
        return self._chroma.get_or_create_collection(
            name=f"emails_{user_id}",
            embedding_function=self._ef,
            metadata={"hnsw:space": "cosine"},
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def upsert_email_embedding(
        self,
        email_id: str,
        text: str,
        metadata: dict[str, Any],
    ) -> None:
        """
        Embed *text* locally and upsert it into the user's collection.

        Parameters
        ----------
        email_id : str
            Primary key from the emails table — used as the ChromaDB document ID.
        text : str
            Content to embed (typically ``subject + "\\n\\n" + body``).
        metadata : dict
            Must include ``user_id``.
        """
        if not text.strip():
            logger.warning("upsert_email_embedding: empty text for email_id=%s", email_id)
            return

        user_id: str = metadata.get("user_id", "")
        if not user_id:
            raise ValueError("metadata must contain 'user_id'")

        try:
            collection = self._collection(user_id)
            collection.upsert(
                ids=[email_id],
                documents=[text],
                metadatas=[metadata],
            )
            logger.debug(
                "Upserted embedding for email_id=%s user_id=%s", email_id, user_id
            )
        except Exception:
            logger.warning(
                "ChromaDB upsert failed for email_id=%s", email_id, exc_info=True
            )

    async def search_context(
        self,
        query: str,
        user_id: str,
        top_k: int = _TOP_K_DEFAULT,
    ) -> list[dict[str, Any]]:
        """
        Retrieve the *top_k* most semantically similar emails for a user.

        Returns a list of dicts with keys:
            id, document, metadata, distance
        """
        if not query.strip():
            return []

        try:
            collection = self._collection(user_id)
            count = collection.count()
            if count == 0:
                return []

            results = collection.query(
                query_texts=[query],
                n_results=min(top_k, count),
                include=["documents", "metadatas", "distances"],
            )

            output: list[dict[str, Any]] = []
            ids = results.get("ids", [[]])[0]
            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            distances = results.get("distances", [[]])[0]

            for email_id, doc, meta, dist in zip(ids, docs, metas, distances):
                output.append(
                    {
                        "id": email_id,
                        "document": doc,
                        "metadata": meta,
                        "distance": dist,
                    }
                )
            return output
        except Exception:
            logger.warning(
                "ChromaDB search failed for user_id=%s", user_id, exc_info=True
            )
            return []

    async def delete_email_embedding(self, email_id: str, user_id: str) -> None:
        """Remove a single email's embedding from the collection."""
        try:
            collection = self._collection(user_id)
            collection.delete(ids=[email_id])
            logger.debug(
                "Deleted embedding for email_id=%s user_id=%s", email_id, user_id
            )
        except Exception:
            logger.warning(
                "ChromaDB delete failed for email_id=%s", email_id, exc_info=True
            )
