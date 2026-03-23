-- =============================================================================
-- Bronze Layer: Raw Ingestion Tables
-- =============================================================================
-- Append-only. Records are NEVER modified after write.
-- All records carry ingestion metadata (_ingested_at, _source_system, _batch_id).
--
-- Target: Snowflake (RLD production). Schema prefix: BRONZE.
-- Fivetran writes grants management, CRM, and financial tables automatically.
-- Notion, IDES, and public data sources are written by custom ingestion scripts.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS bronze;

-- ---------------------------------------------------------------------------
-- Grants (raw — written by Fivetran from grants management system)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.grants_raw (
    _row_id         BIGSERIAL PRIMARY KEY,
    source_system   VARCHAR(64)   NOT NULL,           -- 'grants_management_db' | 'csv'
    source_id       VARCHAR(255)  NOT NULL,            -- Primary key in source system
    record_type     VARCHAR(64)   NOT NULL DEFAULT 'grant',
    payload         JSONB         NOT NULL,            -- Full raw record, never modified
    content_hash    VARCHAR(64)   NOT NULL,            -- SHA-256 of payload for dedup
    batch_id        VARCHAR(128)  NOT NULL,
    _ingested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    UNIQUE (source_system, source_id, content_hash)   -- Dedup: same record, same content
);

CREATE INDEX IF NOT EXISTS idx_grants_raw_source ON bronze.grants_raw (source_system, source_id);
CREATE INDEX IF NOT EXISTS idx_grants_raw_ingested ON bronze.grants_raw (_ingested_at);

-- ---------------------------------------------------------------------------
-- Organizations / Grantees (raw)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.organizations_raw (
    _row_id         BIGSERIAL PRIMARY KEY,
    source_system   VARCHAR(64)   NOT NULL,
    source_id       VARCHAR(255)  NOT NULL,
    record_type     VARCHAR(64)   NOT NULL DEFAULT 'organization',
    payload         JSONB         NOT NULL,
    content_hash    VARCHAR(64)   NOT NULL,
    batch_id        VARCHAR(128)  NOT NULL,
    _ingested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    UNIQUE (source_system, source_id, content_hash)
);

-- ---------------------------------------------------------------------------
-- Disbursements / Payments (raw from financial system)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.disbursements_raw (
    _row_id         BIGSERIAL PRIMARY KEY,
    source_system   VARCHAR(64)   NOT NULL,
    source_id       VARCHAR(255)  NOT NULL,
    record_type     VARCHAR(64)   NOT NULL DEFAULT 'disbursement',
    payload         JSONB         NOT NULL,
    content_hash    VARCHAR(64)   NOT NULL,
    batch_id        VARCHAR(128)  NOT NULL,
    _ingested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    UNIQUE (source_system, source_id, content_hash)
);

