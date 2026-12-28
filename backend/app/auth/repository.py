from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from .models import PlatformAdmin, Role, User, UserAlreadyExistsError


class UserRepository(Protocol):
    """All tenant-owned user operations MUST require markaz_id."""

    def create_user(
        self,
        *,
        markaz_id: int,
        username: str,
        password_hash: str,
        role: Role,
        email: str | None = None,
    ) -> User:
        ...

    def get_user_by_username(self, *, markaz_id: int, username: str) -> User | None:
        ...

    def get_user_by_id(self, *, markaz_id: int, user_id: int) -> User | None:
        ...

    def list_users(self, *, markaz_id: int) -> list[User]:
        ...

    def record_failed_login(
        self,
        *,
        markaz_id: int,
        user_id: int,
        max_attempts: int,
        locked_until: datetime | None,
    ) -> User | None:
        ...

    def reset_failed_logins(self, *, markaz_id: int, user_id: int) -> None:
        ...


class PlatformAdminRepository(Protocol):
    def count_platform_admins(self) -> int: ...

    def create_platform_admin(
        self, *, username: str, password_hash: str, email: str | None = None
    ) -> PlatformAdmin: ...

    def get_platform_admin(self, *, username: str) -> PlatformAdmin | None: ...

    def record_failed_platform_login(
        self, *, admin_id: int, max_attempts: int, locked_until: datetime
    ) -> PlatformAdmin | None: ...

    def reset_failed_platform_logins(self, *, admin_id: int) -> None: ...


class PostgresUserRepository:
    """Parameterized PostgreSQL repository enforcing markaz_id on every query."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def create_user(
        self,
        *,
        markaz_id: int,
        username: str,
        password_hash: str,
        role: Role,
        email: str | None = None,
    ) -> User:
        sql = """
            INSERT INTO users (markaz_id, username, email, password_hash, role)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, markaz_id, username, password_hash, role, email,
                      failed_login_attempts, locked_until, is_active, created_at, updated_at, session_version
        """
        with self._conn.cursor() as cur:
            try:
                cur.execute(
                    sql,
                    (markaz_id, username, email, password_hash, role.value),
                )
            except Exception as exc:
                if exc.__class__.__name__ == "UniqueViolation":
                    raise UserAlreadyExistsError(
                        f"'{username}' foydalanuvchisi bu markazda allaqachon mavjud."
                    ) from exc
                raise
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_user(row)

    def get_user_by_username(self, *, markaz_id: int, username: str) -> User | None:
        sql = """
            SELECT id, markaz_id, username, password_hash, role, email,
                   failed_login_attempts, locked_until, is_active, created_at, updated_at, session_version
            FROM users
            WHERE markaz_id = %s AND username = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, username))
            row = cur.fetchone()
        return self._row_to_user(row) if row is not None else None

    def get_user_by_id(self, *, markaz_id: int, user_id: int) -> User | None:
        sql = """
            SELECT id, markaz_id, username, password_hash, role, email,
                   failed_login_attempts, locked_until, is_active, created_at, updated_at, session_version
            FROM users
            WHERE markaz_id = %s AND id = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, user_id))
            row = cur.fetchone()
        return self._row_to_user(row) if row is not None else None

    def list_users(self, *, markaz_id: int) -> list[User]:
        sql = """
            SELECT id, markaz_id, username, password_hash, role, email,
                   failed_login_attempts, locked_until, is_active, created_at, updated_at, session_version
            FROM users
            WHERE markaz_id = %s
            ORDER BY id ASC
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id,))
            rows = cur.fetchall()
        return [self._row_to_user(row) for row in rows]

    def record_failed_login(
        self,
        *,
        markaz_id: int,
        user_id: int,
        max_attempts: int,
        locked_until: datetime | None,
    ) -> User | None:
        sql = """
            UPDATE users
            SET failed_login_attempts = failed_login_attempts + 1,
                locked_until = CASE
                    WHEN failed_login_attempts + 1 >= %s THEN %s
                    ELSE locked_until
                END,
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s
            RETURNING id, markaz_id, username, password_hash, role, email,
                      failed_login_attempts, locked_until, is_active, created_at, updated_at, session_version
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (max_attempts, locked_until, markaz_id, user_id))
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_user(row) if row is not None else None

    def reset_failed_logins(self, *, markaz_id: int, user_id: int) -> None:
        sql = """
            UPDATE users
            SET failed_login_attempts = 0,
                locked_until = NULL,
                updated_at = NOW()
            WHERE markaz_id = %s AND id = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (markaz_id, user_id))
        self._conn.commit()

    def revoke_sessions(self, *, markaz_id: int, user_id: int) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET session_version = session_version + 1 "
                "WHERE markaz_id = %s AND id = %s",
                (markaz_id, user_id),
            )
        self._conn.commit()

    @staticmethod
    def _row_to_user(row: Any) -> User:
        return User(
            id=int(row[0]),
            markaz_id=int(row[1]),
            username=row[2],
            password_hash=row[3],
            role=Role(row[4]),
            email=row[5],
            failed_login_attempts=int(row[6]),
            locked_until=row[7],
            is_active=bool(row[8]),
            created_at=row[9],
            updated_at=row[10],
            session_version=int(row[11]) if len(row) > 11 else 0,
        )


