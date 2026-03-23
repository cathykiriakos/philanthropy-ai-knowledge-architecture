# NiData Solution Architecture

This document describes the dual-solution architecture of NiData and provides guidance for managing both solutions within a single repository.

## Overview

NiData supports two independent deployment targets:

1. **Databricks Solution** (`databricks/`) - Unity Catalog + Delta Lake
2. **Docker Solution** (`docker/`) - PostgreSQL + platform-agnostic

While both solutions serve the same business purpose (automated data ingestion requirements capture), they are designed to be **completely independent** and **platform-optimized**.

## New in 2026

### February 2026: Multi-Agent Delivery Pipeline

A 7-agent sequential delivery pipeline that transforms use case requirements into production-ready artifacts:

- **7-Agent Chain**: Assessment & Discovery → Data Architect → Data Modeling → Senior Data Engineering → Quality Engineering → BSA → Review & Summary
- **Actionable Outputs**: SQL DDL scripts, pytest test suites, Markdown summaries, SDLC artifacts (not raw JSON)
- **Feedback Loop**: Miss Analysis mechanism records validation failures and user feedback to improve future runs
- **Artifact Viewer**: Streamlit-integrated tabbed viewer for delivery artifacts with download support

**Key modules:** `multi_agent_delivery.py`, `artifact_formatter.py`, `feedback_loop.py`, `streamlit_artifact_viewer.py`

See the **[Multi-Agent Delivery Guide](docs/user-guides/MULTI_AGENT_DELIVERY_GUIDE.md)** for full documentation.

### January 2026: BI Metadata Intelligence & Graph-Based Context

- **BI Metadata Intelligence**: Direct extraction from Tableau PostgreSQL and Power BI XMLA endpoints
- **Graph-Based Context**: Knowledge graph for lineage tracking and multi-hop impact analysis
- **Enhanced AI Agents**: 8 agents now support BI blending, PII detection, and graph traversal
- **Gold Layer Reconciliation**: Automated testing between BI report calculations and source data

## Why Separate Solutions?

### Different SQL Syntax Requirements

| Feature | Databricks | PostgreSQL |
|---------|------------|------------|
| String Type | `STRING` | `VARCHAR(n)`, `TEXT` |
| Primary Keys | Not enforced in Delta | `PRIMARY KEY` constraint |
| Foreign Keys | Application-level | `REFERENCES` constraint |
| Indexes | Not supported | `CREATE INDEX` |
| Upsert | `MERGE INTO` | `ON CONFLICT DO UPDATE` |
| Default Values | `DEFAULT CURRENT_TIMESTAMP()` | `DEFAULT CURRENT_TIMESTAMP` |
| Table Format | `USING DELTA` | Standard tables |
| Table Properties | `TBLPROPERTIES (...)` | Not applicable |

### Different Configuration Needs

**Databricks requires:**
- Unity Catalog names (catalog, schemas)
- Volume paths for file storage
- Delta Lake table properties
- Databricks Foundation Model endpoints
- Secret scope references
- Workspace file paths

**Docker/PostgreSQL requires:**
- Database connection strings
- Container networking
- Volume mounts
- External API keys (OpenAI, Anthropic)
- Environment variables

## Directory Structure

```
NiData/
├── databricks/                   # DATABRICKS SOLUTION
│   ├── app/                      # Databricks-specific Python code
│   │   ├── schema_setup_databricks.py
│   │   ├── multi_agent_delivery.py    # NEW: 7-agent delivery pipeline
│   │   ├── artifact_formatter.py      # NEW: SQL/Markdown/Python formatters
│   │   ├── feedback_loop.py           # NEW: Miss Analysis mechanism
│   │   └── streamlit_artifact_viewer.py # NEW: Artifact viewer
│   ├── config/                   # Databricks configuration
│   │   ├── config.dev.yaml
│   │   ├── config.databricks.yaml     # Includes delivery_agents config
│   │   └── config.prod.yaml
│   ├── prompts/                  # NEW: 7 delivery agent prompts
│   ├── notebooks/                # Databricks notebooks
│   ├── sql/                      # Databricks SQL (Delta Lake syntax)
│   ├── utils/                    # Databricks utilities
│   └── workflows/                # Job definitions
│
├── docker/                       # DOCKER SOLUTION
│   ├── app/                      # Platform-agnostic Python code
│   │   ├── schema_setup.py
│   │   ├── csv_bulk_loader.py
│   │   ├── agent_orchestration.py
│   │   ├── streamlit_app.py
│   │   ├── multi_agent_delivery.py    # NEW: 7-agent delivery pipeline
│   │   ├── artifact_formatter.py      # NEW: SQL/Markdown/Python formatters
│   │   ├── feedback_loop.py           # NEW: Miss Analysis mechanism
│   │   ├── streamlit_artifact_viewer.py # NEW: Artifact viewer
│   │   ├── bi_parser_utility.py       # BI metadata parsing
│   │   ├── bi_database_connectors.py  # Tableau PG & Power BI XMLA
│   │   ├── bi_enhanced_orchestration.py # BI-enhanced workflow
│   │   ├── bi_enhanced_agents.py      # Enhanced AI agents
│   │   └── graph_query_layer.py       # Knowledge graph traversal
│   ├── config/                   # Docker configuration (includes delivery_agents)
│   ├── docker/                   # Docker infrastructure
│   ├── prompts/                  # 8 legacy + 7 delivery agent prompts
│   └── tests/                    # Docker-specific tests
│
├── docs/                         # Shared documentation
│   └── user-guides/
│       └── MULTI_AGENT_DELIVERY_GUIDE.md  # NEW: Delivery pipeline guide
└── tests/                        # Shared integration tests
```

