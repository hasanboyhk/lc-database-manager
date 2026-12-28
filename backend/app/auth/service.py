from __future__ import annotations

import os
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from .models import (
    AccountLockedError,
    CrossTenantAccessError,
    ForbiddenError,
    InvalidCredentialsError,
    Role,
    SessionData,
    SessionError,
    User,
    UserAlreadyExistsError,
    ValidationError,
)
from .password import hash_password, verify_password
from .repository import UserRepository
from .session import create_session_token, verify_session_token

USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,100}$")
DEFAULT_MAX_LOGIN_ATTEMPTS = 5
DEFAULT_LOCK_SECONDS = 900  # 15 minutes


def _get_max_login_attempts() -> int:
    raw = os.environ.get("MAX_LOGIN_ATTEMPTS", str(DEFAULT_MAX_LOGIN_ATTEMPTS)).strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_LOGIN_ATTEMPTS
    return value if value > 0 else DEFAULT_MAX_LOGIN_ATTEMPTS


def _get_lock_seconds() -> int:
    raw = os.environ.get("LOGIN_LOCK_SECONDS", str(DEFAULT_LOCK_SECONDS)).strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_LOCK_SECONDS
    return value if value > 0 else DEFAULT_LOCK_SECONDS


def validate_username(username: str) -> str:
    cleaned = username.strip()
    if not USERNAME_RE.match(cleaned):
        raise ValidationError(
            "Username 3-100 belgi va faqat harf, raqam, '.', '_', '-' dan iborat bo'lishi kerak."
        )
    return cleaned.lower()


class AuthService:
    def __init__(
        self,
        repo: UserRepository,
        *,
        secret_key: str | None = None,
        max_login_attempts: int | None = None,
        lock_seconds: int | None = None,
        bcrypt_rounds: int | None = None,
    ) -> None:
        self._repo = repo
        self._secret_key = secret_key
        self._max_login_attempts = (
            max_login_attempts
            if max_login_attempts is not None
            else _get_max_login_attempts()
        )
        self._lock_seconds = (
            lock_seconds if lock_seconds is not None else _get_lock_seconds()
        )
        self._bcrypt_rounds = bcrypt_rounds

    def register(
        self,
        *,
        markaz_id: int,
        username: str,
        password: str,
        role: Role = Role.MARKAZ_ADMIN,
        email: str | None = None,
    ) -> User:
        normalized_username = validate_username(username)
        cleaned_email = email.strip().lower() if email else None
        if cleaned_email and ("@" not in cleaned_email or len(cleaned_email) > 255):
            raise ValidationError("Email manzili noto'g'ri.")

        existing = self._repo.get_user_by_username(
            markaz_id=markaz_id,
            username=normalized_username,
        )
        if existing is not None:
            raise UserAlreadyExistsError(
                f"'{normalized_username}' foydalanuvchisi bu markazda allaqachon mavjud."
            )

        password_hash = hash_password(password, rounds=self._bcrypt_rounds)
        return self._repo.create_user(
            markaz_id=markaz_id,
            username=normalized_username,
            password_hash=password_hash,
            role=role,
            email=cleaned_email,
        )

    def register_tenant_and_admin(
        self,
        *,
        tenant_service,
        host: str,
        slug: str,
        tenant_name: str,
        username: str,
        password: str,
        email: str | None = None,
    ) -> tuple[object, User]:
        """Root-domain onboarding: create a new tenant and its first markaz_admin.

        Client-supplied markaz_id is never accepted; markaz_id always comes from
        the newly created tenant record.
        """
        tenant_service.require_root_domain(host)
        normalized_username = validate_username(username)
        cleaned_email = email.strip().lower() if email else None
        if cleaned_email and ("@" not in cleaned_email or len(cleaned_email) > 255):
            raise ValidationError("Email manzili noto'g'ri.")

        # Hash password before creating tenant so invalid passwords leave no orphan tenant.
        password_hash = hash_password(password, rounds=self._bcrypt_rounds)
        tenant = tenant_service.create_tenant(slug=slug, name=tenant_name)
        admin_user = self._repo.create_user(
            markaz_id=tenant.id,
            username=normalized_username,
            password_hash=password_hash,
            role=Role.MARKAZ_ADMIN,
            email=cleaned_email,
        )
        return tenant, admin_user

    def login(
        self,
        *,
        markaz_id: int,
        username: str,
        password: str,
        now: datetime | None = None,
    ) -> tuple[User, str]:
        normalized_username = username.strip().lower()
        current_dt = now if now is not None else datetime.now(timezone.utc)

        user = self._repo.get_user_by_username(
            markaz_id=markaz_id,
            username=normalized_username,
        )
        if user is None or not user.is_active:
            raise InvalidCredentialsError("Username yoki parol noto'g'ri.")

        if user.locked_until is not None and user.locked_until > current_dt:
            raise AccountLockedError(
                "Juda ko'p xato urinishlar. Akkaunt vaqtinchalik bloklangan."
            )

        if not verify_password(password, user.password_hash):
            lock_until = current_dt + timedelta(seconds=self._lock_seconds)
            self._repo.record_failed_login(
                markaz_id=markaz_id,
                user_id=user.id,
                max_attempts=self._max_login_attempts,
                locked_until=lock_until,
            )
            raise InvalidCredentialsError("Username yoki parol noto'g'ri.")

        if user.failed_login_attempts > 0 or user.locked_until is not None:
            self._repo.reset_failed_logins(markaz_id=markaz_id, user_id=user.id)

        token = create_session_token(
            user_id=user.id,
            markaz_id=user.markaz_id,
            role=user.role,
            secret_key=self._secret_key,
            now=int(current_dt.timestamp()),
            version=user.session_version,
        )
        return user, token

    def authenticate_session(
        self,
        *,
        token: str,
        current_markaz_id: int,
        now: int | None = None,
    ) -> SessionData:
        session = verify_session_token(
            token,
            expected_markaz_id=current_markaz_id,
            secret_key=self._secret_key,
            now=now,
        )
        user = self._repo.get_user_by_id(
            markaz_id=current_markaz_id, user_id=session.user_id
        )
        if user is None or not user.is_active or user.session_version != session.version:
            raise SessionError("Sessiya bekor qilingan. Qaytadan kiring.")
        return replace(session, role=user.role)

    def logout(self, *, token: str, current_markaz_id: int) -> None:
        try:
            session = self.authenticate_session(
                token=token, current_markaz_id=current_markaz_id
            )
        except (SessionError, CrossTenantAccessError):
            return
        self._repo.revoke_sessions(markaz_id=current_markaz_id, user_id=session.user_id)

    def require_role(self, session: SessionData, allowed_roles: set[Role]) -> None:
        if session.role not in allowed_roles:
            raise ForbiddenError("Bu amal uchun ruxsatingiz yetarli emas.")

    def _assert_same_tenant(self, session: SessionData, current_markaz_id: int) -> None:
        if session.markaz_id != int(current_markaz_id):
            raise CrossTenantAccessError(
                "Boshqa o'quv markazi ma'lumotlariga kirish taqiqlanadi."
            )

    def list_users_for_tenant(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
    ) -> list[User]:
        self._assert_same_tenant(session, current_markaz_id)
        return self._repo.list_users(markaz_id=current_markaz_id)

    def get_user_for_tenant(
        self,
        *,
        session: SessionData,
        current_markaz_id: int,
        target_user_id: int,
    ) -> User | None:
        self._assert_same_tenant(session, current_markaz_id)
        return self._repo.get_user_by_id(
            markaz_id=current_markaz_id,
            user_id=target_user_id,
        )
