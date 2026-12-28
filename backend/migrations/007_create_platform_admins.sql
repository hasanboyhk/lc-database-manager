-- 007_create_platform_admins.sql
-- Platform superadminlari tenant users jadvalidan alohida saqlanadi.

BEGIN;

CREATE TABLE IF NOT EXISTS platform_admins (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    email VARCHAR(255),
    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_platform_admins_failed_attempts_non_negative
        CHECK (failed_login_attempts >= 0)
);

-- audit_logs actor_user_id oldingi tenant users FK'siga bog'langan edi.
-- Platform admin ID'si alohida jadvaldan keladi; audit yozuvi baribir actor_role
-- va actor_user_id bilan kimligini qayd etadi.
ALTER TABLE audit_logs
    DROP CONSTRAINT IF EXISTS audit_logs_actor_user_id_fkey;

COMMIT;
