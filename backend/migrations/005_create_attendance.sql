-- 005_create_attendance.sql
-- Davomat (attendance) jadvali (PostgreSQL)
-- Composite FK lar yordamida:
--   1) (markaz_id, group_id) -> groups(markaz_id, id)
--   2) (markaz_id, student_id) -> students(markaz_id, id)
--   3) (markaz_id, group_id, student_id) -> group_students(markaz_id, group_id, student_id)
-- DB darajasida boshqa markaz ma'lumoti va guruhga a'zo bo'lmagan o'quvchi taqiqlanadi.

BEGIN;

CREATE TABLE IF NOT EXISTS attendance (
    id BIGSERIAL PRIMARY KEY,
    markaz_id BIGINT NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
    group_id BIGINT NOT NULL,
    student_id BIGINT NOT NULL,
    attendance_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL,
    note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_attendance_status
        CHECK (status IN ('present', 'absent', 'late', 'excused')),
    CONSTRAINT fk_attendance_group
        FOREIGN KEY (markaz_id, group_id)
        REFERENCES groups (markaz_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_attendance_student
        FOREIGN KEY (markaz_id, student_id)
        REFERENCES students (markaz_id, id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_attendance_group_student
        FOREIGN KEY (markaz_id, group_id, student_id)
        REFERENCES group_students (markaz_id, group_id, student_id)
        ON DELETE RESTRICT,
    CONSTRAINT uq_attendance_markaz_group_student_date
        UNIQUE (markaz_id, group_id, student_id, attendance_date)
);

CREATE INDEX IF NOT EXISTS idx_attendance_markaz_id
    ON attendance (markaz_id);
CREATE INDEX IF NOT EXISTS idx_attendance_markaz_group_date
    ON attendance (markaz_id, group_id, attendance_date);
CREATE INDEX IF NOT EXISTS idx_attendance_markaz_student
    ON attendance (markaz_id, student_id);

COMMIT;
