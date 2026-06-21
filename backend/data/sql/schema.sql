-- Praharī PostgreSQL schema (PostGIS + TimescaleDB + pgvector via timescaledb-ha image).
-- Mounted as docker-entrypoint-initdb.d/01-schema.sql — runs once on first boot.
-- All tables are optional behind PRAHARI_ENABLE_DB; contest mode never touches them.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS postgis;

-- ---------------------------------------------------------------------------
-- audit_log — append-only hash chain (tamper-evident)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_log (
    seq        BIGINT PRIMARY KEY,
    ts         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    action     TEXT NOT NULL,
    payload    JSONB NOT NULL DEFAULT '{}'::jsonb,
    prev_hash  CHAR(64) NOT NULL,
    hash       CHAR(64) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_log_ts ON audit_log (ts DESC);
CREATE INDEX IF NOT EXISTS idx_audit_log_action ON audit_log (action);

-- ---------------------------------------------------------------------------
-- deployments — HITL-published unit placements
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS deployments (
    id         TEXT PRIMARY KEY,
    ts         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    date       DATE NOT NULL,
    shift      SMALLINT NOT NULL,
    placement  JSONB NOT NULL DEFAULT '{}'::jsonb,
    units      INTEGER NOT NULL DEFAULT 0,
    note       TEXT,
    status     TEXT NOT NULL DEFAULT 'published'
);

CREATE INDEX IF NOT EXISTS idx_deployments_date_shift ON deployments (date, shift);

-- ---------------------------------------------------------------------------
-- voice_log — Sarvam STT/TTS audit trail (no raw audio; metadata only)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS voice_log (
    id         BIGSERIAL PRIMARY KEY,
    ts         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    direction  TEXT NOT NULL CHECK (direction IN ('stt', 'tts')),
    language   TEXT,
    duration_ms INTEGER,
    transcript TEXT,
    meta       JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_voice_log_ts ON voice_log (ts DESC);

-- ---------------------------------------------------------------------------
-- sop_chunks — RAG playbook chunks (pgvector placeholder)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sop_chunks (
    id         BIGSERIAL PRIMARY KEY,
    doc_id     TEXT NOT NULL,
    chunk_idx  INTEGER NOT NULL,
    title      TEXT,
    body       TEXT NOT NULL,
    embedding  vector(1536),          -- placeholder dim; swap model/dim in prod
    metadata   JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (doc_id, chunk_idx)
);

CREATE INDEX IF NOT EXISTS idx_sop_chunks_doc ON sop_chunks (doc_id);
-- CREATE INDEX IF NOT EXISTS idx_sop_chunks_embedding ON sop_chunks
--     USING hnsw (embedding vector_cosine_ops);  -- enable after seeding

-- ---------------------------------------------------------------------------
-- alert_settings — per-corridor / global alert thresholds
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alert_settings (
    id              SERIAL PRIMARY KEY,
    scope           TEXT NOT NULL DEFAULT 'global' CHECK (scope IN ('global', 'corridor', 'zone')),
    corridor_id     INTEGER,
    tier            TEXT NOT NULL DEFAULT 'watch',
    lambda_threshold DOUBLE PRECISION,
    cooldown_min    INTEGER NOT NULL DEFAULT 10,
    enabled         BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    meta            JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_alert_settings_scope
    ON alert_settings (scope, COALESCE(corridor_id, -1), tier);

INSERT INTO alert_settings (scope, tier, lambda_threshold, cooldown_min, enabled)
VALUES ('global', 'watch', 0.35, 10, TRUE),
       ('global', 'alert', 0.55, 10, TRUE),
       ('global', 'critical', 0.75, 5, TRUE)
ON CONFLICT DO NOTHING;