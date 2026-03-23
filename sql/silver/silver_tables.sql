-- =============================================================================
-- Silver Layer: Cleaned, Validated, and Enriched Tables
-- =============================================================================
-- Populated by ELT transformations from Bronze.
-- Applies: deduplication, null resolution, type casting, canonical name
-- normalization, and data quality rule enforcement.
--
-- Note on PII: Silver tables for grantee contact data carry masked values
-- for fields flagged by the PII detection pipeline (see governance layer).
-- Raw PII values are never promoted from Bronze to Silver without masking.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS silver;

-- ---------------------------------------------------------------------------
-- Grants (cleaned)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS silver.grants_cleaned (
    grant_id            VARCHAR(128)    PRIMARY KEY,
    grant_number        VARCHAR(64),                   -- Foundation's internal grant number
    organization_id     VARCHAR(128)    NOT NULL,
    program_area        VARCHAR(128)    NOT NULL,
    grant_type          VARCHAR(64),                   -- 'general_operating' | 'project' | 'capacity_building'
    award_amount        NUMERIC(12, 2)  NOT NULL,
    award_date          DATE            NOT NULL,
    grant_period_start  DATE,
    grant_period_end    DATE,
    status              VARCHAR(32)     NOT NULL,       -- 'active' | 'closed' | 'pending'
    description         TEXT,
    notes               TEXT,
    -- Data quality metadata
    dq_score            NUMERIC(3, 2),                 -- 0.00–1.00 data quality score
    dq_flags            JSONB,                         -- Array of DQ issue codes
    _source_batch_id    VARCHAR(128),
    _created_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    _updated_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_grants_org    ON silver.grants_cleaned (organization_id);
CREATE INDEX IF NOT EXISTS idx_grants_area   ON silver.grants_cleaned (program_area);
CREATE INDEX IF NOT EXISTS idx_grants_status ON silver.grants_cleaned (status);
CREATE INDEX IF NOT EXISTS idx_grants_award  ON silver.grants_cleaned (award_date);

-- ---------------------------------------------------------------------------
-- Organizations (canonical, geocoded)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS silver.organizations_cleaned (
    organization_id     VARCHAR(128)    PRIMARY KEY,
    canonical_name      VARCHAR(512)    NOT NULL,      -- Normalized name (deduped)
    ein                 VARCHAR(32),                   -- Masked per PII policy (HASH)
    org_type            VARCHAR(64),
    primary_contact     VARCHAR(255),                  -- Masked per PII policy (REDACT if individual)
    email               VARCHAR(255),                  -- Masked per PII policy (TOKENIZE)
    phone               VARCHAR(32),                   -- Masked per PII policy (REDACT)
    address_line1       VARCHAR(512),                  -- Masked: generalized to census tract
    city                VARCHAR(128),
    state               VARCHAR(2)      DEFAULT 'IL',
    zip_code            VARCHAR(10),
    census_tract        VARCHAR(32),                   -- Geocoded from address
    latitude            NUMERIC(10, 7),
    longitude           NUMERIC(10, 7),
    year_established    INT,
    annual_budget       NUMERIC(12, 2),
    -- Data quality metadata
    dq_score            NUMERIC(3, 2),
    _source_batch_id    VARCHAR(128),
    _created_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    _updated_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- Disbursements (matched to grants, validated amounts)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS silver.disbursements_cleaned (
    disbursement_id     VARCHAR(128)    PRIMARY KEY,
    grant_id            VARCHAR(128)    NOT NULL REFERENCES silver.grants_cleaned(grant_id),
    organization_id     VARCHAR(128)    NOT NULL,
    disbursement_date   DATE            NOT NULL,
    amount              NUMERIC(12, 2)  NOT NULL,
    payment_method      VARCHAR(64),
    check_number        VARCHAR(64),
    fiscal_year         INT,
    fiscal_quarter      INT,
    notes               TEXT,
    _source_batch_id    VARCHAR(128),
    _created_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_disb_grant ON silver.disbursements_cleaned (grant_id);
CREATE INDEX IF NOT EXISTS idx_disb_date  ON silver.disbursements_cleaned (disbursement_date);
CREATE INDEX IF NOT EXISTS idx_disb_fy    ON silver.disbursements_cleaned (fiscal_year, fiscal_quarter);

-- ---------------------------------------------------------------------------
-- Veteran Unified Record
-- Probabilistically matched individuals across veteran-space grantees.
-- Enables cross-provider service coordination analysis without a shared
-- identifier in source systems. Veteran_unified_id is assigned by the
-- matching model and is internal to the platform (not shared externally).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS silver.veteran_unified (
    veteran_unified_id  VARCHAR(128)    PRIMARY KEY,   -- Platform-assigned UUID
    match_confidence    NUMERIC(4, 3)   NOT NULL,      -- 0.000–1.000 from probabilistic match
    match_method        VARCHAR(64),                   -- 'deterministic' | 'probabilistic'
    source_org_ids      JSONB           NOT NULL,      -- Array of grantee org IDs where this individual appears
    source_grant_ids    JSONB           NOT NULL,      -- Array of grant IDs under which services were delivered
    service_types       JSONB,                         -- Array of service categories received: 'housing' | 'legal_aid' | 'benefits' | 'education'
    first_service_date  DATE,
    last_service_date   DATE,
    community_area      VARCHAR(128),                  -- Chicago community area (from service records)
    census_tract        VARCHAR(32),
    -- All personal identifiers are hashed per PII policy
    name_hash           VARCHAR(64),                   -- SHA-256 of normalized name
    dob_hash            VARCHAR(64),                   -- SHA-256 of date of birth
    _created_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    _updated_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_veteran_community ON silver.veteran_unified (community_area);
CREATE INDEX IF NOT EXISTS idx_veteran_match     ON silver.veteran_unified (match_confidence);

-- ---------------------------------------------------------------------------
-- IDES Workforce Outcomes (cleaned)
-- Post-program employment outcomes from IDES wage records,
-- linked to workforce training grantee program cohorts.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS silver.workforce_outcomes_ides (
    outcome_id          VARCHAR(128)    PRIMARY KEY,
    program_completion_id VARCHAR(128)  NOT NULL,      -- Anonymized individual (from grantee)
    grantee_org_id      VARCHAR(128)    NOT NULL,
    grant_id            VARCHAR(128),                  -- Linked grant if determinable
    program_name        VARCHAR(255),
    program_completion_date DATE        NOT NULL,
    measurement_quarter VARCHAR(8)      NOT NULL,      -- '2024-Q3'
    months_post_completion INT,                        -- 3 | 6 | 12 | 24
    is_employed         BOOLEAN,
    employer_naics_code VARCHAR(8),
    employer_sector     VARCHAR(128),                  -- Mapped from NAICS
    employer_size_band  VARCHAR(32),
    wage_annualized     NUMERIC(12, 2),
    wage_percentile     NUMERIC(5, 2),
    -- Data quality
    dq_score            NUMERIC(3, 2),
    _source_batch_id    VARCHAR(128),
    _created_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ides_grantee_org  ON silver.workforce_outcomes_ides (grantee_org_id);
CREATE INDEX IF NOT EXISTS idx_ides_grant_id     ON silver.workforce_outcomes_ides (grant_id);
CREATE INDEX IF NOT EXISTS idx_ides_months_post  ON silver.workforce_outcomes_ides (months_post_completion);

-- ---------------------------------------------------------------------------
-- External / Enrichment Data (Census ACS, SVI, LISC, Chicago Open Data)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS silver.external_enriched (
    record_id           VARCHAR(128)    PRIMARY KEY,
    dataset_name        VARCHAR(255)    NOT NULL,
    geography_level     VARCHAR(32),                   -- 'census_tract' | 'zip_code' | 'community_area'
    geography_id        VARCHAR(64),
    indicator_name      VARCHAR(255)    NOT NULL,
    indicator_value     NUMERIC,
    indicator_unit      VARCHAR(64),
    reference_year      INT,
    source_url          VARCHAR(1024),
    _ingested_at        TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- PII Detection Results (audit trail)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS silver.pii_detection_results (
    detection_id        BIGSERIAL       PRIMARY KEY,
    table_name          VARCHAR(128)    NOT NULL,
    record_id           VARCHAR(128),
    field_name          VARCHAR(128)    NOT NULL,
    pii_type            VARCHAR(64)     NOT NULL,
    masking_strategy    VARCHAR(32)     NOT NULL,
    confidence          NUMERIC(3, 2)   NOT NULL,
    detected_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    reviewed_by         VARCHAR(128),
    review_status       VARCHAR(32)     DEFAULT 'pending'  -- 'pending' | 'confirmed' | 'false_positive'
);

CREATE INDEX IF NOT EXISTS idx_pii_table ON silver.pii_detection_results (table_name);
CREATE INDEX IF NOT EXISTS idx_pii_type  ON silver.pii_detection_results (pii_type);
