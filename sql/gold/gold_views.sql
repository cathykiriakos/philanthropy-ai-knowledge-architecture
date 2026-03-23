-- =============================================================================
-- Gold Layer: Analytics-Ready Views and Semantic Layer
-- =============================================================================
-- Consumed by: dashboards, direct analyst queries, and the RAG pipeline's
-- SQL retrieval path (Phase 4).
--
-- Views are pre-aggregated and denormalized for query performance.
-- All views respect row-level security policies applied via Unity Catalog
-- (Databricks) or PostgreSQL RLS policies (Docker deployment).
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS gold;

-- ---------------------------------------------------------------------------
-- Grant Performance
-- Combines grant awards, disbursements, and milestone data
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold.grant_performance AS
SELECT
    g.grant_id,
    g.grant_number,
    g.program_area,
    g.grant_type,
    g.award_amount,
    g.award_date,
    g.grant_period_start,
    g.grant_period_end,
    g.status,
    o.canonical_name                                    AS organization_name,
    o.city,
    o.census_tract,
    o.org_type,
    -- Disbursement aggregates
    COALESCE(d.total_disbursed, 0)                      AS total_disbursed,
    g.award_amount - COALESCE(d.total_disbursed, 0)     AS remaining_balance,
    ROUND(
        COALESCE(d.total_disbursed, 0) / NULLIF(g.award_amount, 0) * 100, 1
    )                                                   AS pct_disbursed,
    d.disbursement_count,
    d.last_disbursement_date,
    -- Time calculations
    EXTRACT(YEAR FROM g.award_date)                     AS award_year,
    EXTRACT(YEAR FROM g.grant_period_end)               AS close_year,
    CASE
        WHEN g.grant_period_end < CURRENT_DATE THEN 'closed'
        WHEN g.grant_period_start > CURRENT_DATE THEN 'not_started'
        ELSE 'active'
    END                                                 AS period_status
FROM silver.grants_cleaned g
LEFT JOIN silver.organizations_cleaned o
    ON g.organization_id = o.organization_id
LEFT JOIN (
    SELECT
        grant_id,
        SUM(amount)         AS total_disbursed,
        COUNT(*)            AS disbursement_count,
        MAX(disbursement_date) AS last_disbursement_date
    FROM silver.disbursements_cleaned
    GROUP BY grant_id
) d ON g.grant_id = d.grant_id;

-- ---------------------------------------------------------------------------
-- Portfolio Summary
-- Aggregated by program area, year, and geography for trend analysis
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold.portfolio_summary AS
SELECT
    g.program_area,
    EXTRACT(YEAR FROM g.award_date)::INT                AS award_year,
    o.city,
    COUNT(DISTINCT g.grant_id)                          AS grant_count,
    SUM(g.award_amount)                                 AS total_awarded,
    AVG(g.award_amount)                                 AS avg_grant_size,
    MIN(g.award_amount)                                 AS min_grant_size,
    MAX(g.award_amount)                                 AS max_grant_size,
    COUNT(DISTINCT g.organization_id)                   AS unique_grantees,
    SUM(COALESCE(d.total_disbursed, 0))                 AS total_disbursed,
    ROUND(
        SUM(COALESCE(d.total_disbursed, 0)) /
        NULLIF(SUM(g.award_amount), 0) * 100, 1
    )                                                   AS portfolio_pct_disbursed
FROM silver.grants_cleaned g
LEFT JOIN silver.organizations_cleaned o
    ON g.organization_id = o.organization_id
LEFT JOIN (
    SELECT grant_id, SUM(amount) AS total_disbursed
    FROM silver.disbursements_cleaned
    GROUP BY grant_id
) d ON g.grant_id = d.grant_id
GROUP BY g.program_area, EXTRACT(YEAR FROM g.award_date), o.city;

-- ---------------------------------------------------------------------------
-- Grantee Profile
-- Longitudinal view of each organization's funding history
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold.grantee_profile AS
SELECT
    o.organization_id,
    o.canonical_name,
    o.org_type,
    o.city,
    o.census_tract,
    o.year_established,
    COUNT(DISTINCT g.grant_id)                          AS total_grants_received,
    SUM(g.award_amount)                                 AS total_awarded_lifetime,
    MIN(g.award_date)                                   AS first_grant_date,
    MAX(g.award_date)                                   AS most_recent_grant_date,
    CURRENT_DATE - MAX(g.award_date)                    AS days_since_last_grant,
    ARRAY_AGG(DISTINCT g.program_area)                  AS program_areas_funded,
    AVG(g.award_amount)                                 AS avg_grant_size
FROM silver.organizations_cleaned o
LEFT JOIN silver.grants_cleaned g
    ON o.organization_id = g.organization_id
GROUP BY o.organization_id, o.canonical_name, o.org_type, o.city,
         o.census_tract, o.year_established;

-- ---------------------------------------------------------------------------
-- Semantic Layer
-- Pre-computed metrics specifically designed for RAG SQL retrieval.
-- These answer the most common strategic questions without requiring
-- complex JOINs at query time, reducing RAG pipeline latency.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW gold.semantic_layer AS
SELECT
    g.program_area,
    EXTRACT(YEAR FROM g.award_date)::INT                AS year,
    g.status,
    o.city,
    COUNT(DISTINCT g.grant_id)                          AS grants,
    COUNT(DISTINCT g.organization_id)                   AS organizations,
    SUM(g.award_amount)                                 AS total_committed,
    SUM(COALESCE(d.total_disbursed, 0))                 AS total_disbursed,
    ROUND(AVG(g.award_amount), 0)                       AS avg_grant,
    -- Geographic enrichment from external data
    AVG(e.indicator_value)                              AS avg_area_median_income
FROM silver.grants_cleaned g
LEFT JOIN silver.organizations_cleaned o
    ON g.organization_id = o.organization_id
LEFT JOIN (
    SELECT grant_id, SUM(amount) AS total_disbursed
    FROM silver.disbursements_cleaned
    GROUP BY grant_id
) d ON g.grant_id = d.grant_id
LEFT JOIN silver.external_enriched e
    ON o.census_tract = e.geography_id
    AND e.dataset_name = 'census_acs'
    AND e.indicator_name = 'median_household_income'
GROUP BY g.program_area, EXTRACT(YEAR FROM g.award_date), g.status, o.city;

-- ---------------------------------------------------------------------------
-- Graph: Node and Edge Tables (used by knowledge_graph.py)
-- ---------------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS graph;

CREATE TABLE IF NOT EXISTS graph.graph_nodes (
    node_id         VARCHAR(128)    PRIMARY KEY,
    node_type       VARCHAR(64)     NOT NULL,
    label           VARCHAR(512)    NOT NULL,
    properties      JSONB,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_nodes_type ON graph.graph_nodes (node_type);

CREATE TABLE IF NOT EXISTS graph.graph_edges (
    edge_id         VARCHAR(256)    PRIMARY KEY,
    source_node_id  VARCHAR(128)    NOT NULL REFERENCES graph.graph_nodes(node_id),
    target_node_id  VARCHAR(128)    NOT NULL REFERENCES graph.graph_nodes(node_id),
    edge_type       VARCHAR(64)     NOT NULL,
    weight          NUMERIC(5, 4)   NOT NULL DEFAULT 1.0,
    properties      JSONB,
    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_edges_source ON graph.graph_edges (source_node_id);
CREATE INDEX IF NOT EXISTS idx_edges_target ON graph.graph_edges (target_node_id);
CREATE INDEX IF NOT EXISTS idx_edges_type   ON graph.graph_edges (edge_type);
