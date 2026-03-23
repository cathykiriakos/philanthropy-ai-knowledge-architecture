# Phase 2: Unstructured Data Repository and Processing Engine

## The Foundation's Need

Implement metadata tagging, embeddings, and document indexing to support semantic search across the foundation's qualitative knowledge base — progress reports, field research PDFs, meeting transcripts, and grantee correspondence — so that this institutional knowledge becomes computationally queryable alongside structured grant data.

## The Challenge

A foundation accumulates enormous qualitative intelligence over time: what worked in a neighborhood revitalization effort, why a grantee struggled with capacity, what a program director heard in a site visit. Today, this knowledge lives in email attachments, SharePoint folders, and individual staff members' memories. It is inaccessible at query time. The unstructured pipeline makes it retrievable.

## Proposed Pipeline: Ingest → Chunk → Embed → Index

### Step 1: Document Ingestion

Documents are ingested from configured storage locations (Databricks Volumes, S3, SharePoint, Google Drive). The ingestion module extracts:
- Raw text via `pdfplumber` (PDFs) or `python-docx` (Word documents) or `whisper` (audio transcripts)
- Document-level metadata: title, author, creation date, source system, associated grant ID (if determinable from filename or header), document type (progress report, field notes, meeting transcript, research)
- A content hash for deduplication

All raw documents and their extracted text are stored in the Bronze unstructured table alongside their metadata.

### Step 2: Semantic Chunking

Documents are split into overlapping semantic chunks — not arbitrary character splits, but splits that respect sentence and paragraph boundaries.

Key parameters (configurable in `config.yaml`):
- `chunk_size`: Target token count per chunk (default: 512 tokens)
- `chunk_overlap`: Overlap between adjacent chunks (default: 64 tokens) to preserve context across chunk boundaries
- `chunking_strategy`: `"sentence"` (respects sentence boundaries) or `"recursive"` (hierarchical splitting)

Each chunk is stored with:
- `document_id`: Parent document reference
- `chunk_index`: Position within document
- `chunk_text`: The actual text
- `token_count`: For cost estimation
- `metadata`: Inherited from parent document, plus any section headers extracted

### Step 3: Embedding Generation

Vector embeddings are generated for each chunk using a foundation model. The architecture supports two embedding providers, configurable per environment:

**Databricks Foundation Model Endpoints** (recommended for production):
- Uses `databricks-bge-large-en` or `databricks-gte-large-en`
- Keeps data within the Databricks security perimeter
- Cost-effective at scale via serverless inference

**OpenAI Embeddings** (alternative):
- `text-embedding-3-large` (3072 dimensions)
- Higher semantic quality for English philanthropic text
- Requires data egress consideration for sensitive grantee data

Embeddings are generated in batches (configurable batch size) with retry logic and cost tracking. Total embedding cost for a foundation's document corpus is estimated at $5–$50 for initial indexing (depending on corpus size), with incremental costs near-zero for new documents.

### Step 4: Vector Store Indexing

Embeddings are stored in a vector database optimized for approximate nearest-neighbor (ANN) search.

Recommended options by deployment context:

| Context | Recommendation | Rationale |
|---|---|---|
| Databricks (production) | Databricks Vector Search | Native integration, no data egress, managed indexing |
| Self-hosted / hybrid | Chroma | Open-source, runs locally, no external dependency |
| High scale | Pinecone | Managed, production-grade ANN performance |

Each vector is stored with its full metadata payload (document_id, chunk_index, grant_id if known, document_type, date), enabling metadata-filtered retrieval — for example, "find chunks from progress reports dated after 2023 that are associated with housing grants."

## Generalization Note

This pipeline is document-source agnostic. Whether the foundation's institutional knowledge lives in SharePoint, Google Drive, Dropbox, or a local file server, only the ingestion connector changes. The chunking, embedding, and indexing logic is identical. The `src/ingestion/unstructured_ingestor.py` module implements a pluggable connector interface with reference implementations for local filesystem and Google Drive.
