# Phase 1: Foundational Cloud Data Infrastructure (The Lakehouse)

## The Foundation's Need

A modern, scalable, and secure cloud-based data infrastructure with automated ingestion pipelines that can consolidate structured data from RLD's grants management system, Notion workspaces, and external public datasets into a single, governed repository — ready for both analyst SQL queries and the AI knowledge platform built in later phases.

## Proposed Strategy: Snowflake + Fivetran + dbt

The architecture proposes **Snowflake** as the cloud data warehouse, **Fivetran** as the ELT ingestion layer, and **dbt** (data build tool) as the transformation framework. This stack was chosen to align with RLD's existing direction and represents the modern standard for philanthropic and nonprofit data teams:

- **Snowflake**: Fully managed, zero-ops cloud warehouse with native support for semi-structured data (VARIANT), fine-grained RBAC, and a separation of storage and compute that keeps costs proportional to actual usage
- **Fivetran**: Managed connectors for 300+ SaaS sources; handles schema drift, incremental syncs, and credential rotation without engineering overhead — critical for a small data team
- **dbt**: SQL-first transformation framework with built-in testing, documentation, lineage tracking, and CI/CD integration; enables the Data Scientist and Research Analyst to contribute models without deep engineering knowledge

For a foundation entering an early-stage data environment with significant autonomy to shape its systems, this stack scales from a single analyst querying grant summaries today to a team running predictive grantmaking models tomorrow — without re-platforming.

## Medallion Architecture (Bronze → Silver → Gold)

Data is organized into three layers, each representing an increasing degree of quality and fitness-for-purpose. In dbt terms, these correspond to **sources** (Bronze), **staging/intermediate models** (Silver), and **mart models** (Gold).

### Bronze Layer — Raw Ingestion (Append-Only)

The Bronze layer is the system of record for raw data exactly as received from source systems. Fivetran writes raw tables here via scheduled or event-triggered syncs. Nothing is deleted or modified. Every record carries ingestion metadata (`_fivetran_synced`, `_source_system`, `_batch_id`).

Source systems in scope:

| Source | Connector Type | Data |
|--------|---------------|------|
| Grants management database | Fivetran managed connector | Grant applications, award decisions, milestone schedules, grant Q&A narratives |
| CRM | Fivetran managed connector | Grantee contacts, communication history |
| Financial system | Fivetran managed connector | Disbursement transactions, budget actuals |
| Notion | Notion API → custom Fivetran extension | Community meeting notes, prospective grantee discussions, peer funder notes |
| IDES (IL Dept. of Employment Security) | Government data extract | Employer wage records, job titles, post-program employment |
| U.S. Census ACS | Public API | Demographic and income indicators by census tract |
| Social Vulnerability Index (CDC/ATSDR) | Public API / flat file | Composite vulnerability scores including ICE rates, housing instability |
| LISC Neighborhood Quality of Life | Data partnership | Neighborhood-level composite indicators for Chicago community areas |
| Chicago Data Portal | Public API | Geocoding, community area boundaries, city service data |

### Silver Layer — Cleaned and Validated (dbt Staging + Intermediate Models)

The Silver layer applies standardization, deduplication, null resolution, and type casting via dbt models. Key transformations include:

- **Canonical organization name normalization**: Critical in philanthropic data, where the same grantee may appear as "Mercy Housing Midwest," "Mercy Housing," and "MHM" across systems
- **Address geocoding**: Grantee addresses resolved to latitude/longitude and census tract for geospatial analysis
- **Veteran unified record matching**: A probabilistic matching model that assigns a `veteran_unified_id` across grantees reporting services to the same individual — enabling cross-provider analysis without a shared identifier in the source systems
- **IDES wage record linkage**: Post-program employment outcomes linked to workforce training grantee cohorts via anonymized matching
- **Notion note parsing**: Semi-structured JSONB content from Notion pages normalized into typed records with meeting date, participants, program area tag, and extracted action items
- **Referential integrity enforcement**: Grants matched to disbursements and organizations; orphaned records flagged

