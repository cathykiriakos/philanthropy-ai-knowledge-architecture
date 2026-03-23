"""
Unstructured Data Ingestor — Phase 2: Document Pipeline
========================================================
Ingests PDFs, Word documents, and text transcripts, extracts clean text,
splits into semantic chunks, and prepares them for embedding generation.

Supports pluggable document source connectors (local filesystem, Google Drive,
SharePoint) and pluggable chunking strategies.

Usage:
    python -m src.ingestion.unstructured_ingestor \
        --source local --path ./documents --doc-type progress_report
"""

from __future__ import annotations

import hashlib
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class RawDocument:
    """A document as extracted from a source — text only, no chunking yet."""

    doc_id: str
    title: str
    text: str
    doc_type: str             # "progress_report" | "transcript" | "research" | "field_notes"
    source_system: str
    source_path: str          # URI or file path
    grant_id: str | None      # If determinable from filename or metadata
    author: str | None
    created_date: datetime | None
    ingested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    content_hash: str = ""

    def __post_init__(self) -> None:
        if not self.content_hash:
            self.content_hash = hashlib.sha256(self.text.encode()).hexdigest()


@dataclass
class DocumentChunk:
    """A semantic chunk ready for embedding."""

    chunk_id: str
    doc_id: str
    chunk_index: int
    chunk_text: str
    token_count: int
    doc_type: str
    grant_id: str | None
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Document source connectors
# ---------------------------------------------------------------------------


