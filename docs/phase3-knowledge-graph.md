# Phase 3: Marrying Structured and Unstructured Data (The Knowledge Graph)

## The Foundation's Need

A unified, queryable system that links cross-dataset information with transparent sourcing — so that when a Program Director asks about "veteran housing outcomes," the system can find relevant qualitative insights in transcripts and Notion notes, transparently trace those insights back to specific grants and organizations, and surface the financial track record alongside the field-level intelligence.

## Why Standard Approaches Fall Short

A pure SQL database cannot understand the semantic meaning of a community meeting note. A pure vector database can find semantically similar documents but cannot easily filter by specific grant IDs, dollar amounts, program areas, or the fact that two documents reference the same veteran individual served by different grantees. RLD needs both — and a **knowledge graph** is the connective tissue that links them.

## The Architectural Solution: RLD Domain Knowledge Graph

The knowledge graph creates bidirectional relationships between four classes of nodes tailored to RLD's three program pillars.

### Node Types

**Structured Nodes** — sourced from the Gold Layer (Snowflake):
- `Grant`: Grant ID, amount, program pillar, sub-strategy, award date, status
- `Organization`: Grantee name, type, location, EIN, census tract, service geographies
- `ProgramPillar`: RLD's three strategic pillars — `StrongFamilies`, `Veterans`, `Entrepreneurship`
- `SubStrategy`: Within each pillar — e.g., `Housing`, `ChildcareAccess`, `EducationToWorkforce`, `MaternalMentalHealth`, `YouthMentalHealth`, `BenefitsAccess`, `EquitableCapital`
- `Disbursement`: Individual payment transactions linked to a Grant
- `VeteranIndividual`: A probabilistically matched individual served across multiple veteran-space grantees, identified by `veteran_unified_id`
- `GoalIndicator`: A measurable indicator linked to one of RLD's strategic goals — the unit of the MLE framework
- `Neighborhood`: A Chicago community area or census tract node, enriched with social vulnerability index, ICE rates, and LISC quality-of-life indicators

**Unstructured Nodes** — sourced from the Vector Store:
- `GrantNarrativeChunk`: A semantic chunk from a grant application Q&A response
- `ReportChunk`: A semantic chunk from a progress report
- `TranscriptChunk`: A semantic chunk from a grantee structured conversation or field interview, with analyst domain tags preserved
- `NotionNoteChunk`: A semantic chunk from a Notion meeting note, prospective grantee discussion, or peer funder note
- `ResearchChunk`: A chunk from an external research PDF, whitepaper, or LISC neighborhood report

**Concept Nodes** — extracted by LLM during ingestion:
- Thematic entities identified in unstructured text during the Phase 2 pipeline
- Examples: `FamilySizedHousing`, `ChildcareOutsideStandardHours`, `EmployerWageOutcomes`, `VeteranBenefitsAccess`, `CrossProviderCoordination`, `MaternalMentalHealth`, `GeospatialVulnerability`, `DataAccelerator`

### Edge Types (Relationships)

```
Grant              --[AWARDED_TO]-->              Organization
Grant              --[FALLS_UNDER]-->             ProgramPillar
Grant              --[ADVANCES_STRATEGY]-->       SubStrategy
Grant              --[TRACKS_INDICATOR]-->        GoalIndicator
Organization       --[SERVES_NEIGHBORHOOD]-->     Neighborhood
ReportChunk        --[IS_STATUS_UPDATE_FOR]-->    Grant
TranscriptChunk    --[REFERENCES_GRANT]-->        Grant
NotionNoteChunk    --[DISCUSSES_GRANTEE]-->       Organization
NotionNoteChunk    --[TAGGED_WITH_STRATEGY]-->    SubStrategy
ReportChunk        --[DISCUSSES_CONCEPT]-->       Concept
TranscriptChunk    --[DISCUSSES_CONCEPT]-->       Concept
Grant              --[RELATED_CONCEPT]-->         Concept
Organization       --[MENTIONED_IN]-->            ResearchChunk
VeteranIndividual  --[SERVED_BY]-->              Organization
VeteranIndividual  --[ENROLLED_IN_GRANT]-->       Grant
Organization       --[COORDINATES_WITH]-->        Organization  -- shared veterans
Neighborhood       --[HAS_INDICATOR]-->           GoalIndicator
```

