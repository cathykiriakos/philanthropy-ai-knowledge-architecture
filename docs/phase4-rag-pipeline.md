# Phase 4: Retrieval-Augmented Generation (RAG) Pipeline Execution

## The Foundation's Need

Build RAG pipelines that allow RLD's Program Directors, Research Analyst, and Data Scientist to ask complex strategy questions in natural language and receive synthesized, source-grounded answers — functioning as an AI co-worker for the Data Strategy & Insights team and the three Program Directors who have the best information to make strategic decisions.

## The User Query Flow

```
Staff member types a question
        │
        ▼
1. Query Analysis
   - Classify intent (factual lookup vs. strategic synthesis vs. geospatial)
   - Extract entities (program pillar, sub-strategy, orgs, geographies, date ranges)
   - Detect tag filters (analyst-coded domain tags from transcripts)
   - Expand query with synonyms / related terms
        │
        ▼
2. Hybrid Retrieval (parallel)
   ┌──────────────────────┬──────────────────────┬──────────────────┐
   │  Vector Search       │  Graph Traversal     │  SQL Generation  │
   │  Find semantically   │  Traverse from       │  Pull structured │
   │  similar chunks      │  concept nodes to    │  metrics from    │
   │  Filter by domain    │  linked grants,      │  Snowflake Gold  │
   │  tag + program       │  orgs, veterans,     │  layer (amounts, │
   │  pillar if specified │  neighborhoods       │  IDES outcomes)  │
   └──────────────────────┴──────────────────────┴──────────────────┘
        │
        ▼
3. Context Assembly
   - Deduplicate and rank retrieved chunks by relevance score
   - Promote analyst-tagged chunks above auto-tagged chunks at equal similarity
   - Attach structured metrics from SQL retrieval
   - Truncate to fit LLM context window
   - Preserve source citations (doc name, chunk index, grant ID, analyst tag)
        │
        ▼
4. LLM Synthesis
   - System prompt enforces: cite sources, flag uncertainty,
     do not assert facts not present in retrieved context
   - Distinguish between analyst-coded evidence and LLM-inferred evidence
   - Response includes inline citations: [Grant RLD-2024-047]
     [Transcript: Grantee Structured Conversation, Tag: veterans.housing, Chunk 4]
     [Notion Note: Veterans Working Group, 2025-11-14]
        │
        ▼
5. Response Delivery
   - Synthesized narrative answer
   - Source panel: linked documents, grant records, and analyst tags
   - Confidence indicator (higher when analyst-coded sources available)
   - "Ask a follow-up" prompt
```

## Preventing Hallucinations

The single most important design constraint in philanthropic AI is source grounding. A hallucinated grantee outcome or fabricated program impact, if repeated in a board presentation or public data brief, would be deeply damaging — and in RLD's case, could undermine a grantee relationship or misrepresent community needs.

This architecture prevents hallucinations through three mechanisms:

**Retrieval grounding**: The LLM is explicitly instructed to answer only from retrieved context. If context is insufficient, it responds: *"I don't have enough information in the current documents to answer this reliably. Here is what I do know: [partial answer with citations]."*

**Citation enforcement**: The system prompt requires the LLM to cite every factual claim with a document chunk ID and/or grant ID. Citations are validated programmatically — if a cited chunk ID does not exist in the retrieval payload, the response is flagged for human review.

**Analyst tag provenance**: The platform distinguishes between claims grounded in Research Analyst-coded transcripts (`tag_source: analyst`) vs. LLM auto-tagged documents (`tag_source: auto`). Analyst-coded evidence is surfaced with higher prominence and the distinction is visible to the user.

## RLD Example Queries and Responses

---

### Query 1 — Strong Families / Childcare

**Query**: *"Across our childcare portfolio, what are grantees identifying as the primary barriers to serving families who need care outside standard hours, and where do the transcripts agree or disagree with what the research literature says?"*

**Retrieval payload**:
- 5 chunks from analyst-coded grantee structured-conversation transcripts tagged `strong_families.childcare` (similarity 0.88–0.94, tag_source: analyst)
- 3 chunks from research PDFs on childcare access gaps in Cook County (similarity 0.79–0.85)
- 2 Notion note chunks from community meeting notes discussing after-hours care demand (similarity 0.81)
- Structured context: 4 active grants under `ChildcareAccess` sub-strategy totaling $280,000

**Synthesized response** (excerpt):
> *"Across analyst-coded transcripts from grantee conversations [Grantee Structured Conversation – 2026 Summer Series, Tag: strong_families.childcare, Chunks 2, 7, 11], the most frequently cited barriers to non-standard-hours childcare are: (1) staffing costs for evening and weekend shifts, particularly for certified early childhood educators; and (2) regulatory requirements that apply differently to center-based vs. home-based providers. The Cook County childcare access research [Cook County Childcare Gap Analysis PDF, Chunk 4] corroborates the staffing cost finding but emphasizes demand-side barriers (affordability and information access) more than the grantee transcripts do — a possible reflection of the difference between provider and family perspectives. Grant RLD-2025-031 ($75,000 to Childcare Network of Illinois) is the only current grant explicitly addressing the regulatory environment [Grant RLD-2025-031]."*

