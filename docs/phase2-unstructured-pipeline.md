# Phase 2: Unstructured Data Repository and Processing Engine

## The Foundation's Need

Implement metadata tagging, embeddings, and document indexing to support semantic search across RLD's qualitative knowledge base — grant application narratives, research PDFs, Notion meeting notes, peer funder conversations, and grantee structured-conversation transcripts — so that this institutional knowledge becomes computationally queryable alongside structured grant data.

## The Challenge

RLD accumulates significant qualitative intelligence that does not live in any database: what a Program Director heard in a community meeting, why a grantee struggled with childcare access in a specific neighborhood, what a peer funder is doing differently in the veteran services space. Today, this knowledge lives in Notion pages, PDFs, email threads, and individual staff members' memories. It is inaccessible at query time. The unstructured pipeline makes it retrievable.

A critical additional challenge is **analyst-coded qualitative research**: Research Analysts at RLD will conduct structured conversations with grantees this summer and manually tag transcripts with domain codes. This tagged structure must be preserved through the pipeline so that the AI platform can filter by domain, not just by semantic similarity.

## RLD Unstructured Data Inventory

| Source | Format | Volume Estimate | Key Metadata |
|--------|--------|----------------|-------------|
| Grant application Q&A narratives | Text (from grants DB) | High | Grant ID, program area, award year |
| Research PDFs and whitepapers | PDF | Moderate | Domain, author, date |
| Notion — community meeting notes | Notion page / JSON | Ongoing | Meeting date, program pillar, participants |
| Notion — prospective grantee discussions | Notion page / JSON | Ongoing | Organization, program pillar, stage |
| Notion — peer funder notes | Notion page / JSON | Moderate | Funder name, topic, date |
| Grantee structured-conversation transcripts | Text / audio | Growing (summer 2026+) | Grantee org, program pillar, analyst domain tags |
| LISC neighborhood quality-of-life reports | PDF | Moderate | Community area, year |
| Field site visit notes | Text / PDF | Moderate | Grant ID, program director, date |

## Proposed Pipeline: Ingest → Tag → Chunk → Embed → Index

### Step 1: Document Ingestion

Documents are ingested from configured storage locations via source-specific connectors:

- **Notion API**: Pages extracted from designated databases (meeting notes, grantee discussions, funder notes) via Notion's REST API. Each page is fetched with its properties (date, tags, program area) preserved as structured metadata alongside the page body.
- **PDF pipeline**: Research reports, whitepapers, and field notes processed via `pdfplumber` for text extraction
- **Transcript pipeline**: Audio transcripts processed via `whisper` (or provided as text) with speaker diarization preserved where available
- **Grants database**: Application narratives extracted from structured grant records and treated as documents linked to a specific `grant_id`

All raw documents and their extracted text are stored in the Bronze unstructured table alongside their metadata.

### Step 2: Analyst Domain Tagging (RLD-Specific)

Before chunking, the pipeline applies a **domain tagging layer** that preserves Research Analyst coding:

**Analyst-Coded Tags** (from structured-conversation transcripts and research):
- Analysts tag each source document with one or more domain codes from RLD's taxonomy before uploading
- These tags are read as structured metadata during ingestion and stored on every chunk derived from that document
- Example domain codes: `strong_families.housing`, `strong_families.childcare`, `strong_families.education_workforce`, `strong_families.mental_health`, `veterans.housing`, `veterans.education`, `veterans.benefits_access`, `entrepreneurship`, `cross_cutting`

**LLM-Assisted Auto-Tagging** (for legacy documents without analyst codes):
- An extraction pass identifies RLD program pillar references and assigns provisional domain tags
- These are marked `tag_source: auto` (vs. `analyst`) so retrieval can filter by tag confidence

### Step 3: Semantic Chunking

Documents are split into overlapping semantic chunks — not arbitrary character splits, but splits that respect sentence and paragraph boundaries. Notion pages with structured sections (headers, bullet lists) are split at section boundaries first, then by token count within each section.

Key parameters (configurable in `config.yaml`):
- `chunk_size`: Target token count per chunk (default: 512 tokens)
- `chunk_overlap`: Overlap between adjacent chunks (default: 64 tokens) to preserve context across chunk boundaries
- `chunking_strategy`: `"sentence"` (respects sentence boundaries) or `"recursive"` (hierarchical splitting); Notion pages use `"section_then_sentence"`

Each chunk is stored with:
- `document_id`: Parent document reference
- `chunk_index`: Position within document
- `chunk_text`: The actual text
- `token_count`: For cost estimation
- `domain_tags`: Inherited from the analyst tagging layer (or auto-tagged)
- `program_pillar`: `strong_families` | `veterans` | `entrepreneurship` | `cross_cutting`
- `doc_type`: `progress_report` | `transcript` | `notion_meeting_note` | `notion_grantee_discussion` | `notion_funder_note` | `research_pdf` | `grant_narrative` | `field_notes`
- `grant_id`: Inferred from filename or metadata where linkable
- `tag_source`: `analyst` | `auto`

### Step 4: Embedding Generation

Vector embeddings are generated for each chunk using a foundation model. The architecture supports two embedding providers, configurable per environment:

**OpenAI Embeddings** (primary recommendation for RLD):
- `text-embedding-3-large` (3072 dimensions)
- High semantic quality for English philanthropic and qualitative research text
- Cost: ~$0.13 per million tokens — estimated full corpus indexing cost under $20

**Local / open-source fallback**:
- `all-MiniLM-L6-v2` via sentence-transformers for development and cost-sensitive re-indexing

Embeddings are generated in batches (configurable batch size) with retry logic and cost tracking. Incremental indexing ensures only new or modified documents trigger re-embedding.

### Step 5: Vector Store Indexing

Embeddings are stored in a vector database optimized for approximate nearest-neighbor (ANN) search.

Recommended options:

| Context | Recommendation | Rationale |
|---|---|---|
| Production (RLD) | Pinecone or Chroma Cloud | Managed, production-grade, metadata filtering support |
| Development / local | Chroma (local) | Open-source, runs locally, no external dependency |
| Long-term (if Snowflake expands) | Snowflake Cortex Search | Native Snowflake integration, no data egress |

Each vector is stored with its full metadata payload (`document_id`, `chunk_index`, `grant_id` if known, `doc_type`, `program_pillar`, `domain_tags`, `tag_source`, `date`), enabling metadata-filtered retrieval — for example:

> *"Find chunks from analyst-coded transcripts tagged `strong_families.childcare` dated after 2024 that mention barriers or gaps"*

## Generalization Note

This pipeline is document-source agnostic. Whether RLD's institutional knowledge lives in Notion, SharePoint, Google Drive, or a local file server, only the ingestion connector changes. The tagging, chunking, embedding, and indexing logic is identical. The `src/ingestion/unstructured_ingestor.py` module implements a pluggable connector interface with reference implementations for Notion, local filesystem, and Google Drive.
