# Phase 5: Responsible AI, Governance, and Security

## The Foundation's Need

Ensure responsible AI practices, rigorous data governance, bias awareness, and privacy protection across every layer of the platform — both for the foundation's own operational data and for sensitive grantee information.

## Governance Architecture

### Unity Catalog: Single Control Plane

Databricks Unity Catalog provides centralized governance across all structured tables, AI models, and vector stores within the Lakehouse:

- **Access Control**: Role-based permissions at catalog, schema, and table level. Program Directors see their program area's grants; finance sees disbursements; the Data Strategy team has full access.
- **Row-Level Security**: Dynamic data masking and row filters applied at the catalog level, not in application code — ensuring governance cannot be bypassed by direct SQL access.
- **Column-Level Security**: Sensitive columns (grantee contact info, application narratives with personal details) are masked based on the querying principal's role.
- **Audit Logging**: Every query, every model invocation, and every data access is logged to Unity Catalog's audit trail — essential for foundation fiduciary obligations.
- **Data Lineage**: Automatic end-to-end lineage from raw source ingestion through Gold views and into RAG retrieval results, satisfying transparency requirements.

### PII Detection and Masking

Foundation data can contain sensitive grantee personal information: contact details in CRM records, names in meeting transcripts, addresses in site visit reports, and potentially financial information in grant applications.

The `src/governance/pii_masking.py` module implements automated PII detection and configurable masking, drawn directly from NiData's Quality Validator agent:

| PII Type | Detection Pattern | Default Strategy |
|---|---|---|
| Email addresses | Regex + ML classifier | `TOKENIZE` |
| Phone numbers | Regex (US formats) | `REDACT` |
| SSN / Tax ID | Regex | `HASH` |
| Full names | NER (spaCy) | `REDACT` (in public views) |
| Street addresses | NER + geocoder | `GENERALIZE` (to census tract) |
| Financial account numbers | Regex | `HASH` |

Masking strategies:
- `HASH`: Replace with a consistent cryptographic hash (preserves join-ability without exposing value)
- `REDACT`: Replace with `[REDACTED]` (use when value is never needed downstream)
- `TOKENIZE`: Replace with a reversible token stored in a secure vault (allows authorized re-identification)
- `GENERALIZE`: Replace with a less specific value (e.g., exact address → census tract)

PII detection runs automatically on ingestion. Fields flagged as PII are written to a `pii_detection_results` table and trigger a masking policy review workflow before the Silver layer write is finalized.

### Responsible AI Framework

**Bias Awareness**: The platform includes a quarterly bias audit workflow that examines whether the RAG pipeline surfaces organizations or geographies disproportionately relative to the actual grant portfolio. Disparities trigger a review by the Data Strategy team.

**Human-in-the-Loop**: All RAG-generated outputs intended for external use (data briefs, board presentations, public reports) require a human review step before publication. The platform includes a review queue with an approval workflow.

**Model Evaluation**: LLM responses are sampled and evaluated against a rubric covering factual accuracy (spot-checked against source documents), citation validity, and tone appropriateness for a philanthropic context. Evaluation results feed a feedback loop that improves retrieval configuration over time.

**Explainability**: Every RAG response includes a "show my sources" panel that reveals the exact document chunks and structured data records that informed the answer. Staff can assess whether the evidence is sufficient before acting on the response.

### AI/ML Risk Policy

The governance layer is designed in alignment with a formal AI/ML Risk Policy (modeled on the policy co-authored at the Federal Home Loan Bank of Chicago), covering:

- Model inventory and documentation requirements
- Performance monitoring thresholds and drift detection
- Incident response procedures for AI-generated errors
- Vendor risk assessment for third-party LLM providers (data residency, retention, training opt-outs)
- Periodic red-team exercises to probe for bias and factual errors

This framework ensures the foundation can confidently use AI-generated insights in grantmaking decisions while maintaining the transparency and accountability appropriate to its fiduciary role.