Data quality rules are defined declaratively in dbt schema YAML files with `dbt test` constraints (not_null, unique, accepted_values, relationships), producing a quality score per model run surfaced in dbt's test results.

### Gold Layer — Analytics-Ready (dbt Mart Models)

The Gold layer contains aggregated, pre-joined dbt mart models optimized for direct consumption by Program Directors, the Data Scientist, dashboards, and the RAG pipeline's SQL retrieval path. Key Gold models:

- `grant_performance`: Links each grant to its disbursement schedule, milestone completions, and reported outcomes — segmented by RLD's three program pillars
- `portfolio_summary`: Aggregated by program pillar, sub-strategy, geography, and cohort year for trend analysis
- `grantee_profile`: Longitudinal view of each organization's funding history, capacity indicators, and geospatial footprint
- `veteran_services_network`: Cross-provider view of veteran individuals across housing, education, legal aid, and benefits access grantees — built on the unified veteran record
- `workforce_outcomes_ides`: Post-program employment and wage outcomes for workforce training grantees, sourced from IDES wage records rather than (notoriously low-response) grantee surveys
- `neighborhood_vulnerability`: Geocoded grantee service areas joined to social vulnerability indices, ICE rates, and LISC neighborhood quality indicators for Program Director strategy mapping
- `semantic_layer`: Pre-computed metrics and denormalized joins specifically designed to answer the most common analytical questions, reducing RAG query latency

## ETL/ELT Pipeline Design

Pipelines follow the **ELT pattern** (Extract-Load-Transform), which is the standard approach with Fivetran + Snowflake:

1. **Extract + Load**: Fivetran handles extraction from source systems and loads raw records into Snowflake Bronze tables on a configurable schedule (hourly for grants management; daily for external public data)
2. **Transform**: dbt models run on a Snowflake-native schedule (or triggered by Fivetran's dbt Cloud integration) to promote records from Bronze → Silver → Gold
3. **Incremental processing**: dbt incremental models use Snowflake `MERGE` semantics for efficient processing of only new/changed records
4. **Data quality gates**: `dbt test` runs after each model; failures are surfaced as alerts before Gold models are refreshed

For Notion and government data sources without native Fivetran connectors, lightweight Python scripts in `src/ingestion/` handle the API calls and write to Bronze tables via Snowflake's Python connector.

## Connecting to RLD's Analytical Priorities

### Measurement, Learning, and Evaluation (MLE)

Each of RLD's strategic goals and sub-strategies maps to a set of indicators tracked in the Gold layer. The `goal_indicators` Gold model links each grant to the goals and strategies it advances, enabling Program Directors to monitor:
- Where progress is on track (green)
- Where data is insufficient to assess (yellow)
- Where the portfolio is not making expected progress (red)

### The Workforce Data Gap

A persistent gap across RLD's workforce training grantees is post-program outcome data: grantees survey at 6-month, 1-year, and 2-year intervals, but response rates are poor and inconsistent. The `workforce_outcomes_ides` Gold model addresses this directly by linking program completion cohorts to IDES employer wage records — providing objective, government-verified employment and earnings data that requires no grantee survey response.

### Geospatial Analysis

The Data Scientist's geospatial work requires grantee service area addresses geocoded to latitude/longitude and joined to census tract-level indicators. The Silver layer handles geocoding via the Google Maps or Census Geocoder API; the `neighborhood_vulnerability` Gold model assembles the analysis-ready geospatial layer.

## Connecting to NiData

This pattern mirrors the enterprise data platform work led at the Federal Home Loan Bank of Chicago, where distributed processing handled high-volume structured data across 30+ source systems. The same medallion architecture, pipeline tooling, and governance patterns translate directly to the foundation's use case — at a fraction of the scale, with the same reliability guarantees.

The `src/ingestion/structured_ingestor.py` module in this repository provides a configurable, parameterized reference implementation of this ingestion pattern, designed to be swapped to any grants management system by updating the connector configuration in `config.yaml`.
