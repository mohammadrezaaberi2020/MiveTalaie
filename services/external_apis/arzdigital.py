"""کلاینت ArzDigital برای دریافت قیمت ارز، طلا، سکه و رمزارز."""
import asyncio
import hashlib
import json
import time
from datetime import datetime, timezone

import aiohttp

from config import ARZDIGITAL_API_KEY, API_TIMEOUT_SECONDS

BASE_URL = "https://api.arzdigital.com/v1"

# شناسه‌های ترجیحی مستندشده/شناخته‌شده؛ در صورت تفاوت کاتالوگ،
# تطبیق نام و نماد دارایی از فهرست رسمی API انجام می‌شود.
TARGETS = [
    ("usd", "دلار آمریکا", "fiat", ("united-states-dollar",), ("usd", "united states dollar", "دلار آمریکا")),
    ("eur", "یورو", "fiat", ("euro",), ("eur", "euro", "یورو")),
    ("gbp", "پوند انگلیس", "fiat", ("pound-sterling",), ("gbp", "pound sterling", "پوند انگلیس")),
    ("gold18", "طلای ۱۸ عیار", "commodity", ("gold-gerami-18",), ("gold-gerami-18", "18k", "18 karat", "طلای ۱۸ عیار", "طلای ۱۸")),
    ("gold_ounce", "انس جهانی طلا", "commodity", ("gold-ounce",), ("gold-ounce", "gold ounce", "اونس جهانی", "انس جهانی")),
    ("emami", "سکه امامی", "commodity", ("emami-gold",), ("emami-gold", "emami", "سکه امامی")),
    ("full_bahar", "سکه تمام بهار آزادی", "commodity", ("azadi-gold-full",), ("azadi-gold-full", "سکه تمام بهار آزادی", "تمام بهار آزادی")),
    ("half_coin", "نیم سکه", "commodity", ("azadi-gold-half",), ("azadi-gold-half", "نیم سکه", "نیم‌سکه")),
    ("quarter_coin", "ربع سکه", "commodity", ("azadi-gold-quarter",), ("azadi-gold-quarter", "ربع سکه")),
]

def _require_key():
    if not ARZDIGITAL_API_KEY:
        raise RuntimeError("متغیر ARZDIGITAL_API_KEY در فایل .env سرور تنظیم نشده است.")

def _normal(value):
    return " ".join(str(value or "").casefold().replace("_", " ").replace("-", " ").split())

async def _get(session, endpoint, params=None):
    _require_key()
    url = BASE_URL + endpoint
    headers = {"X-API-Key": ARZDIGITAL_API_KEY, "Accept-Language": "fa-IR"}
    async with session.get(url, params=params or {}, headers=headers) as response:
        raw = await response.text()
        if response.status < 200 or response.status >= 300:
            try:
                error = json.loads(raw)
                detail = (error.get("status") or {}).get("error_message") or error.get("message") or error.get("error_message")
            except (TypeError, ValueError):
                detail = None
            raise RuntimeError(f"ArzDigital HTTP {response.status}: {str(detail or 'خطای سرویس')[:180]}")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            raise RuntimeError("پاسخ ArzDigital، JSON معتبر نیست.") from None
    if payload.get("status") != "success":
        raise RuntimeError("پاسخ ArzDigital وضعیت موفق نداشت.")
    return payload

def _find_target(assets, target):
    _, _, _, preferred_slugs, aliases = target
    by_slug = {str(item.get("slug") or "").casefold(): item for item in assets}
    for slug in preferred_slugs:
        if slug.casefold() in by_slug:
            return by_slug[slug.casefold()]
    alias_norm = [_normal(alias) for alias in aliases]
    for item in assets:
        slug = _normal(item.get("slug"))
        symbol = _normal(item.get("symbol"))
        names = _normal(item.get("name")) + " " + _normal(item.get("display_name"))
        for alias in alias_norm:
            if alias and (alias == slug or alias == symbol or alias in names or alias in slug):
                return item
    return None

async def _list_assets(session, asset_type):
    payload = await _get(session, "/assets", {"type": asset_type, "limit": 1000, "sort": "rank_asc"})
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise RuntimeError("ساختار فهرست دارایی‌های ArzDigital معتبر نیست.")
    return rows

async def _resolve_market_assets(session):
    fiat, commodity = await asyncio.gather(
        _list_assets(session, "fiat"),
        _list_assets(session, "commodity"),
    )
    resolved = {}
    missing = []
    for target in TARGETS:
        asset_type = target[2]
        asset = _find_target(fiat if asset_type == "fiat" else commodity, target)
        if asset:
            resolved[target[0]] = asset
        else:
            missing.append(target[1])
    if missing:
        raise RuntimeError("این دارایی‌ها در فهرست فعلی ArzDigital با شناسه قابل‌تطبیق پیدا نشدند: " + "، ".join(missing))
    return resolved

