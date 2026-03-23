# Architecting an AI-Enabled Knowledge Platform for Philanthropic Impact

**A Strategic Blueprint for the Richard L. Duchossois Foundation — and the Philanthropic Sector**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## Executive Summary

The Richard L. Duchossois Foundation (RLD) operates with a vital mission: to address seemingly intractable social problems and improve the lives of families, veterans, and entrepreneurs in the Chicago region. Across three strategic pillars — **Strong Families**, **Veterans**, and **Entrepreneurship** — RLD funds a portfolio of grantees while simultaneously building the data infrastructure needed to understand, measure, and multiply that impact.

This repository is a **strategic blueprint and working architectural framework** for building an AI-enabled knowledge platform that marries structured financial/grant data with unstructured qualitative knowledge — empowering Program Directors, Research Analysts, and a Data Scientist to ask complex strategic questions and receive source-grounded, citable answers.

The platform serves two audiences simultaneously:
- **Internal**: A measurement, learning, and evaluation (MLE) engine that tracks goal-level indicators, synthesizes qualitative research, and surfaces where the portfolio is making progress — and where it is not
- **External**: A data ecosystem catalyst that powers a Data Accelerator program for grantees, builds connective tissue across Chicago's fragmented service-provider data landscape, and enables geospatial and cross-provider analysis not possible with any single organization's data alone

> **Designed for RLD. Built to generalize.** While the primary use case is the Richard L. Duchossois Foundation, this architecture is intentionally parameterized. Any philanthropic organization with grants data in a CRM and institutional knowledge locked in reports and transcripts can adapt this pattern by updating `config/config.yaml`.

---

## The Core Problem

In philanthropic data strategy, the **"what"** (grant amounts, dates, grantee demographics) lives in structured databases. The **"why"** and **"how"** (community needs, strategic learnings, grantee friction points) live in unstructured formats: progress reports, Notion notes from community meetings, research transcripts, and prospective grantee discussions.

RLD's Program Directors have the best information available to make strategic decisions — but that information is scattered across a grants management database, Notion workspaces, PDFs, and transcripts that Research Analysts are manually coding and tagging by domain. Staff currently cannot ask questions like:

> *"Across our housing and childcare portfolio, what are grantees identifying as the primary barriers to serving families outside standard hours, and where does that match or contradict the field research?"*

> *"Which veteran service providers in our network are working with the same individuals, and what would a unified service record reveal about gaps in legal, housing, and benefits access?"*

> *"For workforce training grantees reporting poor 6-month post-program survey response rates, what does IDES employer wage data show about actual employment outcomes?"*

...and get answers that synthesize both the financial track record **and** the qualitative learnings from the field. This architecture solves that.

---

## Proposed Architecture: 5-Phase Implementation

```
Raw Sources:
  Grants Mgmt DB │ Notion Notes │ PDFs/Whitepapers │ Transcripts
  IDES Wage Data │ Census ACS   │ LISC Neighborhood │ Chicago Open Data
        │
        ▼  Fivetran (structured) + custom connectors (unstructured)
┌───────────────────────────────────────────────────┐
│  Phase 1: Cloud Data Platform (Snowflake + dbt)   │
│  Bronze → Silver → Gold Medallion Architecture    │
│  Fivetran ELT + dbt transformation models         │
└───────────────────────────────────────────────────┘
        │                          │
        ▼                          ▼
┌─────────────────┐     ┌──────────────────────────┐
│  Phase 2:       │     │  Structured Gold Models   │
│  Unstructured   │     │  (SQL-queryable in        │
│  Pipeline       │     │   Snowflake)              │
│  Chunk → Embed  │     └──────────────────────────┘
└─────────────────┘                │
        │                          │
        ▼                          ▼
┌───────────────────────────────────────────────────┐
│  Phase 3: Knowledge Graph                          │
│  Bidirectional links:                             │
│  Grant_ID ↔ Progress_Report_Chunk ↔ Concept_Node │
│  VeteranID ↔ ServiceProvider ↔ ProgramEnrollment │
└───────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────┐
│  Phase 4: RAG Pipeline                             │
│  NL Query → Hybrid Retrieval → LLM Synthesis      │
│  Source-grounded answers with grant/page citations │
└───────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────┐
│  Phase 5: Governance & Responsible AI              │
│  Snowflake RBAC, PII masking, Human-in-the-loop   │
└───────────────────────────────────────────────────┘
```

See [`/architecture`](./architecture/) for full Mermaid diagrams of each layer.

---

## Repository Structure

