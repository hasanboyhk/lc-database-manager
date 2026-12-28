-- 006_create_audit_logs.sql
-- Audit jurnali (audit_logs) jadvali (PostgreSQL)
-- Superadmin va muhim tizim harakatlari append-only tarzda qayd etiladi.
-- Oddiy API orqali o'zgartirish yoki o'chirish mumkin emas.

BEGIN;

CREATE TABLE IF NOT EXISTS audit_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_user_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    actor_role VARCHAR(32) NOT NULL,
    markaz_id BIGINT REFERENCES tenants(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(64) NOT NULL,
    resource_id VARCHAR(64),
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_audit_logs_actor_role
        CHECK (actor_role IN ('superadmin', 'markaz_admin', 'oqituvchi', 'oquvchi'))
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_markaz_id
    ON audit_logs (markaz_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_actor_user_id
    ON audit_logs (actor_user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at
    ON audit_logs (created_at DESC);

-- Audit yozuvlari append-only bo'lishi kerak: UPDATE/DELETE taqiqlanadi.
CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs jadvalidagi yozuvlarni o''zgartirish yoki o''chirish taqiqlanadi';
END;
$$;

DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;
CREATE TRIGGER trg_audit_logs_immutable
BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW
EXECUTE FUNCTION prevent_audit_log_mutation();

COMMIT;