## BI Metadata Intelligence Architecture

### Component Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    BI METADATA DISCOVERY                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │ File Parsing │  │  Database    │  │   REST API   │          │
│  │  TWB/TWBX    │  │  Connection  │  │   Metadata   │          │
│  │  PBIX Meta   │  │  Tableau PG  │  │   Tableau    │          │
│  └──────┬───────┘  │  Power BI    │  │   Power BI   │          │
│         │          └──────┬───────┘  └──────┬───────┘          │
│         │                 │                 │                   │
│         └─────────────────┼─────────────────┘                   │
│                           │                                     │
│                   ┌───────▼───────┐                             │
│                   │ BIMetadata    │                             │
│                   │ Discovery     │                             │
│                   │ Service       │                             │
│                   └───────┬───────┘                             │
│                           │                                     │
└───────────────────────────┼─────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────┐
│                    KNOWLEDGE GRAPH LAYER                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│   Nodes: Tables, Columns, Reports, Visualizations,              │
│          Calculated Fields, Data Sources, Business Rules        │
│                                                                  │
│   Edges: CONTAINS, REFERENCES, DERIVED_FROM, VISUALIZES,        │
│          FILTERS, AGGREGATES, DEPENDS_ON, IMPACTS               │
│                                                                  │
│   Operations: Multi-hop Traversal, Impact Assessment,           │
│               Lineage Chain, Context Window                     │
│                                                                  │
└───────────────────────────┬─────────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────────┐
│                  ENHANCED AI AGENT FRAMEWORK                     │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐    │
│  │  Requirements  │  │    Quality     │  │   Test Case    │    │
│  │   Analyzer     │  │   Validator    │  │   Generator    │    │
│  │  + BI Blending │  │  + PII Detect  │  │  + Gold Layer  │    │
│  └────────────────┘  └────────────────┘  └────────────────┘    │
│                                                                  │
│  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐    │
│  │    Impact      │  │   Lineage      │  │   Code         │    │
│  │   Analyzer     │  │    Mapper      │  │   Generator    │    │
│  │ + Graph Multi  │  │  + BI Lineage  │  │  + BI Logic    │    │
│  │   Hop Analysis │  │                │  │   Preserve     │    │
│  └────────────────┘  └────────────────┘  └────────────────┘    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│              MULTI-AGENT DELIVERY PIPELINE (NEW)                 │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  [Assessment] → [Data Arch] → [Modeling] → [Engineering]        │
│       ↓             ↓             ↓             ↓                │
│  [Quality Eng] → [BSA Agent] → [Review & Summary]               │
│                                                                  │
│  Outputs: SQL DDL | pytest | Markdown | SDLC Artifacts          │
│  Feedback Loop: Miss Analysis → Improvement Context             │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### Data Flow

1. **Discovery Phase**: BI metadata extracted via file parsing, database connections, or REST APIs
2. **Normalization Phase**: Metadata converted to common BIWorkbook format
3. **Graph Loading Phase**: Entities and relationships loaded into knowledge graph
4. **Agent Enhancement Phase**: AI agents receive BI context for informed analysis
5. **Reconciliation Phase**: Gold Layer tests validate BI calculations against source data

### BI Database Connectors

| Connector | Target | Port | Use Case |
|-----------|--------|------|----------|
| TableauPostgresConnector | Tableau Repository | 8060 | Extract calculated fields, datasources |
| PowerBIXMLAConnector | Power BI XMLA | - | Extract DAX measures via DMV |
| PowerBIAzureSQLConnector | Azure SQL | 1433 | Power BI metadata in Azure SQL |

### PII Detection & Masking

The Quality Validator agent includes automated PII detection:

| PII Type | Detection Pattern | Default Masking |
|----------|------------------|-----------------|
| SSN | `ssn`, `social_security`, `\d{3}-\d{2}-\d{4}` | REDACT |
| Email | `email`, `e_mail`, `.*@.*\\..*` | HASH |
| Phone | `phone`, `mobile`, `\d{10}` | TRUNCATE |
| Credit Card | `card_number`, `cc_num`, `\d{16}` | TOKENIZE |

---

## Managing the Repository

### Branch Strategy

**Recommended approach: Feature branches by platform**

```
main                              # Stable release
├── develop                       # Integration branch
├── feature/databricks-xyz        # Databricks-specific features
├── feature/docker-xyz            # Docker-specific features
└── feature/shared-xyz            # Shared component changes
```

### When to Modify Each Solution

**Databricks changes (`databricks/`):**
- Unity Catalog configuration
- Delta Lake table properties
- Databricks notebook updates
- Foundation Model integration
- Workspace path handling

**Docker changes (`docker/`):**
- PostgreSQL schema updates
- Docker Compose configuration
- Container networking
- External API integrations
- Streamlit app updates

**Shared changes (affects both):**
- Business logic in shared utilities
- Documentation
- Core data models (requires updates to both schemas)

### Keeping Solutions in Sync

When making changes to the **data model**:

1. Update `docker/docker/schema.sql` (PostgreSQL syntax)
2. Update `databricks/sql/schema_databricks.sql` (Delta Lake syntax)
3. Update `docker/docker/bi_metadata_schema.sql` (BI metadata tables)
4. Update configuration files if new settings needed
5. Update tests for both platforms

When making changes to **BI Metadata Intelligence**:

1. Update `docker/app/bi_parser_utility.py` (parsing logic)
2. Update `docker/app/bi_database_connectors.py` (connector changes)
3. Update `docker/app/bi_enhanced_agents.py` (agent enhancements)
4. Ensure Databricks notebooks can import the modules
5. Test with both file-based and database-based extraction

**Example: Adding a new table**

PostgreSQL (`docker/docker/schema.sql`):
```sql
CREATE TABLE IF NOT EXISTS new_table (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_new_table_name ON new_table(name);
```

Databricks (`databricks/sql/schema_databricks.sql`):
```sql
CREATE TABLE IF NOT EXISTS {catalog}.{use_cases_schema}.new_table (
    id STRING NOT NULL COMMENT 'Primary key',
    name STRING NOT NULL COMMENT 'Display name',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP() COMMENT 'Created timestamp'
)
USING DELTA
COMMENT 'Description of the table'
TBLPROPERTIES (
    'delta.enableChangeDataFeed' = 'true',
    'delta.autoOptimize.optimizeWrite' = 'true'
);
```

## Testing Strategy

### Platform-Specific Tests

- `databricks/` tests run in Databricks notebooks
- `docker/tests/` tests run locally or in CI

### Shared Tests

- Integration tests in `tests/` can be adapted for both platforms
- Focus on business logic validation

## Future Considerations

### Potential Improvements

1. **Code Generation**: Generate both SQL files from a single schema definition
2. **Schema Validation**: Automated checks to ensure schemas stay in sync
3. **CI/CD**: Separate pipelines for each platform with shared validation

### When to Consider Splitting

If the solutions diverge significantly, consider:
- Separate repositories with shared core library
- Monorepo with explicit package boundaries
- Git submodules for shared components

Currently, the single repository approach works well because:
- Shared documentation benefits both users
- Most business logic is the same
- Easier to maintain consistency
- Single source of truth for requirements

## Summary

The dual-solution architecture allows NiData to provide:

1. **Databricks users**: Native Unity Catalog integration with Delta Lake optimizations
2. **Docker users**: Platform-agnostic deployment with PostgreSQL

Both solutions now include:

- **Multi-Agent Delivery Pipeline**: 7-agent sequential chain producing SQL DDL, pytest suites, and Markdown artifacts
- **Feedback Loop / Miss Analysis**: Continuous improvement mechanism for agent outputs
- **Artifact Formatter**: SQL, Python, and Markdown output (replaces raw JSON)
- **Streamlit Artifact Viewer**: Tabbed UI for reviewing delivery artifacts
- **BI Metadata Intelligence**: Direct extraction from Tableau and Power BI platforms
- **Graph-Based Context**: Knowledge graph for lineage and impact analysis
- **Enhanced AI Agents**: 8 agents with BI blending, PII detection, and graph traversal
- **Gold Layer Reconciliation**: Automated testing between BI reports and source data

Both solutions deliver the same business value while being optimized for their respective platforms.

---

**Maintained by**: NiData Development Team
**Last Updated**: February 2026