## The Integration Data Flow

When a document enters the Phase 2 pipeline, two additional steps fire before the chunk is written to the vector store:

1. **Entity Extraction**: An LLM agent scans the chunk text and extracts:
   - References to known Grant IDs or organization names
   - Program pillar and sub-strategy keywords
   - Veteran individual identifiers (where present and de-identified)
   - Neighborhood or community area references
   - Thematic concepts

2. **Graph Construction**: The system writes edges to the knowledge graph:
   - If a grant ID is found in the chunk, an `IS_STATUS_UPDATE_FOR` or `REFERENCES_GRANT` edge is written
   - Analyst domain tags from Phase 2 are promoted directly as `TAGGED_WITH_STRATEGY` edges — no LLM extraction needed for tagged transcripts
   - Extracted concepts are linked to both the chunk node and any related Grant/SubStrategy nodes
   - All edges are timestamped and carry a confidence score from the extraction model

## Multi-Hop Graph Traversal at Query Time

### Example 1 — Veteran Cross-Provider Analysis

When a Program Director asks: *"Across our veteran grantees, which individuals are receiving wrap-around services from multiple organizations, and where are the gaps in their service coverage?"*

The query layer executes a **multi-hop traversal**:

1. Vector search identifies `TranscriptChunk` and `NotionNoteChunk` nodes discussing veteran service coordination
2. Graph traversal follows `REFERENCES_GRANT` edges to the linked veteran-space `Grant` nodes
3. One hop further retrieves the `Organization` nodes funded under those grants
4. The `COORDINATES_WITH` and `SERVED_BY` edges identify `VeteranIndividual` nodes appearing across multiple organizations
5. The full traversal result — qualitative excerpts + cross-provider service record + financial context — is assembled as the retrieval payload for the LLM

### Example 2 — Neighborhood Mental Health Strategy

When the Data Scientist asks: *"In neighborhoods with high social vulnerability scores, how does the density of RLD's maternal and child mental health grantees compare to service need indicators?"*

1. Vector search identifies `ResearchChunk` and `ReportChunk` nodes discussing neighborhood mental health access
2. Graph traversal follows edges to linked `Organization` and `Neighborhood` nodes
3. The `HAS_INDICATOR` edges retrieve social vulnerability and LISC quality-of-life scores for those neighborhoods
4. Structured Gold layer data adds the census tract-level demographics and existing grantee service footprint

### Example 3 — Workforce Outcomes via IDES

When a Research Analyst asks: *"For workforce training grantees funded under the education-to-workforce sub-strategy, what do IDES wage records show about 12-month employment outcomes for program completers?"*

1. SQL retrieval hits the `workforce_outcomes_ides` Gold model directly, bypassing vector search for this structured question
2. Graph traversal links those outcome records back to `Grant` nodes and `Organization` nodes
3. `TranscriptChunk` and `NotionNoteChunk` nodes tagged `strong_families.education_workforce` are retrieved and surfaced alongside the structured outcomes

## Transparent Sourcing (Zero Hallucination Design)

Because the graph maps exactly which document chunk informed which structured record, every LLM response can cite:
- Specific grant IDs referenced in the retrieved context
- Document names, page/chunk numbers, and analyst domain tags for qualitative excerpts
- The traversal path that connected them
- Whether a domain tag was assigned by a Research Analyst or auto-assigned

This satisfies RLD's requirement for evidence-grounded strategy insights and eliminates the hallucination risk that plagues naive RAG implementations.

## Implementation Note

The graph is implemented using Snowflake (production) as the backing store — not a dedicated graph database. This is an intentional tradeoff: it eliminates infrastructure complexity for a small team while still supporting multi-hop traversal via recursive SQL CTEs and Snowflake's graph traversal functions. For a corpus of <10M nodes and edges (appropriate for RLD's scale), performance is more than adequate. See `src/graph/knowledge_graph.py` for the reference implementation.
