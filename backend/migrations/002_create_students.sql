-- 002_create_students.sql
-- O'quvchilar (students) jadvali (PostgreSQL)
-- Har bir tenant so'rovida markaz_id ustuni bo'yicha filtrlash majburiy.

BEGIN;

CREATE TABLE IF NOT EXISTS students (
    id BIGSERIAL PRIMARY KEY,
    markaz_id BIGINT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_students_first_name_not_empty
        CHECK (length(btrim(first_name)) >= 1),
    CONSTRAINT chk_students_last_name_not_empty
        CHECK (length(btrim(last_name)) >= 1),
    CONSTRAINT chk_students_phone_format
        CHECK (phone ~ '^\+?[0-9]{7,15}$')
);

CREATE INDEX IF NOT EXISTS idx_students_markaz_id ON students (markaz_id);
CREATE INDEX IF NOT EXISTS idx_students_markaz_active ON students (markaz_id, is_active);

COMMIT;
