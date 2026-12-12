"""ارسال پست آماده‌شده به پیام‌رسان‌های ایرانی."""
import html
import logging
import re
import aiohttp
from config import API_TIMEOUT_SECONDS, EITAA_API_BASE_URL, EITAA_BOT_TOKEN, EITAA_CHANNEL_ID, RUBIKA_API_BASE_URL, RUBIKA_BOT_TOKEN, RUBIKA_CHANNEL_ID, BALE_API_BASE_URL, BALE_BOT_TOKEN, BALE_CHANNEL_ID

logger = logging.getLogger(__name__)
PROVIDERS = {
    "eitaa": {"title":"ایتا","token":EITAA_BOT_TOKEN,"chat_id":EITAA_CHANNEL_ID,"base":EITAA_API_BASE_URL},
    "rubika": {"title":"روبیکا","token":RUBIKA_BOT_TOKEN,"chat_id":RUBIKA_CHANNEL_ID,"base":RUBIKA_API_BASE_URL},
    "bale": {"title":"بله","token":BALE_BOT_TOKEN,"chat_id":BALE_CHANNEL_ID,"base":BALE_API_BASE_URL},
}


def _plain_text(value):
    value = re.sub(r"<br\s*/?>", "\n", value or "", flags=re.I)
    value = re.sub(r"</?(?:b|strong|i|em|u|s|code|pre|blockquote)\b[^>]*>", "", value, flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def _check_response(provider, data):
    if not isinstance(data, dict):
        raise RuntimeError("پاسخ API پیام‌رسان ساختار معتبری ندارد.")
    status = str(data.get("status") or "").casefold()
    if data.get("ok") is False or (status and status not in {"ok", "success"}):
        reason = data.get("description") or data.get("message") or data.get("error") or status
        raise RuntimeError(f"ارسال ناموفق بود: {str(reason)[:250]}")
    if data.get("ok") is not True and not status and "result" not in data and "message_id" not in data:
        raise RuntimeError("API پیام‌رسان موفقیت ارسال را تأیید نکرد.")


async def _read_response(response, provider):
    try:
        data = await response.json(content_type=None)
    except Exception:
        raw = (await response.text())[:250]
        raise RuntimeError(f"پاسخ غیر JSON از {PROVIDERS[provider]['title']}: HTTP {response.status} {raw}")
    if response.status >= 400:
        raise RuntimeError(f"خطای HTTP {response.status}: {str(data)[:250]}")
    _check_response(provider, data)
    return data


async def _send_json(session, url, payload, provider):
    async with session.post(url, json=payload) as response:
        return await _read_response(response, provider)


async def _send_file(session, url, fields, image, field_name, provider):
    form = aiohttp.FormData()
    for key, value in fields.items():
        form.add_field(key, str(value))
    form.add_field(field_name, image, filename="post.jpg", content_type="image/jpeg")
    async with session.post(url, data=form) as response:
        return await _read_response(response, provider)


async def send_messenger_post(provider, caption, image=None):
    if provider not in PROVIDERS:
        raise ValueError("پیام‌رسان انتخاب‌شده معتبر نیست.")
    cfg = PROVIDERS[provider]
    if not cfg["token"] or not cfg["chat_id"]:
        raise RuntimeError(f"توکن یا شناسه کانال {cfg['title']} در .env تنظیم نشده است.")
    text = _plain_text(caption)
    root = f"{cfg['base']}/{cfg['token']}"
    timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS, connect=min(10, API_TIMEOUT_SECONDS))
    async with aiohttp.ClientSession(timeout=timeout) as session:
        if provider == "eitaa":
            if image:
                fields = {"chat_id": cfg["chat_id"]}
                if len(text) <= 1024:
                    fields["caption"] = text
                await _send_file(session, f"{root}/sendFile", fields, image, "file", provider)
                if len(text) > 1024:
                    await _send_json(session, f"{root}/sendMessage", {"chat_id":cfg["chat_id"],"text":text}, provider)
            else:
                await _send_json(session, f"{root}/sendMessage", {"chat_id":cfg["chat_id"],"text":text}, provider)
            return
        if provider == "rubika":
            if image:
                fields = {"chat_id": cfg["chat_id"]}
                if len(text) <= 1024:
                    fields["text"] = text
                await _send_file(session, f"{root}/sendImage", fields, image, "path_file", provider)
                if len(text) > 1024:
                    await _send_json(session, f"{root}/sendMessage", {"chat_id":cfg["chat_id"],"text":text}, provider)
            else:
                await _send_json(session, f"{root}/sendMessage", {"chat_id":cfg["chat_id"],"text":text}, provider)
            return
        if image:
            fields = {"chat_id": cfg["chat_id"]}
            if len(text) <= 1024:
                fields["caption"] = text
            await _send_file(session, f"{root}/sendPhoto", fields, image, "photo", provider)
            if len(text) > 1024:
                await _send_json(session, f"{root}/sendMessage", {"chat_id":cfg["chat_id"],"text":text}, provider)
        else:
            await _send_json(session, f"{root}/sendMessage", {"chat_id":cfg["chat_id"],"text":text}, provider)
