# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Does

NiData is an enterprise AI platform that automates data ingestion requirements capture. It provides **two independent deployment targets** sharing the same business logic:

- **`docker/`** — Platform-agnostic, PostgreSQL-backed, Docker Compose deployment
- **`databricks/`** — Cloud-native, Unity Catalog (Delta Lake) deployment

Always confirm which deployment target is in scope before making changes. SQL syntax and configuration differ significantly between the two (see `SOLUTION_ARCHITECTURE.md`).

## Development Commands

### Docker Deployment (primary for local dev)

```bash
# Start all services
cd docker
docker-compose -f docker/docker-compose.yml up -d

# Rebuild after dependency/code changes
docker-compose -f docker/docker-compose.yml up -d --build

# Run Streamlit locally without Docker
cd docker
pip install -r requirements.txt
streamlit run app/streamlit_app.py

# Run the 7-agent delivery pipeline via CLI
python docker/app/multi_agent_delivery.py --use-case-id UC-2026-001 --use-case-file data.json --platform standalone
```

### Testing

```bash
# Run all tests (from repo root)
python tests/run_all_tests.py

# Run pytest directly (from docker/tests)
cd docker
pytest tests/

# Run with coverage
pytest --cov=app tests/

# E2E tests (Playwright required)
# Tests are in tests/e2e/test_credit_risk_ui.py
# Set NIDATA_URL env var to override default http://localhost:8501
```

### Environment Setup

```bash
# Copy env template
cp docker/config/.env.example docker/config/.env
# Edit .env with DATABASE_URL, ANTHROPIC_API_KEY, OPENAI_API_KEY, etc.
```

## Architecture

### Application Layer (`docker/app/`)

Two agent pipelines coexist:

**Legacy 8-agent BI-enhanced pipeline** (via `agent_orchestration.py` + `bi_enhanced_orchestration.py`):
- `BaseAgent` / `AgentOrchestrator` — abstract base + execution framework with cost tracking, retry, DB logging
- `bi_enhanced_agents.py` — 8 specialized agents: Requirements Analyzer, Architecture Designer, Code Generator, Test Case Generator, Documentation Generator, Quality Validator, Lineage Mapper, Impact Analyzer
- `bi_enhanced_orchestration.py` — LangGraph-style workflow coordinating the 8 agents
- Agents read system prompts from `docker/prompts/*.txt`

**7-agent delivery pipeline** (`multi_agent_delivery.py`):
- Sequential chain: Assessment & Discovery → Data Architect → Data Modeling → Senior Data Engineering → Quality Engineering → BSA → Review & Summary
- Each agent passes vetted context to the next via `DeliveryContext` dataclass
- `artifact_formatter.py` — converts agent output into SQL DDL, pytest suites, and Markdown (written to `docker/output/{use_case_id}/`)
- `feedback_loop.py` — records misses/failures to improve future runs (file-based or Unity Catalog)
- `streamlit_artifact_viewer.py` — tabbed Streamlit viewer for delivery artifacts, integrated into main app via sidebar
- Agents read system prompts from `docker/prompts/*.txt` (separate set from legacy)

### Supporting Modules

- `schema_setup.py` — creates/migrates 26+ database tables; supports both Databricks Unity Catalog and PostgreSQL
- `csv_bulk_loader.py` — validates and bulk-loads CSV data into tables
- `streamlit_app.py` — 9-step wizard UI; uses `st.session_state` heavily; calls `utils/error_manager.py` for centralized error notifications
- `intake_validator.py` / `intake_gate_integration.py` — validates use case forms with PK/FK checks at application level (Unity Catalog constraints are declarative only)
- `graph_query_layer.py` — multi-hop knowledge graph traversal (up to 5 hops) for impact analysis
- `bi_parser_utility.py` — parses Tableau TWB/TWBX files and Power BI DAX measures
- `bi_database_connectors.py` — direct database connectors for Tableau PostgreSQL (port 8060) and Power BI XMLA endpoint
- `utils/error_manager.py` — singleton `ErrorManager`; use `get_error_manager()` to access; every method is self-healing via `_ensure_initialized()` to handle new Streamlit sessions

### Configuration

```
docker/config/config.yaml          # Base config (platform, database, agents, delivery_agents, tableau, features)
docker/config/config.dev.yaml      # Dev overrides
docker/config/config.prod.yaml     # Prod overrides
docker/config/config.standalone.yaml  # Standalone (non-Databricks) overrides
docker/config/.env                 # Secrets and env-specific values (not committed)
```

Config hierarchy: `config.yaml` → `config.{environment}.yaml` → environment variables → secrets.

The `DEPLOYMENT_MODE` / `PLATFORM_TYPE` env var switches behavior between `databricks` and `standalone`. Agent model defaults to `databricks-meta-llama-3-3-70b-instruct`; override in config for OpenAI or Anthropic.