class BaseDocumentSource(ABC):
    """Abstract interface for document source connectors."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    @abstractmethod
    def list_documents(self) -> Iterator[dict[str, Any]]:
        """Yield document descriptors (path, metadata) from the source."""

    @abstractmethod
    def fetch_document(self, descriptor: dict[str, Any]) -> bytes:
        """Return raw bytes of a document given its descriptor."""


class LocalFileSystemSource(BaseDocumentSource):
    """Reads documents from a local directory or mounted volume."""

    def list_documents(self) -> Iterator[dict[str, Any]]:
        root = Path(self.config["sources"]["local"]["path"])
        supported = {".pdf", ".docx", ".txt", ".md"}
        for path in root.rglob("*"):
            if path.suffix.lower() in supported:
                yield {"path": str(path), "name": path.name}

    def fetch_document(self, descriptor: dict[str, Any]) -> bytes:
        return Path(descriptor["path"]).read_bytes()


class GoogleDriveSource(BaseDocumentSource):
    """
    Reads documents from a Google Drive folder via the Drive API.

    Config keys:
        sources.google_drive.folder_id
        sources.google_drive.credentials_path
    """

    def list_documents(self) -> Iterator[dict[str, Any]]:
        # from googleapiclient.discovery import build
        # from google.oauth2.service_account import Credentials
        # creds = Credentials.from_service_account_file(credentials_path, scopes=[...])
        # service = build("drive", "v3", credentials=creds)
        # results = service.files().list(
        #     q=f"'{folder_id}' in parents and trashed=false",
        #     fields="files(id, name, mimeType, createdTime)"
        # ).execute()
        # yield from results.get("files", [])
        logger.warning("GoogleDriveSource: stub — configure credentials to enable")
        yield from []

    def fetch_document(self, descriptor: dict[str, Any]) -> bytes:
        raise NotImplementedError("GoogleDriveSource.fetch_document: implement with Drive API")


SOURCE_REGISTRY: dict[str, type[BaseDocumentSource]] = {
    "local": LocalFileSystemSource,
    "google_drive": GoogleDriveSource,
}


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------


class TextExtractor:
    """Extracts plain text from supported file formats."""

    def extract(self, content: bytes, filename: str) -> str:
        suffix = Path(filename).suffix.lower()
        if suffix == ".pdf":
            return self._extract_pdf(content)
        elif suffix == ".docx":
            return self._extract_docx(content)
        elif suffix in {".txt", ".md"}:
            return content.decode("utf-8", errors="replace")
        else:
            logger.warning("Unsupported file type: %s — returning empty string", suffix)
            return ""

    def _extract_pdf(self, content: bytes) -> str:
        try:
            import io
            import pdfplumber
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                pages = [page.extract_text() or "" for page in pdf.pages]
            return "\n\n".join(pages)
        except ImportError:
            logger.error("pdfplumber not installed. Run: pip install pdfplumber")
            return ""

    def _extract_docx(self, content: bytes) -> str:
        try:
            import io
            from docx import Document
            doc = Document(io.BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs)
        except ImportError:
            logger.error("python-docx not installed. Run: pip install python-docx")
            return ""


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------


class SemanticChunker:
    """
    Splits document text into overlapping semantic chunks.

    Strategy "sentence": splits on sentence boundaries using nltk, then
    aggregates sentences into chunks that fit within `chunk_size` tokens.

    Strategy "recursive": hierarchically splits on paragraphs → sentences →
    words until chunks fit within `chunk_size`.
    """

    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
        strategy: str = "sentence",
    ) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.strategy = strategy

    def _count_tokens(self, text: str) -> int:
        """Approximate token count (4 chars per token heuristic)."""
        return len(text) // 4

    def chunk(self, doc_id: str, text: str, metadata: dict[str, Any]) -> list[DocumentChunk]:
        """Split text into chunks and return DocumentChunk objects."""
        if self.strategy == "sentence":
            raw_chunks = self._sentence_chunk(text)
        else:
            raw_chunks = self._recursive_chunk(text)

        chunks = []
        for i, chunk_text in enumerate(raw_chunks):
            chunk_id = hashlib.sha256(f"{doc_id}_{i}_{chunk_text[:50]}".encode()).hexdigest()[:16]
            chunks.append(DocumentChunk(
                chunk_id=chunk_id,
                doc_id=doc_id,
                chunk_index=i,
                chunk_text=chunk_text,
                token_count=self._count_tokens(chunk_text),
                doc_type=metadata.get("doc_type", "unknown"),
                grant_id=metadata.get("grant_id"),
                metadata=metadata,
            ))
        return chunks

    def _sentence_chunk(self, text: str) -> list[str]:
        """Split on sentence boundaries and aggregate into target-size chunks."""
        try:
            import nltk
            try:
                sentences = nltk.sent_tokenize(text)
            except LookupError:
                nltk.download("punkt_tab", quiet=True)
                sentences = nltk.sent_tokenize(text)
        except ImportError:
            # Fallback: split on double newlines
            sentences = [s.strip() for s in text.split("\n\n") if s.strip()]

        chunks: list[str] = []
        current = ""
        overlap_buffer: list[str] = []

        for sentence in sentences:
            candidate = current + " " + sentence if current else sentence
            if self._count_tokens(candidate) <= self.chunk_size:
                current = candidate
            else:
                if current:
                    chunks.append(current.strip())
                    # Build overlap: take last N tokens worth of sentences
                    overlap_buffer = self._get_overlap_sentences(current)
                current = " ".join(overlap_buffer + [sentence])

        if current:
            chunks.append(current.strip())

        return chunks

    def _get_overlap_sentences(self, text: str) -> list[str]:
        """Return sentences from the end of text totalling ~chunk_overlap tokens."""
        try:
            import nltk
            sentences = nltk.sent_tokenize(text)
        except Exception:
            sentences = text.split(". ")

        overlap: list[str] = []
        token_count = 0
        for sentence in reversed(sentences):
            token_count += self._count_tokens(sentence)
            overlap.insert(0, sentence)
            if token_count >= self.chunk_overlap:
                break
        return overlap

    def _recursive_chunk(self, text: str) -> list[str]:
        """Hierarchical split: paragraphs → sentences → words."""
        if self._count_tokens(text) <= self.chunk_size:
            return [text]

        separators = ["\n\n", "\n", ". ", " "]
        for sep in separators:
            parts = text.split(sep)
            if len(parts) > 1:
                chunks: list[str] = []
                current = ""
                for part in parts:
                    candidate = current + sep + part if current else part
                    if self._count_tokens(candidate) <= self.chunk_size:
                        current = candidate
                    else:
                        if current:
                            chunks.append(current.strip())
                        current = part
                if current:
                    chunks.append(current.strip())
                return chunks

        # Last resort: hard character split
        size_chars = self.chunk_size * 4
        return [text[i:i + size_chars] for i in range(0, len(text), size_chars)]


# ---------------------------------------------------------------------------
# Unstructured ingestor orchestrator
# ---------------------------------------------------------------------------


class UnstructuredIngestor:
    """
    Orchestrates document ingestion: source → extract → chunk → store.
    """

    def __init__(self, config_path: str = "config/config.yaml") -> None:
        import yaml
        with open(config_path) as f:
            self.config = yaml.safe_load(f)

        chunk_cfg = self.config.get("unstructured", {}).get("chunking", {})
        self.chunker = SemanticChunker(
            chunk_size=chunk_cfg.get("chunk_size", 512),
            chunk_overlap=chunk_cfg.get("chunk_overlap", 64),
            strategy=chunk_cfg.get("strategy", "sentence"),
        )
        self.extractor = TextExtractor()

    def _infer_grant_id(self, filename: str) -> str | None:
        """
        Attempt to extract a grant ID from a filename convention.
        E.g. "RLD-2024-047_Q3_Progress_Report.pdf" -> "RLD-2024-047"
        Adapt the pattern to match the foundation's naming conventions.
        """
        import re
        match = re.search(r"(RLD-\d{4}-\d{3,})", filename, re.IGNORECASE)
        return match.group(1) if match else None

    def _store_chunks(self, chunks: list[DocumentChunk]) -> None:
        """
        Write chunks to the unstructured Bronze table.
        In production: write to Delta table or PostgreSQL.
        The embedding step (Phase 2b) reads from this table.
        """
        logger.info("Storing %d chunks (stub — implement Delta/PG write)", len(chunks))

    def run(
        self,
        source: str,
        doc_type: str,
        max_docs: int | None = None,
    ) -> dict[str, int]:
        """
        Run the full ingest → extract → chunk pipeline.

        Args:
            source:   Key from SOURCE_REGISTRY
            doc_type: Semantic label for these documents
            max_docs: Optional limit for testing runs

        Returns:
            Summary dict with counts.
        """
        if source not in SOURCE_REGISTRY:
            raise ValueError(f"Unknown source '{source}'. Available: {list(SOURCE_REGISTRY.keys())}")

        doc_source = SOURCE_REGISTRY[source](self.config)
        stats = {"documents_processed": 0, "chunks_produced": 0, "errors": 0}

        for i, descriptor in enumerate(doc_source.list_documents()):
            if max_docs and i >= max_docs:
                break
            try:
                content = doc_source.fetch_document(descriptor)
                filename = descriptor.get("name", descriptor.get("path", "unknown"))
                text = self.extractor.extract(content, filename)

                if not text.strip():
                    logger.warning("Empty text extracted from %s — skipping", filename)
                    continue

                doc_id = hashlib.sha256(filename.encode()).hexdigest()[:16]
                metadata = {
                    "doc_type": doc_type,
                    "source_path": descriptor.get("path", ""),
                    "grant_id": self._infer_grant_id(filename),
                    "title": filename,
                }

                chunks = self.chunker.chunk(doc_id=doc_id, text=text, metadata=metadata)
                self._store_chunks(chunks)

                stats["documents_processed"] += 1
                stats["chunks_produced"] += len(chunks)
                logger.info("Processed %s → %d chunks", filename, len(chunks))

            except Exception as exc:
                logger.exception("Error processing document %s: %s", descriptor, exc)
                stats["errors"] += 1

        logger.info("Ingestion complete: %s", stats)
        return stats


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run unstructured document ingestion pipeline")
    parser.add_argument("--source", required=True, choices=list(SOURCE_REGISTRY.keys()))
    parser.add_argument("--doc-type", default="progress_report",
                        choices=["progress_report", "transcript", "research", "field_notes"])
    parser.add_argument("--max-docs", type=int, help="Limit number of documents (for testing)")
    parser.add_argument("--config", default="config/config.yaml")
    args = parser.parse_args()

    ingestor = UnstructuredIngestor(config_path=args.config)
    result = ingestor.run(source=args.source, doc_type=args.doc_type, max_docs=args.max_docs)
    print(f"Result: {result}")
