"""
Vector memory layer backed by ChromaDB + OpenAI embeddings.

The MemoryManager stores email embeddings and retrieves semantically
similar historical emails to provide RAG context for LangGraph agents.

Embedding model: text-embedding-3-small (1536 dims, fast + cost-efficient)
Collection name: emails_<user_id>  — one collection per user for isolation
"""

from __future__ import annotations

import logging
from typing import Any

import chromadb
from chromadb import Collection
from chromadb.config import Settings as ChromaSettings
from openai import AsyncOpenAI

from backend.core.config import get_settings

logger = logging.getLogger(__name__)

_EMBEDDING_MODEL = "text-embedding-3-small"
_TOP_K_DEFAULT = 5


class MemoryManager:
    """Manages email vector embeddings in ChromaDB for RAG retrieval."""

    def __init__(self) -> None:
        app_settings = get_settings()

        self._openai = AsyncOpenAI(api_key=app_settings.openai_api_key)

        self._chroma = chromadb.PersistentClient(
            path=app_settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _collection(self, user_id: str) -> Collection:
        """Return (or create) the per-user ChromaDB collection."""
        return self._chroma.get_or_create_collection(
            name=f"emails_{user_id}",
            metadata={"hnsw:space": "cosine"},
        )

    async def _embed(self, text: str) -> list[float]:
        """Embed a single text string using OpenAI."""
        response = await self._openai.embeddings.create(
            model=_EMBEDDING_MODEL,
            input=text,
        )
        return response.data[0].embedding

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
        Embed *text* and upsert it into the user's collection.

        Parameters
        ----------
        email_id : str
            Primary key from the emails table — used as the ChromaDB document ID.
        text : str
            The content to embed (typically ``subject + "\\n\\n" + body``).
        metadata : dict
            Arbitrary key/value pairs stored alongside the vector.
            Must include ``user_id`` so that ``search_context`` can
            scope results to the right collection.
        """
        if not text.strip():
            logger.warning("upsert_email_embedding: empty text for email_id=%s", email_id)
            return

        user_id: str = metadata.get("user_id", "")
        if not user_id:
            raise ValueError("metadata must contain 'user_id'")

        embedding = await self._embed(text)
        collection = self._collection(user_id)

        collection.upsert(
            ids=[email_id],
            embeddings=[embedding],
            documents=[text],
            metadatas=[metadata],
        )
        logger.debug("Upserted embedding for email_id=%s user_id=%s", email_id, user_id)

    async def search_context(
        self,
        query: str,
        user_id: str,
        top_k: int = _TOP_K_DEFAULT,
    ) -> list[dict[str, Any]]:
        """
        Retrieve the *top_k* most semantically similar emails for a user.

        Returns a list of dicts, each containing:
            - ``id``       : email_id
            - ``document`` : original embedded text
            - ``metadata`` : stored metadata dict
            - ``distance`` : cosine distance (lower = more similar)

        Parameters
        ----------
        query : str
            Natural-language query or the text of the incoming email.
        user_id : str
            Scopes the search to this user's collection.
        top_k : int
            Number of results to return (default 5).
        """
        if not query.strip():
            return []

        query_embedding = await self._embed(query)
        collection = self._collection(user_id)

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, collection.count() or 1),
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

    async def delete_email_embedding(self, email_id: str, user_id: str) -> None:
        """Remove a single email's embedding from the collection."""
        collection = self._collection(user_id)
        collection.delete(ids=[email_id])
        logger.debug("Deleted embedding for email_id=%s user_id=%s", email_id, user_id)
