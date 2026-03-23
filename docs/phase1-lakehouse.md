# Phase 1: Foundational Cloud Data Infrastructure (The Lakehouse)

## The Foundation's Need

A modern, scalable, and secure cloud-based data infrastructure with automated ingestion pipelines that can consolidate structured data from the foundation's CRM, grants management system, and financial platforms into a single, governed repository.

## Proposed Strategy: Databricks Lakehouse Architecture

The architecture proposes a **Databricks Lakehouse** as the foundational data platform. Unlike a traditional data warehouse (which handles only structured data) or a data lake (which stores everything but offers limited governance), the Lakehouse unifies both paradigms — enabling SQL analytics, AI/ML workloads, and real-time streaming on the same platform with enterprise-grade governance via Unity Catalog.

For a foundation entering an early-stage data environment with significant autonomy to shape its systems, this is the right architectural bet: it scales from a single analyst querying grant summaries today to a team running predictive grantmaking models tomorrow, without re-platforming.

## Medallion Architecture (Bronze → Silver → Gold)

Data is organized into three layers, each representing an increasing degree of quality and fitness-for-purpose.

### Bronze Layer — Raw Ingestion (Append-Only)

The Bronze layer is the system of record for raw data exactly as received from source systems. Nothing is deleted or modified. Every record carries ingestion metadata (`_ingested_at`, `_source_system`, `_batch_id`).

Source systems in scope:
- **Grants Management System** (Fluxx, Salesforce NPSP, or Submittable): grant applications, award decisions, milestone schedules
- **CRM** (Salesforce, HubSpot): grantee contact records, communication history
- **Financial System**: disbursement transactions, budget actuals, year-end balances
- **External Public APIs**: U.S. Census Bureau ACS, Chicago Data Portal, HMDA, and sector-specific open datasets

### Silver Layer — Cleaned and Validated

The Silver layer applies standardization, deduplication, null resolution, and type casting. Key transformations include canonical organization name normalization (critical in philanthropic data, where the same grantee may appear as "Habitat for Humanity Chicago," "Habitat Chicago," and "HFHC" across systems), address geocoding for geographic analysis, and referential integrity enforcement between grants and disbursements.

Data quality rules are defined declaratively in `config/config.yaml` and enforced as Great Expectations or Delta Live Tables constraints, producing a quality score per batch.

### Gold Layer — Analytics-Ready

The Gold layer contains aggregated, pre-joined views optimized for direct consumption by analysts, dashboards, and the RAG pipeline's SQL retrieval path. Key Gold tables:

- `grant_performance`: Links each grant to its disbursement schedule, milestone completions, and reported outcomes
- `portfolio_summary`: Aggregated by program area, geography, and cohort year for trend analysis
- `grantee_profile`: Longitudinal view of each organization's funding history and capacity indicators
- `semantic_layer`: Pre-computed metrics and denormalized joins specifically designed to answer the most common analytical questions, reducing RAG query latency

## ETL/ELT Pipeline Design

Pipelines are implemented as **Delta Live Tables (DLT)** workflows on Databricks, which provide:
- Declarative pipeline definition (Python or SQL)
- Automatic lineage tracking
- Built-in data quality expectations with quarantine tables
- Incremental processing via Delta's `MERGE` semantics

For CRM and grants management systems, the ingestion pattern uses:
1. Scheduled API polling or webhook-based triggers
2. Change Data Capture (CDC) where source systems support it
3. Full-refresh with delta detection for systems without CDC

## Connecting to NiData

This pattern mirrors the enterprise Databricks migration led at the Federal Home Loan Bank of Chicago, where Spark-based distributed processing handled high-volume structured data across 30+ source systems. The same medallion architecture, pipeline tooling, and governance patterns translate directly to the foundation's use case — at a fraction of the scale, with the same reliability guarantees.

The `src/ingestion/structured_ingestor.py` module in this repository provides a configurable, parameterized reference implementation of this ingestion pattern, designed to be swapped to any grants management system by updating the connector configuration in `config.yaml`.
