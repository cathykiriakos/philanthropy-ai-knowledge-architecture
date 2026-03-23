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
-- External / Enrichment Data (Census, Chicago Open Data)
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
