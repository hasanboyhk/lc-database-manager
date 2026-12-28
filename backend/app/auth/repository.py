from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

from .models import Role, User, UserAlreadyExistsError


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
                      failed_login_attempts, locked_until, is_active, created_at, updated_at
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
                   failed_login_attempts, locked_until, is_active, created_at, updated_at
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
                   failed_login_attempts, locked_until, is_active, created_at, updated_at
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
                   failed_login_attempts, locked_until, is_active, created_at, updated_at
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
                      failed_login_attempts, locked_until, is_active, created_at, updated_at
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
        )
