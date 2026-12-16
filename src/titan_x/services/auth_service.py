import json
import logging
from datetime import datetime, timezone

import httpx

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from titan_x.core.config import Settings
from titan_x.core.security import (
    create_access_token,
    create_email_verification_token,
    create_password_reset_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from titan_x.db.repository import BaseRepository
from titan_x.models.refresh_token import RefreshToken
from titan_x.models.user import User
from titan_x.security.mfa import verify_totp
from titan_x.security.mfa_storage import decrypt_mfa_secret, hash_recovery_code


logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._user_repo = BaseRepository(session, User)
        self._token_repo = BaseRepository(session, RefreshToken)

    async def register(self, email: str, password: str) -> User:
        existing = await self._user_repo.get_multi(email=email, limit=1)
        if existing:
            raise ValueError("Email already registered")
        return await self._user_repo.create(email=email, hashed_password=hash_password(password))

    async def authenticate(self, email: str, password: str) -> User:
        result = await self._session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user is None or not verify_password(password, user.hashed_password):
            raise ValueError("Invalid email or password")
        return user

    async def get_user(self, user_id: int) -> User | None:
        return await self._user_repo.get(user_id)

    async def issue_tokens(self, user: User) -> tuple[str, str, str]:
        access_token = create_access_token(user.id, self._settings)
        refresh_token, jti, expires_at = create_refresh_token(user.id, self._settings)
        await self._token_repo.create(token_jti=jti, user_id=user.id, expires_at=expires_at)
        return access_token, refresh_token, jti

    async def login(self, email: str, password: str) -> tuple[User, str, str, str]:
        user = await self.authenticate(email, password)
        access_token, refresh_token, jti = await self.issue_tokens(user)
        return user, access_token, refresh_token, jti

    async def complete_mfa_login(self, user: User, code: str) -> tuple[str, str, str]:
        if not user.mfa_enabled or not user.mfa_secret_encrypted:
            raise ValueError("MFA is not enabled")
        secret = decrypt_mfa_secret(user.mfa_secret_encrypted)
        if verify_totp(secret, code):
            return await self.issue_tokens(user)
        candidate = hash_recovery_code(code)
        hashes: list[str] = []
        if user.mfa_recovery_codes_hashes:
            try:
                loaded = json.loads(user.mfa_recovery_codes_hashes)
                hashes = [str(value) for value in loaded if isinstance(value, str)]
            except (TypeError, ValueError):
                hashes = []
        if candidate not in hashes:
            raise ValueError("Invalid MFA code")
        hashes.remove(candidate)
        user.mfa_recovery_codes_hashes = json.dumps(hashes, separators=(",", ":"))
        await self._session.flush()
        return await self.issue_tokens(user)

    async def refresh(self, refresh_token_jti: str, user_id: int) -> tuple[str, str, str]:
        result = await self._session.execute(
            select(RefreshToken).where(
                RefreshToken.token_jti == refresh_token_jti,
                RefreshToken.user_id == user_id,
            )
        )
        token_record = result.scalar_one_or_none()
        if token_record is None:
            raise ValueError("Invalid or revoked refresh token")
        if token_record.is_revoked:
            # A rotated refresh token was presented again. Treat this as token
            # reuse/theft and revoke every active session for the account.
            await self.revoke_all_sessions(user_id)
            raise ValueError("Refresh token reuse detected; all sessions revoked")
        if token_record.is_expired:
            raise ValueError("Refresh token expired")

        token_record.revoked_at = datetime.now(timezone.utc)
        new_access = create_access_token(user_id, self._settings)
        new_refresh, new_jti, new_expires = create_refresh_token(user_id, self._settings)
        await self._token_repo.create(token_jti=new_jti, user_id=user_id, expires_at=new_expires)
        return new_access, new_refresh, new_jti

    async def logout(self, refresh_token_jti: str, user_id: int) -> None:
        result = await self._session.execute(
            select(RefreshToken).where(
                RefreshToken.token_jti == refresh_token_jti,
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
        )
        token_record = result.scalar_one_or_none()
        if token_record is not None:
            token_record.revoked_at = datetime.now(timezone.utc)

    async def revoke_all_sessions(self, user_id: int) -> int:
        result = await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
        return int(result.rowcount or 0)

    async def forgot_password(self, email: str) -> str | None:
        result = await self._session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user is None:
            return None
        return create_password_reset_token(user.id, user.email, self._settings)

    async def send_password_reset_email(self, email: str, token: str) -> bool:
        """Send a short-lived password reset link through Resend."""
        api_key = self._settings.resend_api_key
        if api_key is None:
            logger.error("password_reset_email_failed reason=resend_api_key_missing")
            return False

        frontend_url = self._settings.frontend_url.rstrip("/")
        reset_url = f"{frontend_url}/reset-password?token={token}"
        from_email = self._settings.resend_from_email
        from_value = (
            f"{self._settings.resend_from_name} <{from_email}>"
            if self._settings.resend_from_name
            else from_email
        )
        text = (
            "We received a request to reset your TITAN X password.\\n\\n"
            f"Use this secure link to choose a new password: {reset_url}\\n\\n"
            "This link expires in 30 minutes. If you did not request this change, "
            "you can ignore this email."
        )
        html = (
            '<div style="font-family:Arial,sans-serif;line-height:1.6;color:#172033">'
            "<h2>TITAN X password reset</h2>"
            "<p>We received a request to reset your TITAN X password.</p>"
            f'<p><a href="{reset_url}" style="display:inline-block;padding:12px 20px;'
            'background:#2563eb;color:#fff;text-decoration:none;border-radius:6px">'
            "Reset password</a></p>"
            "<p>This link expires in 30 minutes. If you did not request this change, "
            "you can ignore this email.</p></div>"
        )
        payload = {
            "from": from_value,
            "to": [email],
            "subject": "Reset your TITAN X password",
            "text": text,
            "html": html,
        }
        headers = {
            "Authorization": f"Bearer {api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    "https://api.resend.com/emails", headers=headers, json=payload
                )
            if response.is_success:
                logger.info("password_reset_email_sent provider=resend")
                return True
            logger.error(
                "password_reset_email_failed provider=resend status=%s body=%s",
                response.status_code,
                response.text.replace("\\n", " ")[:300],
            )
        except httpx.HTTPError as exc:
            logger.error(
                "password_reset_email_failed provider=resend error=%s",
                type(exc).__name__,
            )
        return False

    async def reset_password(self, token: str, new_password: str) -> None:
        try:
            payload = decode_token(token, self._settings.jwt_secret_key.get_secret_value(), self._settings.jwt_algorithm)
        except ValueError:
            raise ValueError("Invalid or expired reset token")
        if payload.get("type") != "password_reset":
            raise ValueError("Invalid token type")
        user_id = int(payload["sub"])
        user = await self._user_repo.get(user_id)
        if user is None:
            raise ValueError("User not found")
        await self._user_repo.update(user.id, hashed_password=hash_password(new_password))
        await self.revoke_all_sessions(user.id)

    async def verify_email(self, token: str) -> None:
        try:
            payload = decode_token(token, self._settings.jwt_secret_key.get_secret_value(), self._settings.jwt_algorithm)
        except ValueError:
            raise ValueError("Invalid or expired verification token")
        if payload.get("type") != "email_verification":
            raise ValueError("Invalid token type")
        user_id = int(payload["sub"])
        user = await self._user_repo.get(user_id)
        if user is None:
            raise ValueError("User not found")
        await self._user_repo.update(user.id, is_verified=True)

    def decode_refresh_token(self, token: str) -> tuple[str, int]:
        try:
            payload = decode_token(token, self._settings.jwt_secret_key.get_secret_value(), self._settings.jwt_algorithm)
        except ValueError:
            raise ValueError("Invalid or expired refresh token")
        if payload.get("type") != "refresh":
            raise ValueError("Invalid token type")
        return str(payload["jti"]), int(payload["sub"])

    def decode_mfa_challenge(self, token: str) -> int:
        try:
            payload = decode_token(token, self._settings.jwt_secret_key.get_secret_value(), self._settings.jwt_algorithm)
        except ValueError:
            raise ValueError("Invalid or expired MFA challenge")
        if payload.get("type") != "mfa_challenge":
            raise ValueError("Invalid MFA challenge")
        return int(payload["sub"])

    async def create_verification_token(self, user_id: int, email: str) -> str:
        user = await self._user_repo.get(user_id)
        if user is None:
            raise ValueError("User not found")
        if user.is_verified:
            raise ValueError("Email already verified")
        return create_email_verification_token(user.id, user.email, self._settings)

    async def get_user_for_verification(self, email: str) -> tuple[User, str] | None:
        result = await self._session.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user is None or user.is_verified:
            return None
        return user, create_email_verification_token(user.id, user.email, self._settings)