async def _crypto_assets(session):
    payload = await _get(session, "/assets", {
        "type": "coin", "verified": "true", "deprecated": "false",
        "sort": "rank_asc", "limit": 10,
    })
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise RuntimeError("ساختار فهرست رمزارزهای ArzDigital معتبر نیست.")
    assets = [item for item in rows if item.get("slug")]
    if not assets:
        raise RuntimeError("فهرست رمزارزهای معتبر از ArzDigital خالی بود.")
    return assets

async def _prices(session, assets):
    slugs = [str(item.get("slug")) for item in assets]
    payload = await _get(session, "/prices", {"slugs": ",".join(slugs)})
    data = payload.get("data")
    if not isinstance(data, dict):
        raise RuntimeError("ساختار پاسخ قیمت‌های ArzDigital معتبر نیست.")
    return data

def _fmt(value):
    if value is None:
        return "ناموجود"
    try:
        return f"{float(value):,.0f}"
    except (TypeError, ValueError):
        return str(value)

async def _build_uncached(menu_key):
    timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS, connect=8, sock_read=12)
    async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": "MiveTalaeiBot/1.0"}) as session:
        if menu_key == "rates_gold":
            resolved = await _resolve_market_assets(session)
            keys = [key for key, *_ in TARGETS]
            assets = [resolved[key] for key in keys]
            labels = {resolved[key]["slug"]: next(label for item_key, label, *_ in TARGETS if item_key == key) for key in keys}
        elif menu_key == "crypto_prices":
            assets = await _crypto_assets(session)
            labels = {item["slug"]: item.get("display_name") or item.get("name") or item.get("symbol") or item["slug"] for item in assets}
        else:
            raise ValueError("منوی ArzDigital معتبر نیست.")
        prices = await _prices(session, assets)

    lines = []
    for asset in assets:
        slug = asset["slug"]
        item = prices.get(slug)
        if not isinstance(item, dict):
            lines.append(f"• {labels.get(slug, slug)}: قیمت در پاسخ سرویس موجود نبود")
            continue
        label = labels.get(slug) or item.get("display_name") or item.get("name") or slug
        if menu_key == "rates_gold":
            if labels.get(slug) == "انس جهانی طلا":
                value = f"{_fmt(item.get('price'))} دلار"
            else:
                value = f"{_fmt(item.get('price_irt'))} تومان"
        else:
            value = f"{_fmt(item.get('price_irt'))} تومان"
            if item.get("price") is not None:
                value += f" | {_fmt(item.get('price'))} دلار"
        change = item.get("change_irt_24h")
        if change is not None:
            value += f" | تغییر ۲۴ساعته: {float(change):+.2f}٪"
        lines.append(f"• {label}: {value}")

    title = "آخرین نرخ ارز و طلا" if menu_key == "rates_gold" else "قیمت رمزارزها"
    body = title + "\n" + "\n".join(lines)
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    item_id = hashlib.sha256((menu_key + "|" + stamp + "|" + body).encode()).hexdigest()
    return [{
        "title": title, "body": body, "image_url": "", "image_bytes": None,
        "source_key": "provider:arzdigital:" + menu_key, "source_item_id": item_id,
        "source_type": "data_api", "source_date": stamp, "skip_ai": True,
    }]


# کش کوتاه‌مدت نتیجه نهایی؛ تست اتصال و پست سریع از یک پاسخ مشترک استفاده می‌کنند.
# این کار از درخواست‌های تکراری به‌خصوص روی endpoint قیمت‌ها جلوگیری می‌کند.
_RESULT_CACHE_TTL_SECONDS = 60
_RESULT_CACHE = {}
_RESULT_LOCKS = {}


async def _build(menu_key):
    now = time.monotonic()
    cached = _RESULT_CACHE.get(menu_key)
    if cached and now - cached[0] < _RESULT_CACHE_TTL_SECONDS:
        return [dict(item) for item in cached[1]]

    lock = _RESULT_LOCKS.setdefault(menu_key, asyncio.Lock())
    async with lock:
        now = time.monotonic()
        cached = _RESULT_CACHE.get(menu_key)
        if cached and now - cached[0] < _RESULT_CACHE_TTL_SECONDS:
            return [dict(item) for item in cached[1]]

        items = await _build_uncached(menu_key)
        _RESULT_CACHE[menu_key] = (time.monotonic(), [dict(item) for item in items])
        return [dict(item) for item in items]

async def fetch_content(menu_key):
    return await _build(menu_key)

async def test_connection(menu_key):
    items = await _build(menu_key)
    return json.dumps({"title": items[0]["title"], "body": items[0]["body"]}, ensure_ascii=False, indent=2)
