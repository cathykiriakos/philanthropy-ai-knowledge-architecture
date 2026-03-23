"""
Vectorizer — Phase 2: Embedding Generation
==========================================
Generates vector embeddings for document chunks and writes them to the
configured vector store (Databricks Vector Search, Chroma, or Pinecone).

Supports configurable embedding providers:
  - databricks: Databricks Foundation Model endpoints (default for production)
  - openai:     OpenAI text-embedding-3-large
  - local:      sentence-transformers (for local dev without API keys)

Usage:
    python -m src.embeddings.vectorizer --batch-size 100
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import yaml

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class EmbeddedChunk:
    chunk_id: str
    doc_id: str
    chunk_text: str
    embedding: list[float]
    doc_type: str
    grant_id: str | None
    metadata: dict[str, Any]


# ---------------------------------------------------------------------------
# Embedding providers
# ---------------------------------------------------------------------------


class BaseEmbeddingProvider(ABC):
    """Abstract interface for embedding model providers."""

    @property
    @abstractmethod
    def dimensions(self) -> int:
        """Dimensionality of the embedding vectors produced."""

    @abstractmethod
    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """
        Generate embeddings for a list of texts.

        Args:
            texts: List of text strings to embed.

        Returns:
            List of embedding vectors (one per input text).
        """


class DatabricksEmbeddingProvider(BaseEmbeddingProvider):
    """
    Databricks Foundation Model endpoint embeddings.
    Keeps data within the Databricks security perimeter.

    Supported models: databricks-bge-large-en, databricks-gte-large-en
    """

    def __init__(self, config: dict[str, Any]) -> None:
        self.model = config.get("embeddings", {}).get(
            "model", "databricks-bge-large-en"
        )
        self.endpoint_url = config.get("embeddings", {}).get("endpoint_url", "")

    @property
    def dimensions(self) -> int:
        return 1024  # BGE-large-en

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        try:
            import mlflow.deployments
            client = mlflow.deployments.get_deploy_client("databricks")
            response = client.predict(
                endpoint=self.model,
                inputs={"input": texts}
            )
            return [item["embedding"] for item in response["data"]]
        except ImportError:
            logger.error("mlflow not installed. Run: pip install mlflow")
            raise


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    """
    OpenAI text-embedding-3-large embeddings.
    High semantic quality; requires data egress from Databricks.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        import os
        self.api_key = os.environ.get("OPENAI_API_KEY", "")
        self.model = config.get("embeddings", {}).get(
            "model", "text-embedding-3-large"
        )
        self._dimensions = config.get("embeddings", {}).get("dimensions", 3072)

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=self.api_key)
            response = client.embeddings.create(model=self.model, input=texts)
            return [item.embedding for item in response.data]
        except ImportError:
            logger.error("openai not installed. Run: pip install openai")
            raise


class LocalEmbeddingProvider(BaseEmbeddingProvider):
    """
    sentence-transformers embeddings for local development.
    No API key required. Lower quality than cloud providers.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        model_name = config.get("embeddings", {}).get(
            "model", "all-MiniLM-L6-v2"
        )
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(model_name)
        except ImportError:
            logger.error("sentence-transformers not installed. Run: pip install sentence-transformers")
            raise

    @property
    def dimensions(self) -> int:
        return 384  # all-MiniLM-L6-v2

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return self._model.encode(texts, show_progress_bar=False).tolist()


PROVIDER_REGISTRY: dict[str, type[BaseEmbeddingProvider]] = {
    "databricks": DatabricksEmbeddingProvider,
    "openai": OpenAIEmbeddingProvider,
    "local": LocalEmbeddingProvider,
}


# ---------------------------------------------------------------------------
# Vector store writers
# ---------------------------------------------------------------------------


class BaseVectorStore(ABC):
    """Abstract interface for vector database writers."""

    @abstractmethod
    def upsert(self, chunks: list[EmbeddedChunk]) -> int:
        """Write embedded chunks to the store. Returns count written."""

    @abstractmethod
    def similarity_search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        filter_metadata: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Return top-k most similar chunks to the query vector."""