-- ---------------------------------------------------------------------------
-- External / Public Data (Census ACS, SVI, LISC, Chicago Open Data)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.external_raw (
    _row_id         BIGSERIAL PRIMARY KEY,
    source_system   VARCHAR(64)   NOT NULL,            -- 'census_acs' | 'social_vulnerability_index' | 'lisc' | 'chicago_data_portal'
    dataset_name    VARCHAR(255)  NOT NULL,
    record_type     VARCHAR(64)   NOT NULL,
    payload         JSONB         NOT NULL,
    content_hash    VARCHAR(64)   NOT NULL,
    batch_id        VARCHAR(128)  NOT NULL,
    _ingested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- Notion Raw (meeting notes, grantee discussions, peer funder notes)
-- Written by Notion API connector on scheduled sync
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.notion_raw (
    _row_id         BIGSERIAL PRIMARY KEY,
    notion_page_id  VARCHAR(128)  NOT NULL,
    database_id     VARCHAR(128)  NOT NULL,            -- Which Notion database
    notion_type     VARCHAR(64)   NOT NULL,            -- 'meeting_note' | 'grantee_discussion' | 'funder_note'
    page_title      VARCHAR(512),
    page_body_text  TEXT          NOT NULL,            -- Extracted plain text of page content
    page_properties JSONB,                             -- All Notion page properties (tags, dates, program pillar, etc.)
    program_pillar  VARCHAR(64),                       -- Extracted from page properties: 'strong_families' | 'veterans' | 'entrepreneurship' | 'cross_cutting'
    meeting_date    DATE,
    last_edited_at  TIMESTAMPTZ,
    content_hash    VARCHAR(64)   NOT NULL,
    batch_id        VARCHAR(128)  NOT NULL,
    _ingested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    UNIQUE (notion_page_id, content_hash)              -- Dedup: same page, same content
);

CREATE INDEX IF NOT EXISTS idx_notion_raw_type    ON bronze.notion_raw (notion_type);
CREATE INDEX IF NOT EXISTS idx_notion_raw_pillar  ON bronze.notion_raw (program_pillar);
CREATE INDEX IF NOT EXISTS idx_notion_raw_date    ON bronze.notion_raw (meeting_date);

-- ---------------------------------------------------------------------------
-- IDES Wage Records (Illinois Dept. of Employment Security)
-- Written from encrypted flat-file extracts under data sharing agreement
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.ides_wage_raw (
    _row_id             BIGSERIAL PRIMARY KEY,
    program_completion_id VARCHAR(128) NOT NULL,       -- Anonymized individual identifier (from grantee)
    grantee_org_id      VARCHAR(128),                  -- Which workforce training grantee
    program_name        VARCHAR(255),
    program_completion_date DATE,
    measurement_quarter VARCHAR(8),                    -- e.g., '2024-Q3'
    is_employed         BOOLEAN,
    employer_naics_code VARCHAR(8),
    employer_size_band  VARCHAR(32),                   -- '1-9' | '10-49' | '50-249' | '250+'
    wage_annualized     NUMERIC(12, 2),
    wage_percentile     NUMERIC(5, 2),
    content_hash        VARCHAR(64)   NOT NULL,
    batch_id            VARCHAR(128)  NOT NULL,
    _ingested_at        TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ides_completion_id ON bronze.ides_wage_raw (program_completion_id);
CREATE INDEX IF NOT EXISTS idx_ides_grantee       ON bronze.ides_wage_raw (grantee_org_id);
CREATE INDEX IF NOT EXISTS idx_ides_quarter       ON bronze.ides_wage_raw (measurement_quarter);

-- ---------------------------------------------------------------------------
-- Unstructured Documents (Bronze — raw text before chunking)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.documents_raw (
    doc_id          VARCHAR(64)   PRIMARY KEY,
    title           VARCHAR(512),
    raw_text        TEXT          NOT NULL,
    doc_type        VARCHAR(64)   NOT NULL,            -- 'progress_report' | 'transcript' | 'grant_narrative' | 'research' | 'field_notes' | 'notion_meeting_note' | 'notion_grantee_discussion' | 'notion_funder_note'
    source_system   VARCHAR(64)   NOT NULL,
    source_path     VARCHAR(1024),
    grant_id        VARCHAR(128),                      -- Inferred from filename or metadata
    author          VARCHAR(255),
    created_date    DATE,
    content_hash    VARCHAR(64)   NOT NULL,
    _ingested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_raw_grant ON bronze.documents_raw (grant_id);
CREATE INDEX IF NOT EXISTS idx_documents_raw_type  ON bronze.documents_raw (doc_type);

-- ---------------------------------------------------------------------------
-- Document Chunks (Bronze — pre-embedding)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.document_chunks (
    chunk_id        VARCHAR(64)   PRIMARY KEY,
    doc_id          VARCHAR(64)   NOT NULL REFERENCES bronze.documents_raw(doc_id),
    chunk_index     INT           NOT NULL,
    chunk_text      TEXT          NOT NULL,
    token_count     INT,
    doc_type        VARCHAR(64),
    grant_id        VARCHAR(128),
    metadata        JSONB,
    embedding_id    VARCHAR(128),                      -- Set after Phase 2 vectorization
    _created_at     TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chunks_doc_id    ON bronze.document_chunks (doc_id);
CREATE INDEX IF NOT EXISTS idx_chunks_grant_id  ON bronze.document_chunks (grant_id);
CREATE INDEX IF NOT EXISTS idx_chunks_unembedded ON bronze.document_chunks (embedding_id)
    WHERE embedding_id IS NULL;                        -- Efficient unembedded chunk lookup