class PostgresPlatformAdminRepository:
    """Repository for platform admins, which are not tenant-scoped users."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    @staticmethod
    def _row_to_admin(row: Any) -> PlatformAdmin:
        return PlatformAdmin(
            id=int(row[0]),
            username=row[1],
            password_hash=row[2],
            email=row[3],
            failed_login_attempts=int(row[4]),
            locked_until=row[5],
            is_active=bool(row[6]),
            created_at=row[7],
            updated_at=row[8],
        )

    def count_platform_admins(self) -> int:
        with self._conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM platform_admins")
            row = cur.fetchone()
        return int(row[0])

    def create_platform_admin(
        self, *, username: str, password_hash: str, email: str | None = None
    ) -> PlatformAdmin:
        sql = """
            INSERT INTO platform_admins (username, password_hash, email)
            VALUES (%s, %s, %s)
            RETURNING id, username, password_hash, email, failed_login_attempts,
                      locked_until, is_active, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            try:
                cur.execute(sql, (username, password_hash, email))
            except Exception as exc:
                if exc.__class__.__name__ == "UniqueViolation":
                    raise UserAlreadyExistsError(
                        f"'{username}' platforma admini allaqachon mavjud."
                    ) from exc
                raise
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_admin(row)

    def get_platform_admin(self, *, username: str) -> PlatformAdmin | None:
        sql = """
            SELECT id, username, password_hash, email, failed_login_attempts,
                   locked_until, is_active, created_at, updated_at
            FROM platform_admins
            WHERE username = %s
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (username,))
            row = cur.fetchone()
        return self._row_to_admin(row) if row is not None else None

    def record_failed_platform_login(
        self, *, admin_id: int, max_attempts: int, locked_until: datetime
    ) -> PlatformAdmin | None:
        sql = """
            UPDATE platform_admins
            SET failed_login_attempts = failed_login_attempts + 1,
                locked_until = CASE
                    WHEN failed_login_attempts + 1 >= %s THEN %s
                    ELSE locked_until
                END,
                updated_at = NOW()
            WHERE id = %s
            RETURNING id, username, password_hash, email, failed_login_attempts,
                      locked_until, is_active, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (max_attempts, locked_until, admin_id))
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_admin(row) if row is not None else None

    def reset_failed_platform_logins(self, *, admin_id: int) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                """
                UPDATE platform_admins
                SET failed_login_attempts = 0, locked_until = NULL, updated_at = NOW()
                WHERE id = %s
                """,
                (admin_id,),
            )
        self._conn.commit()
