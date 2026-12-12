"""اتصال امن و اشتراکی به تلگرام از طریق MTProto و Telethon."""

import asyncio
import logging
from pathlib import Path

from telethon import TelegramClient

from config import API_HASH, API_ID, TELETHON_SESSION

logger = logging.getLogger(__name__)
_client: TelegramClient | None = None
_client_lock = asyncio.Lock()


def _require_credentials() -> None:
    if not API_ID or not API_HASH:
        raise RuntimeError(
            "مشخصات MTProto تنظیم نشده‌اند. مقدارهای API_ID و API_HASH را در فایل .env سرور وارد کنید."
        )


async def get_telegram_client() -> TelegramClient:
    """کلاینت را بدون ورود تعاملی اجرا می‌کند؛ Session باید قبلاً روی سرور ساخته شده باشد."""
    global _client
    _require_credentials()

    async with _client_lock:
        if _client and _client.is_connected():
            if await _client.is_user_authorized():
                return _client
            await _client.disconnect()
            _client = None

        session_path = Path(TELETHON_SESSION).expanduser()
        session_path.parent.mkdir(parents=True, exist_ok=True)
        client = TelegramClient(str(session_path), API_ID, API_HASH)
        await client.connect()

        if not await client.is_user_authorized():
            await client.disconnect()
            raise RuntimeError(
                "فایل Session تلگرام هنوز مجاز نشده است. ابتدا روی VPS دستور "
                "python tools/login_telegram.py را اجرا و ورود را کامل کنید."
            )

        _client = client
        logger.info("اتصال MTProto برقرار شد.")
        return _client


async def close_telegram_client() -> None:
    """هنگام خاموش‌شدن برنامه، اتصال MTProto را می‌بندد."""
    global _client
    async with _client_lock:
        if _client:
            await _client.disconnect()
            _client = None
