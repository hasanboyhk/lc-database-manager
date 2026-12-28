from __future__ import annotations

from typing import Any, Protocol

from .models import Tenant, TenantAlreadyExistsError


class TenantRepository(Protocol):
    def create(self, slug: str, name: str) -> Tenant:
        ...

    def get_by_slug(self, slug: str) -> Tenant | None:
        ...

    def get_by_id(self, tenant_id: int) -> Tenant | None:
        ...


class PostgresTenantRepository:
    """Parameterized PostgreSQL repository for tenants."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def create(self, slug: str, name: str) -> Tenant:
        sql = """
            INSERT INTO tenants (slug, name)
            VALUES (%s, %s)
            RETURNING id, slug, name, is_active, created_at, updated_at
        """
        with self._conn.cursor() as cur:
            try:
                cur.execute(sql, (slug, name))
            except Exception as exc:
                if exc.__class__.__name__ == "UniqueViolation":
                    raise TenantAlreadyExistsError(
                        f"'{slug}' subdomeni allaqachon mavjud."
                    ) from exc
                raise
            row = cur.fetchone()
        self._conn.commit()
        return self._row_to_tenant(row)

    def get_by_slug(self, slug: str) -> Tenant | None:
        sql = """
            SELECT id, slug, name, is_active, created_at, updated_at
            FROM tenants
            WHERE slug = %s AND is_active = TRUE
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (slug,))
            row = cur.fetchone()
        return self._row_to_tenant(row) if row is not None else None

    def get_by_id(self, tenant_id: int) -> Tenant | None:
        sql = """
            SELECT id, slug, name, is_active, created_at, updated_at
            FROM tenants
            WHERE id = %s AND is_active = TRUE
        """
        with self._conn.cursor() as cur:
            cur.execute(sql, (tenant_id,))
            row = cur.fetchone()
        return self._row_to_tenant(row) if row is not None else None

    @staticmethod
    def _row_to_tenant(row: Any) -> Tenant:
        return Tenant(
            id=int(row[0]),
            slug=row[1],
            name=row[2],
            is_active=bool(row[3]),
            created_at=row[4],
            updated_at=row[5],
        )
