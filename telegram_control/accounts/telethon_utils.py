import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Optional

from django.conf import settings
from django.core.files.base import File
from django.utils import timezone
from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
)

from .models import TelegramAccount


class TelegramAccountError(Exception):
    """Base exception for account actions."""


class TelegramFloodWait(TelegramAccountError):
    def __init__(self, seconds: int):
        self.seconds = seconds
        super().__init__(f"Flood wait for {seconds} seconds.")


class TelegramTwoFactorRequired(TelegramAccountError):
    """Raised when a password is required to finish sign-in."""


class TelegramInvalidCode(TelegramAccountError):
    """Raised when the provided code is invalid or expired."""


class TelegramInvalidPhone(TelegramAccountError):
    """Raised when the phone number is invalid."""


def get_session_path(account: TelegramAccount) -> Path:
    session_dir = Path(settings.TELEGRAM_SESSION_DIR)
    session_dir.mkdir(parents=True, exist_ok=True)
    account_dir = session_dir / f"account_{account.id}"
    account_dir.mkdir(parents=True, exist_ok=True)
    return account_dir / "session.session"


def _run_async(coro):
    return asyncio.run(coro)


@asynccontextmanager
async def _create_client(account: TelegramAccount) -> TelegramClient:
    session_path = get_session_path(account)
    client = TelegramClient(str(session_path), account.api_id, account.api_hash)
    try:
        await client.connect()
        yield client
    finally:
        await client.disconnect()


async def _send_code_async(account: TelegramAccount) -> dict:
    async with _create_client(account) as client:
        if await client.is_user_authorized():
            return {"status": TelegramAccount.Status.READY}
        result = await client.send_code_request(account.phone_number)
        return {
            "status": TelegramAccount.Status.CODE_REQUIRED,
            "phone_code_hash": result.phone_code_hash,
        }


async def _verify_async(
    account: TelegramAccount, code: str, password: Optional[str]
) -> None:
    async with _create_client(account) as client:
        # If status is PASSWORD_REQUIRED and password is provided, skip code verification
        if account.status == TelegramAccount.Status.PASSWORD_REQUIRED and password:
            # Try to sign in with password directly (code was already verified)
            try:
                await client.sign_in(password=password)
            except SessionPasswordNeededError:
                # Still need password - this shouldn't happen, but handle it
                if not password:
                    raise TelegramTwoFactorRequired()
                raise
        else:
            # Normal flow: verify code first, then password if needed
            try:
                await client.sign_in(
                    phone=account.phone_number,
                    code=code,
                    phone_code_hash=account.phone_code_hash,
                )
            except SessionPasswordNeededError:
                if not password:
                    raise TelegramTwoFactorRequired()
                await client.sign_in(password=password)
        # Successful sign-in will persist session on disconnect.


def request_login_code(account: TelegramAccount) -> None:
    try:
        result = _run_async(_send_code_async(account))
    except FloodWaitError as exc:
        account.status = TelegramAccount.Status.WAITING
        account.wait_until = timezone.now() + timedelta(seconds=exc.seconds)
        account.flood_wait_seconds = exc.seconds
        account.last_error = f"Flood wait {exc.seconds} seconds."
        account.save(
            update_fields=[
                "status",
                "wait_until",
                "flood_wait_seconds",
                "last_error",
                "updated_at",
            ]
        )
        raise TelegramFloodWait(exc.seconds) from exc
    except PhoneNumberInvalidError as exc:
        account.status = TelegramAccount.Status.ERROR
        account.last_error = "Invalid phone number."
        account.save(update_fields=["status", "last_error", "updated_at"])
        raise TelegramInvalidPhone() from exc
    except Exception as exc:
        account.status = TelegramAccount.Status.ERROR
        account.last_error = str(exc)
        account.save(update_fields=["status", "last_error", "updated_at"])
        raise
    else:
        now = timezone.now()
        account.clear_wait()
        if result["status"] == TelegramAccount.Status.READY:
            account.status = TelegramAccount.Status.READY
            account.phone_code_hash = ""
            account.last_error = ""
            account.last_used_at = now
            account.last_login_at = now
            account.save(
                update_fields=[
                    "status",
                    "phone_code_hash",
                    "last_error",
                    "wait_until",
                    "flood_wait_seconds",
                    "last_used_at",
                    "last_login_at",
                    "updated_at",
                ]
            )
        else:
            account.status = TelegramAccount.Status.CODE_REQUIRED
            account.phone_code_hash = result["phone_code_hash"]
            account.last_error = ""
            account.save(
                update_fields=[
                    "status",
                    "phone_code_hash",
                    "last_error",
                    "wait_until",
                    "flood_wait_seconds",
                    "updated_at",
                ]
            )


def verify_login_code(
    account: TelegramAccount, code: str, password: Optional[str] = None
) -> None:
    # If status is PASSWORD_REQUIRED and password is provided, skip code hash check
    if account.status != TelegramAccount.Status.PASSWORD_REQUIRED or not password:
        if not account.phone_code_hash:
            account.last_error = "No pending code request."
            account.status = TelegramAccount.Status.ERROR
            account.save(update_fields=["status", "last_error", "updated_at"])
            raise TelegramInvalidCode("No code hash available.")

    try:
        _run_async(_verify_async(account, code, password))
    except TelegramTwoFactorRequired:
        account.status = TelegramAccount.Status.PASSWORD_REQUIRED
        account.last_error = "Two-factor password required."
        account.save(update_fields=["status", "last_error", "updated_at"])
        raise
    except PhoneCodeInvalidError as exc:
        account.status = TelegramAccount.Status.CODE_REQUIRED
        account.last_error = "Invalid code. Please retry."
        account.save(update_fields=["status", "last_error", "updated_at"])
        raise TelegramInvalidCode() from exc
    except PhoneCodeExpiredError as exc:
        account.status = TelegramAccount.Status.CODE_REQUIRED
        account.last_error = "Code expired. Request a new one."
        account.save(update_fields=["status", "last_error", "updated_at"])
        raise TelegramInvalidCode() from exc
    except FloodWaitError as exc:
        account.status = TelegramAccount.Status.WAITING
        account.wait_until = timezone.now() + timedelta(seconds=exc.seconds)
        account.flood_wait_seconds = exc.seconds
        account.last_error = f"Flood wait {exc.seconds} seconds."
        account.save(
            update_fields=[
                "status",
                "wait_until",
                "flood_wait_seconds",
                "last_error",
                "updated_at",
            ]
        )
        raise TelegramFloodWait(exc.seconds) from exc
    except Exception as exc:
        account.status = TelegramAccount.Status.ERROR
        account.last_error = str(exc)
        account.save(update_fields=["status", "last_error", "updated_at"])
        raise
    else:
        now = timezone.now()
        account.status = TelegramAccount.Status.READY
        account.phone_code_hash = ""
        account.last_error = ""
        account.clear_wait()
        account.last_used_at = now
        account.last_login_at = now

        session_path = get_session_path(account)
        update_fields = [
            "status",
            "phone_code_hash",
            "last_error",
            "wait_until",
            "flood_wait_seconds",
            "last_used_at",
            "last_login_at",
            "updated_at",
        ]
        if session_path.exists():
            with session_path.open("rb") as f:
                account.session_file.save(session_path.name, File(f), save=False)
            update_fields.append("session_file")

        account.save(update_fields=update_fields)
