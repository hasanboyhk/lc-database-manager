-- 004_create_payments.sql
-- To'lovlar (payments) jadvali (PostgreSQL)
-- Composite FK (markaz_id, student_id) -> students(markaz_id, id) yordamida
-- ma'lumotlar bazasi darajasida boshqa markaz o'quvchisiga to'lov yozish taqiqlanadi.

BEGIN;

CREATE TABLE IF NOT EXISTS payments (
    id BIGSERIAL PRIMARY KEY,
    markaz_id BIGINT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    student_id BIGINT NOT NULL,
    amount NUMERIC(12, 2) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'UZS',
    paid_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    status VARCHAR(20) NOT NULL DEFAULT 'paid',
    note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_payments_amount_positive
        CHECK (amount > 0),
    CONSTRAINT chk_payments_currency_format
        CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT chk_payments_status
        CHECK (status IN ('paid', 'pending', 'cancelled')),
    CONSTRAINT fk_payments_student
        FOREIGN KEY (markaz_id, student_id)
        REFERENCES students (markaz_id, id)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_payments_markaz_id
    ON payments (markaz_id);
CREATE INDEX IF NOT EXISTS idx_payments_markaz_student
    ON payments (markaz_id, student_id);
CREATE INDEX IF NOT EXISTS idx_payments_markaz_status
    ON payments (markaz_id, status);

COMMIT;
