"""دریافت چند خبر تازه و پردازش‌نشده از API یا کانال‌های عمومی تلگرام."""

import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import aiohttp

from config import SOURCE_MAX_AGE_HOURS
from database import is_source_item_processed
from services.telegram_reader import get_telegram_client

logger = logging.getLogger(__name__)


def normalize_website_links(values) -> list[str]:
    """پاک‌سازی URLها و حذف لینک‌های تلگرام و موارد تکراری."""
    excluded_hosts = {
        "t.me", "telegram.me", "telegram.dog", "telegram.org",
        "www.t.me", "www.telegram.me", "www.telegram.org",
    }
    results: list[str] = []
    seen: set[str] = set()

    for value in values or []:
        if not isinstance(value, str):
            continue
        # لینک ممکن است با نقطه/ویرگول یا پرانتز در متن آمده باشد.
        candidate = value.strip().strip("<>\\\"'()[]{}")
        candidate = candidate.rstrip(".,;:!?،؛»")
        if not candidate:
            continue
        try:
            parsed = urlparse(candidate)
        except ValueError:
            continue
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            continue
        host = parsed.hostname.lower().rstrip(".")
        if host in excluded_hosts or host.endswith((".t.me", ".telegram.me", ".telegram.org")):
            continue
        normalized = candidate
        if normalized not in seen:
            seen.add(normalized)
            results.append(normalized)
    return results



def parse_source(source: str) -> dict:
    raw = (source or "").strip()
    if not raw:
        raise ValueError("منبع خبری خالی است.")
    lowered = raw.lower()
    if lowered.startswith("data:"):
        kind = lowered.split(":", 1)[1].strip()
        if kind not in {"weather", "market", "rates", "gold", "usd"}:
            raise ValueError("منبع داده باید data:weather، data:market، data:usd، data:rates یا data:gold باشد.")
        return {"type": "data", "kind": kind}
    if lowered.startswith("api:"):
        url = raw[4:].strip()
        _validate_http_url(url)
        return {"type": "api", "url": url}
    if lowered.startswith("telegram:") or lowered.startswith("tg:"):
        return {"type": "telegram", "channels": _parse_channels(raw.split(":", 1)[1])}
    if "t.me/" in lowered or raw.startswith("@"):
        return {"type": "telegram", "channels": _parse_channels(raw)}
    if lowered.startswith(("http://", "https://")):
        _validate_http_url(raw)
        return {"type": "api", "url": raw}
    return {"type": "telegram", "channels": _parse_channels(raw)}


def _validate_http_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("نشانی API معتبر نیست؛ باید با http:// یا https:// شروع شود.")


def _parse_channels(value: str) -> list[str]:
    parts = [part.strip() for part in re.split(r"[,;\n]+", value) if part.strip()]
    channels = []
    for part in parts:
        if part.startswith(("https://", "http://")):
            parsed = urlparse(part)
            if parsed.netloc.lower() not in {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}:
                raise ValueError("برای منبع تلگرام فقط لینک عمومی t.me قابل قبول است.")
            path_parts = [p for p in parsed.path.split("/") if p]
            if path_parts and path_parts[0] == "s":
                path_parts = path_parts[1:]
            if not path_parts:
                raise ValueError("نام کانال از لینک تلگرام استخراج نشد.")
            part = path_parts[0]
        elif part.startswith("@"):
            part = part[1:]
        part = part.strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{5,64}", part):
            raise ValueError(f"نام کانال عمومی معتبر نیست: {part}")
        if part not in channels:
            channels.append(part)
    if not channels:
        raise ValueError("حداقل یک نام کاربری یا لینک کانال عمومی وارد کنید.")
    return channels


def _stable_id(*values: str) -> str:
    return hashlib.sha256("|".join(value or "" for value in values).encode("utf-8", errors="replace")).hexdigest()


def _api_items(payload) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("articles", "items", "results", "data", "news"):
        value = payload.get(key)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)]
        if isinstance(value, dict) and any(k in value for k in ("title", "body", "content", "text", "description")):
            return [value]
    return [payload] if any(k in payload for k in ("title", "body", "content", "text", "description")) else []


