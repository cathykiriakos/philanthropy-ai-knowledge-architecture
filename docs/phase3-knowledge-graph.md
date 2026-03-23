# Phase 3: Marrying Structured and Unstructured Data (The Knowledge Graph)

## The Foundation's Need

A unified, queryable system that links cross-dataset information with transparent sourcing — so that when a staff member asks about "affordable housing grants," the system can find relevant qualitative insights in reports and transparently trace those insights back to specific grants, organizations, and financial records.

## Why Standard Approaches Fall Short

A pure SQL database cannot understand the semantic meaning of a progress report. A pure vector database can find semantically similar documents but cannot easily filter by specific grant IDs, dollar amounts, or program areas. The foundation needs both — and a **knowledge graph** is the connective tissue that links them.

## The Architectural Solution: Business-Domain Knowledge Graph

The knowledge graph creates bidirectional relationships between three classes of nodes:

### Node Types

**Structured Nodes** — sourced from the Gold Layer:
- `Grant`: Grant ID, amount, program area, award date, status
- `Organization`: Grantee name, type, location, EIN
- `ProgramArea`: Foundation's focus area taxonomy (Housing, Veterans, Entrepreneurs)
- `Disbursement`: Individual payment transactions linked to a Grant

**Unstructured Nodes** — sourced from the Vector Store:
- `ReportChunk`: A semantic chunk from a progress report, with its embedding ID
- `TranscriptChunk`: A semantic chunk from a meeting or site visit transcript
- `ResearchChunk`: A chunk from external research or field notes

**Concept Nodes** — extracted by LLM during ingestion:
- Thematic entities identified in unstructured text (e.g., `AffordableHousing`, `WorkforceTraining`, `VeteranSupport`)
- Extracted using a named entity recognition pass over each chunk during the Phase 2 pipeline

### Edge Types (Relationships)

```
Grant           --[AWARDED_TO]-->           Organization
Grant           --[FALLS_UNDER]-->          ProgramArea
ReportChunk     --[IS_STATUS_UPDATE_FOR]--> Grant
TranscriptChunk --[REFERENCES_GRANT]-->     Grant
ReportChunk     --[DISCUSSES_CONCEPT]-->    Concept
Grant           --[RELATED_CONCEPT]-->      Concept
Organization    --[MENTIONED_IN]-->         ResearchChunk
```

## The Integration Data Flow

When a document enters the Phase 2 pipeline, two additional steps fire before the chunk is written to the vector store:

1. **Entity Extraction**: An LLM agent scans the chunk text and extracts any references to known Grant IDs, organization names, or program area keywords. It also extracts thematic concepts.

2. **Graph Construction**: The system writes edges to the knowledge graph:
   - If a grant ID is found in the chunk, a `IS_STATUS_UPDATE_FOR` or `REFERENCES_GRANT` edge is written between the chunk node and the Grant node
   - Extracted concepts are linked to both the chunk node and any related Grant nodes
   - All edges are timestamped and carry a confidence score from the extraction model

## Multi-Hop Graph Traversal at Query Time

When a user asks: *"What strategies have been most effective in creating family-sized affordable housing in Chicago?"*

The query layer executes a **multi-hop traversal** (up to 5 hops):

1. Semantic vector search identifies the top-K chunks most similar to the query — these are `ReportChunk` and `ResearchChunk` nodes
2. The graph traversal follows `IS_STATUS_UPDATE_FOR` and `REFERENCES_GRANT` edges from those chunks to linked `Grant` nodes
3. One hop further retrieves the `Organization` nodes and `Disbursement` nodes linked to those grants
4. The full traversal result — qualitative excerpts + structured financial context — is assembled as the retrieval payload for the LLM

This is precisely the `graph_query_layer.py` multi-hop traversal pattern built in NiData, adapted from data lineage tracking to philanthropic knowledge linking.

## Transparent Sourcing (Zero Hallucination Design)

Because the graph maps exactly which document chunk informed which structured record, every LLM response can cite:
- Specific grant IDs referenced in the retrieved context
- Document names and page/chunk numbers for qualitative excerpts
- The traversal path that connected them

This satisfies the foundation's explicit requirement for "transparent sourcing" and eliminates the hallucination risk that plagues naive RAG implementations.

## Implementation Note

The graph is implemented using PostgreSQL (Docker deployment) or Databricks Delta tables (cloud deployment) as the backing store — not a dedicated graph database. This is an intentional tradeoff: it eliminates infrastructure complexity for a small team while still supporting multi-hop traversal via recursive SQL CTEs. For a corpus of <10M nodes and edges (appropriate for any single foundation), performance is more than adequate. See `src/graph/knowledge_graph.py` for the reference implementation.
