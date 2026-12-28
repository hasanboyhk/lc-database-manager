-- 001_create_tenants_and_users.sql
-- Faqat tenants va users jadvallari (PostgreSQL)
-- Har bir tegishli jadvalda markaz_id ustuni majburiy.

BEGIN;

CREATE TABLE IF NOT EXISTS tenants (
    id BIGSERIAL PRIMARY KEY,
    slug VARCHAR(63) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_tenants_slug_format
        CHECK (slug ~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')
);

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    markaz_id BIGINT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    username VARCHAR(100) NOT NULL,
    email VARCHAR(255),
    password_hash TEXT NOT NULL,
    role VARCHAR(32) NOT NULL DEFAULT 'markaz_admin',
    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_users_role
        CHECK (role IN ('superadmin', 'markaz_admin', 'oqituvchi', 'oquvchi')),
    CONSTRAINT chk_users_failed_attempts_non_negative
        CHECK (failed_login_attempts >= 0),
    CONSTRAINT uq_users_markaz_username
        UNIQUE (markaz_id, username)
);

CREATE INDEX IF NOT EXISTS idx_users_markaz_id ON users (markaz_id);

COMMIT;