def _parse_date(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (ValueError, OSError, OverflowError):
            return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


async def _fetch_api_contents(url: str, limit: int, include_processed: bool = False) -> list[dict]:
    timeout = aiohttp.ClientTimeout(total=25, connect=10, sock_read=15)
    headers = {"User-Agent": "GoldenFruitNewsBot/1.0"}
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        async with session.get(url, allow_redirects=True) as response:
            response.raise_for_status()
            payload = await response.json(content_type=None)
    parsed_url = urlparse(url)
    source_key = parsed_url.netloc.lower() + parsed_url.path
    results = []
    for item in _api_items(payload):
        title = str(item.get("title") or item.get("name") or "").strip()
        body = str(item.get("body") or item.get("content") or item.get("description") or item.get("text") or "").strip()
        # URL API endpoint را به‌عنوان منبع مقاله جا نمی‌زنیم؛ فقط URLهای خود خبر.
        link_candidates = [item.get(key) for key in ("url", "link", "source_url", "canonical_url") if item.get(key)]
        link_candidates.extend([body, str(item.get("description") or ""), str(item.get("content") or "")])
        website_links = normalize_website_links([u for value in link_candidates if isinstance(value, str) for u in re.findall(r"https?://[^\s<>\"']+", value, re.IGNORECASE)])
        image_url = str(item.get("image") or item.get("image_url") or item.get("thumbnail") or "").strip()
        views = _safe_int(item.get("views") or item.get("view_count") or item.get("views_count"))
        reactions = _safe_int(item.get("reactions") or item.get("reaction_count") or item.get("likes"))
        forwards = _safe_int(item.get("forwards") or item.get("shares") or item.get("share_count"))
        if not title and not body:
            continue
        item_id = str(item.get("id") or item.get("guid") or item.get("uuid") or "").strip() or _stable_id(title, body, link)
        if not include_processed and await is_source_item_processed(source_key, item_id):
            continue
        published = _parse_date(item.get("published_at") or item.get("published") or item.get("date") or item.get("created_at"))
        if published and published < datetime.now(timezone.utc) - timedelta(hours=max(1, SOURCE_MAX_AGE_HOURS)):
            continue
        results.append({
            "title": title or _make_title(body), "title_inferred": not bool(title), "body": body, "image_url": image_url,
            "image_bytes": None, "link": website_links[0] if website_links else "", "website_links": website_links,
            "views": views, "reactions": reactions, "forwards": forwards,
            "source_key": source_key, "source_item_id": item_id, "source_type": "api",
            "source_date": published.isoformat() if published else "",
        })
        if len(results) >= limit:
            break
    return results


async def _fetch_telegram_contents(channels: list[str], limit: int, include_processed: bool = False) -> list[dict]:
    client = await get_telegram_client()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(1, SOURCE_MAX_AGE_HOURS))
    candidates = []
    per_channel_limit = max(1, min(100, limit))
    for username in channels:
        try:
            entity = await client.get_entity(username)
            channel_count = 0
            async for message in client.iter_messages(entity, limit=100):
                if not message or not message.id:
                    continue
                message_date = message.date
                if message_date and message_date.tzinfo is None:
                    message_date = message_date.replace(tzinfo=timezone.utc)
                if message_date and message_date < cutoff:
                    break
                body = (message.message or "").strip()
                if not body and not message.photo:
                    continue
                source_key = f"telegram:{username.lower()}"
                item_id = str(message.id)
                if not include_processed and await is_source_item_processed(source_key, item_id):
                    continue
                timestamp = message_date or datetime.min.replace(tzinfo=timezone.utc)
                candidates.append((timestamp, username, message, source_key, item_id, body))
                channel_count += 1
                if channel_count >= per_channel_limit:
                    break
        except Exception:
            logger.exception("خواندن کانال عمومی @%s ناموفق بود.", username)

    candidates.sort(key=lambda pair: pair[0], reverse=True)
    results = []
    # فقط برای خبرهایی که واقعاً وارد خروجی می‌شوند تصویر دانلود می‌کنیم تا RAM سرور پر نشود.
    for message_date, username, message, source_key, item_id, body in candidates[:limit]:
        image_bytes = None
        if message.photo:
            try:
                media_size = getattr(message.file, "size", None)
                if not media_size or media_size <= 10 * 1024 * 1024:
                    image_bytes = await client.download_media(message, file=bytes)
            except Exception:
                logger.exception("دریافت تصویر پیام کانال %s ناموفق بود.", username)
        # لینک‌های قابل مشاهده و entityهای TextUrl استخراج می‌شوند؛ لینک خود پیام کانال هرگز منبع پست نیست.
        link_candidates = list(re.findall(r"https?://[^\s<>\"']+", body, re.IGNORECASE))
        for entity in (getattr(message, "entities", None) or []):
            entity_url = getattr(entity, "url", None)
            if entity_url:
                link_candidates.append(entity_url)
        webpage = getattr(getattr(message, "media", None), "webpage", None)
        webpage_url = getattr(webpage, "url", None)
        if webpage_url:
            link_candidates.append(webpage_url)
        website_links = normalize_website_links(link_candidates)
        reactions_obj = getattr(message, "reactions", None)
        reaction_count = 0
        for reaction in (getattr(reactions_obj, "results", None) or []):
            reaction_count += int(getattr(reaction, "count", 0) or 0)
        results.append({
            "title": _make_title(body), "title_inferred": True, "body": body, "image_url": "", "image_bytes": image_bytes,
            "link": website_links[0] if website_links else "", "website_links": website_links,
            "views": int(getattr(message, "views", 0) or 0), "reactions": reaction_count,
            "forwards": int(getattr(message, "forwards", 0) or 0),
            "source_key": source_key, "source_item_id": item_id, "source_type": "telegram", "source_channel": username,
            "source_date": message_date.isoformat() if message_date != datetime.min.replace(tzinfo=timezone.utc) else "",
        })
    return results