---

### Query 2 — Veterans / Cross-Provider Coordination

**Query**: *"How many of our veteran grantees are working with the same individuals, and what does that tell us about gaps in coordinated service delivery?"*

**Retrieval payload**:
- Graph traversal: 3 `VeteranIndividual` nodes appearing in `SERVED_BY` edges for 2+ organizations in the veteran grantee network
- 4 `TranscriptChunk` nodes tagged `veterans.housing` and `veterans.benefits_access` discussing service navigation barriers
- 1 Notion note from a peer funder meeting discussing veteran coordination models in other cities
- Structured Gold layer: `veteran_services_network` view showing 13 legal aid and service providers with shared client overlap

**Synthesized response** (excerpt):
> *"The unified veteran record analysis identifies at least 47 individuals who appear in the service records of two or more RLD veteran grantees [veteran_services_network Gold model, as of 2026-03]. The most common service combination is legal aid + housing stabilization, with 31 individuals appearing in both. Transcript evidence [Grantee Structured Conversation, Tag: veterans.benefits_access, Chunk 6] suggests that benefits access — particularly VA benefits navigation — is frequently identified as a need by individuals already enrolled in housing programs but not referred to the legal aid grantees. A peer funder note from the Veterans Funders Network meeting [Notion: Peer Funder Notes – Veterans Funders Network, 2025-09-22] describes a referral protocol model used in Houston that RLD may want to explore for its network."*

---

### Query 3 — Workforce Outcomes via IDES Data

**Query**: *"For our workforce training grantees, what do the IDES employment records show about actual 12-month outcomes, and how does that compare to what grantees are self-reporting?"*

**Retrieval payload**:
- SQL retrieval: `workforce_outcomes_ides` Gold model for all grants under `EducationToWorkforce` sub-strategy, cohort years 2023–2025
- 3 `ReportChunk` nodes from grantee progress reports citing 12-month survey results
- 2 `TranscriptChunk` nodes tagged `strong_families.education_workforce` discussing survey methodology limitations

**Synthesized response** (excerpt):
> *"IDES employer wage records for 2023 and 2024 cohorts show a 12-month employment rate of 62% across 4 workforce training grantees funded under the education-to-workforce sub-strategy [workforce_outcomes_ides, cohorts 2023–2024]. This compares to an average self-reported 12-month placement rate of 74% across the same grantees' progress reports [Progress Report: Chicago Workforce Center Q4 2024, Chunk 2; Progress Report: West Side Training Collaborative Q3 2024, Chunk 4]. The gap is consistent with the transcript evidence that survey response rates are low and that grantees are more likely to reach completers who obtained employment [Grantee Structured Conversation, Tag: strong_families.education_workforce, Chunk 9]. The IDES data provides a conservative but more complete population-level estimate."*

---

### Query 4 — Neighborhood Mental Health / Geospatial

**Query**: *"In neighborhoods with high social vulnerability, how does RLD's maternal and child/youth mental health grantee coverage compare to service need?"*

**Retrieval payload**:
- SQL retrieval: `neighborhood_vulnerability` Gold model — social vulnerability index + ICE rates by community area
- Graph traversal: `Organization` nodes with `SERVES_NEIGHBORHOOD` edges, filtered to `MaternalMentalHealth` and `YouthMentalHealth` sub-strategies
- 2 `ResearchChunk` nodes from mental health access research PDFs
- Structured context: 6 active mental health grants with geocoded service area centroids

**Synthesized response** (excerpt):
> *"The neighborhood vulnerability analysis reveals a coverage gap in the Pilsen, Little Village, and Englewood community areas — all of which rank in the top quartile on the Social Vulnerability Index and have ICE rates above 0.4 [neighborhood_vulnerability Gold model]. RLD currently has 2 maternal mental health grantees with primary service areas in these neighborhoods [Organization: Thresholds; Organization: Lawndale Christian Health Center], but the research literature identifies demand for 3–4x current capacity in high-vulnerability areas [Mental Health Access in Chicago – Chapin Hall Research Brief, Chunk 7]. The remaining 4 mental health grantees are concentrated in neighborhoods with moderate vulnerability scores."*

## Agentic Extension

For complex multi-part questions that require sequential retrieval steps, the RAG pipeline is extended with an **agentic loop**: the LLM can issue follow-up retrieval calls, request specific SQL queries against the Gold layer, or traverse additional graph hops before composing a final answer. This mirrors the multi-agent orchestration pattern built in NiData, adapted from data engineering requirements synthesis to philanthropic knowledge synthesis.

See `src/rag/rag_pipeline.py` for the reference implementation.
