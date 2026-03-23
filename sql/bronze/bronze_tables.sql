-- =============================================================================
-- Bronze Layer: Raw Ingestion Tables
-- =============================================================================
-- Append-only. Records are NEVER modified after write.
-- All records carry ingestion metadata (_ingested_at, _source_system, _batch_id).
--
-- Databricks (Unity Catalog): Replace CREATE TABLE with
--   CREATE TABLE IF NOT EXISTS <catalog>.bronze.<table_name>
--   USING DELTA TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
--
-- PostgreSQL (Docker): Use as-is with schema prefix 'bronze.'
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS bronze;

-- ---------------------------------------------------------------------------
-- Grants (raw from Fluxx / Salesforce NPSP / Submittable)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.grants_raw (
    _row_id         BIGSERIAL PRIMARY KEY,
    source_system   VARCHAR(64)   NOT NULL,           -- 'fluxx' | 'salesforce_npsp' | 'csv'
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
-- External / Public Data (Census ACS, Chicago Open Data, HMDA)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.external_raw (
    _row_id         BIGSERIAL PRIMARY KEY,
    source_system   VARCHAR(64)   NOT NULL,            -- 'census_acs' | 'chicago_data_portal' | 'hmda'
    dataset_name    VARCHAR(255)  NOT NULL,
    record_type     VARCHAR(64)   NOT NULL,
    payload         JSONB         NOT NULL,
    content_hash    VARCHAR(64)   NOT NULL,
    batch_id        VARCHAR(128)  NOT NULL,
    _ingested_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- Unstructured Documents (Bronze — raw text before chunking)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bronze.documents_raw (
    doc_id          VARCHAR(64)   PRIMARY KEY,
    title           VARCHAR(512),
    raw_text        TEXT          NOT NULL,
    doc_type        VARCHAR(64)   NOT NULL,            -- 'progress_report' | 'transcript' | 'research' | 'field_notes'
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
