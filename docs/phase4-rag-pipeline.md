# Phase 4: Retrieval-Augmented Generation (RAG) Pipeline Execution

## The Foundation's Need

Build RAG pipelines that allow foundation staff to ask complex strategy questions in natural language and receive synthesized, source-grounded answers — functioning as an AI co-worker for the Data Strategy & Insights team and Program Directors.

## The User Query Flow

```
Staff member types a question
        │
        ▼
1. Query Analysis
   - Classify intent (factual lookup vs. strategic synthesis)
   - Extract entities (program areas, orgs, date ranges)
   - Expand query with synonyms / related terms
        │
        ▼
2. Hybrid Retrieval (parallel)
   ┌──────────────────────┬──────────────────────┬──────────────────┐
   │  Vector Search       │  Graph Traversal     │  SQL Generation  │
   │  Find semantically   │  Traverse from       │  Pull structured │
   │  similar chunks from │  concept nodes to    │  metrics from    │
   │  progress reports    │  linked grants and   │  Gold layer      │
   │  and transcripts     │  organizations       │  (amounts, dates)│
   └──────────────────────┴──────────────────────┴──────────────────┘
        │
        ▼
3. Context Assembly
   - Deduplicate and rank retrieved chunks by relevance score
   - Attach structured metrics from SQL retrieval
   - Truncate to fit LLM context window
   - Preserve source citations (doc name, chunk index, grant ID)
        │
        ▼
4. LLM Synthesis
   - System prompt enforces: cite sources, flag uncertainty,
     do not assert facts not present in retrieved context
   - Response includes inline citations: [Grant RLD-2024-047]
     [Progress Report: Habitat Chicago Q3 2024, p. 3]
        │
        ▼
5. Response Delivery
   - Synthesized narrative answer
   - Source panel: linked documents and grant records
   - Confidence indicator
   - "Ask a follow-up" prompt
```

## Preventing Hallucinations

The single most important design constraint in philanthropic AI is source grounding. A hallucinated grantee outcome or fabricated program impact, if repeated in a board presentation or public data brief, would be deeply damaging. This architecture prevents hallucinations through three mechanisms:

**Retrieval grounding**: The LLM is explicitly instructed to answer only from retrieved context. If context is insufficient, it responds: *"I don't have enough information in the current documents to answer this reliably. Here is what I do know: [partial answer with citations]."*

**Citation enforcement**: The system prompt requires the LLM to cite every factual claim with a document chunk ID and/or grant ID. Citations are validated programmatically — if a cited chunk ID does not exist in the retrieval payload, the response is flagged for human review.

**Confidence scoring**: Each retrieval chunk carries a similarity score. If the highest-scoring chunk falls below a configurable threshold, the system surfaces a low-confidence warning to the user.

## Example Query and Response

**Query**: *"What strategies have been most effective in creating family-sized affordable housing in Chicago, and where do gaps remain?"*

**Retrieval payload** (assembled by hybrid retrieval):
- 4 chunks from Habitat Chicago progress reports (similarity 0.87–0.92)
- 2 chunks from a 2023 field research PDF on Chicago housing gaps (similarity 0.81–0.84)
- Structured context: Grant RLD-2024-047 ($50,000 to Habitat Chicago), Grant RLD-2023-089 ($35,000 to Mercy Housing Midwest)
- Graph traversal: both grants link to concept node `AffordableHousing` and `FamilySizedUnits`

**Synthesized response** (excerpt):
> *"Based on progress reports from Habitat Chicago [Q3 2024 Progress Report, Chunk 3] and the 2023 Chicago Housing Field Research [Field Research PDF, Chunk 11], the most effective strategies have centered on community land trust models and coordinated applications for LIHTC funding. Grant RLD-2024-047 ($50,000 to Habitat Chicago) has supported 12 family-sized units completed in 2024 through this approach. Identified gaps include the Pilsen and Little Village corridors, where the field research notes a shortage of 3+ bedroom units accessible to families earning 30–50% AMI [Field Research PDF, Chunk 22]."*

## Agentic Extension

For complex multi-part questions that require sequential retrieval steps, the RAG pipeline is extended with an **agentic loop**: the LLM can issue follow-up retrieval calls, request specific SQL queries against the Gold layer, or traverse additional graph hops before composing a final answer. This mirrors the multi-agent orchestration pattern built in NiData, adapted from data engineering requirements synthesis to philanthropic knowledge synthesis.

See `src/rag/rag_pipeline.py` for the reference implementation.