def _safe_int(value) -> int:
    if isinstance(value, dict):
        # برخی APIها تعداد واکنش‌ها را به تفکیک نوع برمی‌گردانند.
        return sum(_safe_int(item) for item in value.values())
    if isinstance(value, list):
        return sum(_safe_int(item) for item in value)
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _make_title(body: str) -> str:
    if not body:
        return "خبر جدید"
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    first_line = re.sub(r"^📰\s*", "", lines[0]) if lines else body.strip()
    first_line = re.sub(r"https?://\S+", "", first_line).strip(" -—:؛|")
    if len(first_line) > 180:
        first_line = re.split(r"(?<=[.!؟])\s+", first_line, maxsplit=1)[0]
    return (first_line or "خبر جدید")[:220]


async def fetch_source_contents(
    source: str, filter_prompt: str = "", limit: int = 20, include_processed: bool = False
) -> list[dict]:
    """خبرهای تازه را می‌خواند؛ در حالت آزمایش امکان خواندن موارد قبلاً پردازش‌شده هم هست."""
    del filter_prompt  # برای سازگاری امضای قبلی؛ اعمال فیلتر در لایه پردازش انجام می‌شود.
    parsed = parse_source(source)
    limit = max(1, min(int(limit), 50))
    if parsed["type"] == "data":
        from services.data_api import fetch_data_content
        return await fetch_data_content(parsed["kind"])
    if parsed["type"] == "api":
        return await _fetch_api_contents(parsed["url"], limit, include_processed=include_processed)
    return await _fetch_telegram_contents(parsed["channels"], limit, include_processed=include_processed)


async def fetch_source_content(source: str, filter_prompt: str = "") -> dict | None:
    """سازگاری با فراخوانی‌های قدیمی: فقط اولین خبر برگردانده می‌شود."""
    items = await fetch_source_contents(source, filter_prompt, limit=1)
    return items[0] if items else None
