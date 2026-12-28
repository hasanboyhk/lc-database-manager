-- 003_create_groups.sql
-- Guruhlar (groups) va guruh-o'quvchi bog'lovchi (group_students) jadvallari (PostgreSQL)
-- Composite UNIQUE (markaz_id, id) va composite FOREIGN KEY yordamida
-- ma'lumotlar bazasi darajasida tenantlararo bog'lanish qat'iy taqiqlanadi.

BEGIN;

-- students jadvalida composite FK uchun (markaz_id, id) unique cheklovini idempotent qo'shish
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_students_markaz_id_id'
    ) THEN
        ALTER TABLE students
            ADD CONSTRAINT uq_students_markaz_id_id UNIQUE (markaz_id, id);
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS groups (
    id BIGSERIAL PRIMARY KEY,
    markaz_id BIGINT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    name VARCHAR(120) NOT NULL,
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_groups_name_not_empty
        CHECK (length(btrim(name)) >= 1),
    CONSTRAINT uq_groups_markaz_id_id
        UNIQUE (markaz_id, id)
);

CREATE INDEX IF NOT EXISTS idx_groups_markaz_id ON groups (markaz_id);
CREATE INDEX IF NOT EXISTS idx_groups_markaz_active ON groups (markaz_id, is_active);

CREATE TABLE IF NOT EXISTS group_students (
    markaz_id BIGINT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    group_id BIGINT NOT NULL,
    student_id BIGINT NOT NULL,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_group_students
        PRIMARY KEY (markaz_id, group_id, student_id),
    CONSTRAINT fk_group_students_group
        FOREIGN KEY (markaz_id, group_id)
        REFERENCES groups (markaz_id, id)
        ON DELETE CASCADE,
    CONSTRAINT fk_group_students_student
        FOREIGN KEY (markaz_id, student_id)
        REFERENCES students (markaz_id, id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_group_students_markaz_group
    ON group_students (markaz_id, group_id);
CREATE INDEX IF NOT EXISTS idx_group_students_markaz_student
    ON group_students (markaz_id, student_id);

COMMIT;