class ChromaVectorStore(BaseVectorStore):
    """
    Chroma vector store — open-source, runs locally, no external dependency.
    Recommended for development and small-scale deployments.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        try:
            import chromadb
            persist_dir = config.get("vector_store", {}).get(
                "chroma_persist_dir", "./chroma_db"
            )
            self._client = chromadb.PersistentClient(path=persist_dir)
            self._collection = self._client.get_or_create_collection(
                name=config.get("vector_store", {}).get("collection_name", "philanthropy_docs"),
                metadata={"hnsw:space": "cosine"},
            )
        except ImportError:
            logger.error("chromadb not installed. Run: pip install chromadb")
            raise

    def upsert(self, chunks: list[EmbeddedChunk]) -> int:
        self._collection.upsert(
            ids=[c.chunk_id for c in chunks],
            embeddings=[c.embedding for c in chunks],
            documents=[c.chunk_text for c in chunks],
            metadatas=[
                {
                    "doc_id": c.doc_id,
                    "doc_type": c.doc_type,
                    "grant_id": c.grant_id or "",
                    **{k: str(v) for k, v in c.metadata.items()},
                }
                for c in chunks
            ],
        )
        return len(chunks)

    def similarity_search(
        self,
        query_vector: list[float],
        top_k: int = 5,
        filter_metadata: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        where = filter_metadata or {}
        results = self._collection.query(
            query_embeddings=[query_vector],
            n_results=top_k,
            where=where if where else None,
        )
        return [
            {
                "chunk_id": results["ids"][0][i],
                "chunk_text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            }
            for i in range(len(results["ids"][0]))
        ]


VECTOR_STORE_REGISTRY: dict[str, type[BaseVectorStore]] = {
    "chroma": ChromaVectorStore,
    # "pinecone": PineconeVectorStore,       # Add as needed
    # "databricks": DatabricksVectorStore,   # Add as needed
}


# ---------------------------------------------------------------------------
# Vectorizer orchestrator
# ---------------------------------------------------------------------------


class Vectorizer:
    """
    Reads unembedded chunks from the Bronze unstructured table, generates
    embeddings using the configured provider, and writes to the vector store.
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        with open(config_path) as f:
            self.config = yaml.safe_load(f)

        provider_name = self.config.get("embeddings", {}).get("provider", "local")
        store_name = self.config.get("vector_store", {}).get("type", "chroma")

        if provider_name not in PROVIDER_REGISTRY:
            raise ValueError(f"Unknown embedding provider: {provider_name}")
        if store_name not in VECTOR_STORE_REGISTRY:
            raise ValueError(f"Unknown vector store: {store_name}")

        self.provider = PROVIDER_REGISTRY[provider_name](self.config)
        self.store = VECTOR_STORE_REGISTRY[store_name](self.config)

        self.batch_size = self.config.get("embeddings", {}).get("batch_size", 100)
        self.retry_attempts = self.config.get("embeddings", {}).get("retry_attempts", 3)

    def _fetch_unembedded_chunks(self) -> list[dict[str, Any]]:
        """
        Retrieve chunks that have not yet been embedded.
        In production: query the Bronze unstructured table for records
        where embedding_id IS NULL.
        """
        logger.warning("_fetch_unembedded_chunks: stub — implement DB read")
        return []

    def _embed_with_retry(self, texts: list[str]) -> list[list[float]]:
        """Embed with exponential backoff on rate limit errors."""
        for attempt in range(self.retry_attempts):
            try:
                return self.provider.embed_batch(texts)
            except Exception as exc:
                if attempt == self.retry_attempts - 1:
                    raise
                wait = 2 ** attempt
                logger.warning("Embedding attempt %d failed: %s. Retrying in %ds.", attempt + 1, exc, wait)
                time.sleep(wait)
        return []  # unreachable

    def run(self) -> dict[str, int]:
        """Generate embeddings for all un-embedded chunks and write to vector store."""
        chunks = self._fetch_unembedded_chunks()
        stats = {"chunks_embedded": 0, "errors": 0}

        for i in range(0, len(chunks), self.batch_size):
            batch = chunks[i: i + self.batch_size]
            texts = [c["chunk_text"] for c in batch]

            try:
                vectors = self._embed_with_retry(texts)
                embedded = [
                    EmbeddedChunk(
                        chunk_id=c["chunk_id"],
                        doc_id=c["doc_id"],
                        chunk_text=c["chunk_text"],
                        embedding=v,
                        doc_type=c.get("doc_type", "unknown"),
                        grant_id=c.get("grant_id"),
                        metadata=c.get("metadata", {}),
                    )
                    for c, v in zip(batch, vectors)
                ]
                written = self.store.upsert(embedded)
                stats["chunks_embedded"] += written
                logger.info("Embedded batch %d–%d (%d chunks)", i, i + len(batch), written)
            except Exception as exc:
                logger.exception("Failed to embed batch starting at %d: %s", i, exc)
                stats["errors"] += len(batch)

        return stats