```
philanthropy-ai-knowledge-architecture/
├── README.md                          # This file
│
├── architecture/                      # Mermaid system diagrams
│   ├── system-overview.mermaid        # Full end-to-end data flow
│   ├── medallion-architecture.mermaid # Bronze/Silver/Gold layers
│   └── phase3-knowledge-graph.mermaid # Knowledge graph node/edge model
│
├── docs/                              # Phase-by-phase strategic blueprint
│   ├── phase1-lakehouse.md
│   ├── phase2-unstructured-pipeline.md
│   ├── phase3-knowledge-graph.md
│   ├── phase4-rag-pipeline.md
│   └── phase5-governance.md
│
├── src/                               # Python scaffolding
│   ├── ingestion/                     # ETL pipelines (structured + unstructured)
│   │   ├── structured_ingestor.py     # CRM/grants → Bronze layer
│   │   └── unstructured_ingestor.py   # PDF/transcript chunking pipeline
│   ├── embeddings/                    # Vectorization utilities
│   │   └── vectorizer.py
│   ├── graph/                         # Knowledge graph construction + traversal
│   │   └── knowledge_graph.py
│   ├── rag/                           # RAG query pipeline
│   │   └── rag_pipeline.py
│   └── governance/                    # PII detection and masking
│       └── pii_masking.py
│
├── sql/                               # DDL schemas (Unity Catalog / PostgreSQL)
│   ├── bronze/                        # Raw ingestion tables
│   ├── silver/                        # Cleaned and validated tables
│   └── gold/                          # Analytics-ready views and semantic layer
│
├── config/
│   ├── config.yaml                    # Default configuration
│   └── config.example.yaml           # Setup template
│
└── requirements.txt
```

---

## RLD-Specific Data Ecosystem

### Program Pillars and Priority Use Cases

| Pillar | Key Analytical Questions |
|--------|-------------------------|
| **Strong Families** | Housing stability trends; childcare availability outside standard hours; education-to-workforce pathway gaps; maternal & child/youth mental health access by neighborhood |
| **Veterans** | Cross-provider service coordination; unified veteran record across housing, education, and benefits access grantees; benefit access gaps |
| **Entrepreneurship** | Equitable access to capital and business development resources; demographic reach of entrepreneurship programs |

### User Personas

| Role | Primary Platform Use |
|------|---------------------|
| **Program Director (×3)** | Strategy-level queries against the full portfolio; RAG-powered briefing synthesis before site visits and board presentations |
| **Research Analyst** | Qualitative data ingestion, domain tagging of transcripts, and synthesis of coded research into the knowledge platform |
| **Data Scientist** | Predictive analytics, geospatial analysis (neighborhood vulnerability + geocoded grantee addresses), and IDES workforce outcome modeling |

### Key Data Sources

| Source | Type | Ingestion Method |
|--------|------|-----------------|
| Grants management database | Structured | Fivetran |
| CRM (contacts, communications) | Structured | Fivetran |
| Notion (community meeting notes, prospective grantee discussions, peer funder notes) | Semi-structured | Notion API connector |
| Grant application narratives (Q&A responses) | Structured + text | Fivetran |
| Research PDFs and whitepapers | Unstructured | Document pipeline |
| Grantee structured-conversation transcripts | Unstructured | Transcript pipeline + analyst domain tagging |
| IDES employer wage records | Structured | Government data extract |
| U.S. Census ACS, Social Vulnerability Index | Structured | Public API |
| LISC neighborhood quality-of-life data | Structured | Data partnership |
| Chicago Data Portal (geocoding, community area boundaries) | Structured | Public API |

## Generalizing to the Philanthropic Sector

This blueprint is intentionally designed as a **repeatable pattern**. To adapt it for another foundation or nonprofit:

1. Update `config/config.yaml` with your Fivetran connectors, Snowflake credentials, and LLM provider
2. Swap the Bronze ingestion scripts for your grants management system's export format
3. Point the unstructured pipeline at your document storage (Notion, SharePoint, Google Drive, S3)
4. The graph schema, RAG pipeline, and governance layer require no changes

Tested reference systems: Fluxx, Salesforce NPSP, Submittable (grants mgmt); Snowflake (cloud warehouse); Fivetran (ELT); dbt (transformation); OpenAI, Anthropic (LLM).

---

## Getting Started

```bash
git clone https://github.com/cathykiriakos/philanthropy-ai-knowledge-architecture.git
cd philanthropy-ai-knowledge-architecture

pip install -r requirements.txt

cp config/config.example.yaml config/config.yaml
# Edit config.yaml with your platform credentials

# Run a sample RAG query
python -m src.rag.rag_pipeline \
  --query "What strategies have been effective for affordable housing grants?"
```

---

## About the Author

**Catherine Kiriakos** is a senior data engineering leader with 15+ years bridging technical architecture and mission-driven strategy. As a **Chicago Innovation Fellow**, she is developing *NiData* — an agentic AI platform for automated data engineering using LLM orchestration, knowledge graph traversal, and multi-agent pipelines. The techniques in this blueprint are drawn directly from production patterns in NiData.

Previously, Catherine orchestrated an enterprise-wide migration to Databricks at the Federal Home Loan Bank of Chicago and co-authored the institution's inaugural AI/ML Risk Policy. She serves on the **Oak Park Civic Information Systems Commission** and volunteers with the **Community Fridge Project**.

---

*Navigate to `/docs` for the full phase-by-phase implementation blueprint, and `/architecture` for data flow diagrams.*
