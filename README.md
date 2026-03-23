# Architecting an AI-Enabled Knowledge Platform for Philanthropic Impact

**A Strategic Blueprint for the Richard L. Duchossois Foundation — and the Philanthropic Sector**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## Executive Summary

The Richard L. Duchossois Foundation (RLD) operates with a vital mission: to address seemingly intractable social problems and improve the lives of families, veterans, and entrepreneurs in the Chicago region. As the foundation establishes its formal data strategy, there is a unique opportunity to transform data from a standard compliance exercise into a powerful catalyst for systemic change.

This repository is a **strategic blueprint and working architectural framework** for building an AI-enabled knowledge platform that marries structured financial/grant data with unstructured qualitative knowledge — empowering foundation staff to ask complex strategic questions and receive source-grounded, citable answers.

> **Designed for RLD. Built to generalize.** While the primary use case is the Richard L. Duchossois Foundation, this architecture is intentionally parameterized. Any philanthropic organization with grants data in a CRM and institutional knowledge locked in reports and transcripts can adapt this pattern by updating `config/config.yaml`.

---

## The Core Problem

In philanthropic data strategy, the **"what"** (grant amounts, dates, grantee demographics) lives in structured databases. The **"why"** and **"how"** (community needs, strategic learnings, grantee friction points) live in unstructured formats: progress reports, meeting notes, research transcripts, and field interviews.

Staff currently cannot ask a question like:

> *"What strategies have been most effective in creating family-sized affordable housing in Chicago, and where do gaps remain?"*

...and get an answer that synthesizes both the financial track record **and** the qualitative learnings from the field. This architecture solves that.

---

## Proposed Architecture: 5-Phase Implementation

```
Raw Sources (CRM, Grants Mgmt, PDFs, Transcripts, Public APIs)
        │
        ▼
┌───────────────────────────────────────────────────┐
│  Phase 1: Cloud Lakehouse (Databricks / Delta)     │
│  Bronze → Silver → Gold Medallion Architecture    │
│  Automated ETL/ELT pipelines                      │
└───────────────────────────────────────────────────┘
        │                          │
        ▼                          ▼
┌─────────────────┐     ┌──────────────────────────┐
│  Phase 2:       │     │  Structured Gold Tables   │
│  Unstructured   │     │  (SQL-queryable)          │
│  Pipeline       │     └──────────────────────────┘
│  Chunk → Embed  │                │
└─────────────────┘                │
        │                          │
        ▼                          ▼
┌───────────────────────────────────────────────────┐
│  Phase 3: Knowledge Graph                          │
│  Bidirectional links:                             │
│  Grant_ID ↔ Progress_Report_Chunk ↔ Concept_Node │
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
│  Unity Catalog, PII masking, Human-in-the-loop    │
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

## Generalizing to the Philanthropic Sector

This blueprint is intentionally designed as a **repeatable pattern**. To adapt it for another foundation or nonprofit:

1. Update `config/config.yaml` with your CRM connector, cloud platform, and LLM provider
2. Swap the Bronze ingestion scripts for your grants management system's export format
3. Point the unstructured pipeline at your document storage (S3, SharePoint, Google Drive)
4. The graph schema, RAG pipeline, and governance layer require no changes

Tested reference systems: Fluxx, Salesforce NPSP, Submittable (grants mgmt); Databricks, AWS S3, Azure ADLS (storage); OpenAI, Databricks Foundation Models, Anthropic (LLM).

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