### Docker Services (`docker/docker/docker-compose.yml`)

| Service | Port | Purpose |
|---------|------|---------|
| `postgres` | 5432 | PostgreSQL (auto-initialized with `schema.sql`) |
| `streamlit-app` | 8501 | Main web UI |
| `agent-orchestrator` | — | Long-running container for manual agent execution |
| `schema-setup` | — | One-shot schema migration |
| `adminer` | 8080 | DB management UI |
| `nginx` | 80/443 | Reverse proxy (profile: `production`) |
| `tableau-integration` | — | Optional Tableau connector (profile: `tableau`) |

### Database Schema

- Core tables in `docker/docker/schema.sql` (26 tables: `use_case_master`, `functional_requirements`, `source_systems`, `source_tables`, etc.)
- BI metadata tables in `docker/docker/bi_metadata_schema.sql` (bi_workbooks, bi_calculated_fields, graph_nodes, graph_edges, pii_detection_results, etc.)

### Databricks Solution (`databricks/`)

Mirrors the Docker solution but uses:
- Unity Catalog DDL (`USING DELTA`, `TBLPROPERTIES`, no enforced FK constraints)
- Databricks Foundation Model endpoints
- Databricks Volumes instead of local filesystem paths
- Databricks secrets instead of `.env` files
- Notebooks in `databricks/notebooks/` as primary entrypoints

## Key Patterns

- **Error Manager singleton**: `get_error_manager()` returns a module-level singleton. Use `_ensure_initialized()` guard in every method that touches `st.session_state` — this is required because the singleton persists across Streamlit page loads but `session_state` does not.
- **Prompt files**: Agent system prompts live in `docker/prompts/*.txt`. The 8-agent legacy pipeline and 7-agent delivery pipeline use different prompt files from the same directory.
- **Artifact output**: Delivery pipeline writes to `docker/output/{use_case_id}/sql/`, `tests/`, `metadata/`, with `delivery_summary.md` and `sdlc_artifacts.md` at the use-case root.
- **Platform detection**: Code checks `config['platform']['type']` (or `DEPLOYMENT_MODE` env var) to branch between Databricks and standalone behavior. Avoid hardcoding either path.

## Cross-Domain Agent RACI

Four domain-scoped subagent skills govern enterprise data work. Each has a `SKILL.md` under `.claude/skills/`:

| Skill directory | Agent |
|----------------|-------|
| `.claude/skills/data-governance/` | Data Governance Agent |
| `.claude/skills/data-engineering/` | Data Engineering Agent |
| `.claude/skills/business-intelligence/` | Business Intelligence Agent |
| `.claude/skills/machine-learning/` | Machine Learning Agent |

### Conflict Resolution Priority

When agent responsibilities overlap, this precedence applies:

1. **Data Governance** — final authority on classification, DQ rule definitions, PII strategy, and data contract terms
2. **Data Engineering** — final authority on pipeline implementation, DDL, table design, and performance
3. **Business Intelligence** — sign-off authority on data contract consumption requirements and report metric definitions
4. **Machine Learning** — sign-off authority on feature definitions and model data contracts

### RACI Matrix

| Decision | Governance | Engineering | BI | ML |
|----------|-----------|-------------|----|----|
| PII classification | **R/A** | C | I | I |
| DQ rule definition | **R/A** | C | C | C |
| Schema / DDL | C | **R/A** | I | I |
| Pipeline implementation | I | **R/A** | I | I |
| Semantic layer metrics | C | **R/A** | C | C |
| Report certification | C | I | **R/A** | I |
| Model data contract | C | C | **C** | **R/A** |
| Feature Store schema | C | **R** | I | **A** |
| Platform routing / dialect translation | I | **R/A** | I | I |

> R = Responsible, A = Accountable, C = Consulted, I = Informed

### Codebase Mapping

SKILL.md files speak in abstract layers. Map each abstract layer to the active NiData codebase equivalent:

| Abstract Layer | NiData codebase equivalent |
|---|---|
| **Governance Control Plane** | Unity Catalog (`TBLPROPERTIES`) or PostgreSQL comments + `pii_detection_results` table |
| **Semantic Layer** | `docker/docker/schema.sql` Gold views / Databricks semantic tables |
| **Compute Engine / Transformation** | SQL in `docker/output/{use_case_id}/sql/` generated by delivery pipeline |
| **Orchestration Engine** | `multi_agent_delivery.py` sequential agent chain or `bi_enhanced_orchestration.py` |
| **Model Registry** | MLflow standalone or Databricks-managed; target integration in `databricks/` notebooks |
| **Feature Store** | Databricks Feature Store (Delta) or PostgreSQL feature tables (`docker/`) |
| **BI Visualization Layer** | Tableau + Power BI (backend-agnostic; same tools for both platforms) |
