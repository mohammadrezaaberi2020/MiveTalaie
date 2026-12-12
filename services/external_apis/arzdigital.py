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
    ("usdt", "تتر", "coin", ("tether", "tether-usdt"), ("usdt", "tether", "تتر")),
    ("gbp", "پوند انگلیس", "fiat", ("pound-sterling",), ("gbp", "pound sterling", "پوند انگلیس")),
    ("aed", "درهم امارات", "fiat", ("united-arab-emirates-dirham", "uae-dirham"), ("aed", "united arab emirates dirham", "درهم امارات", "درهم امارات متحده عربی")),
    ("cny", "یوان چین", "fiat", ("chinese-yuan", "yuan-renminbi"), ("cny", "chinese yuan", "yuan renminbi", "یوان چین", "یوآن چین")),
    ("try_", "لیر ترکیه", "fiat", ("turkish-lira",), ("try", "turkish lira", "لیر ترکیه")),
    ("kwd", "دینار کویت", "fiat", ("kuwaiti-dinar",), ("kwd", "kuwaiti dinar", "دینار کویت")),
    ("gold18", "طلای ۱۸ عیار", "commodity", ("gold-gerami-18",), ("gold-gerami-18", "18k", "18 karat", "طلای ۱۸ عیار", "طلای ۱۸")),
    ("emami", "سکه امامی", "commodity", ("emami-gold",), ("emami-gold", "emami", "سکه امامی")),
    ("full_bahar", "سکه بهار آزادی", "commodity", ("azadi-gold-full",), ("azadi-gold-full", "سکه تمام بهار آزادی", "تمام بهار آزادی", "سکه بهار آزادی")),
    ("half_coin", "نیم‌سکه", "commodity", ("azadi-gold-half",), ("azadi-gold-half", "نیم سکه", "نیم‌سکه")),
    ("quarter_coin", "ربع‌سکه", "commodity", ("azadi-gold-quarter",), ("azadi-gold-quarter", "ربع سکه", "ربع‌سکه")),
    ("gram_coin", "سکه گرمی", "commodity", ("azadi-gold-gram", "gold-gram-coin"), ("azadi-gold-gram", "gold gram coin", "gram coin", "سکه گرمی")),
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
    fiat, commodity, coins = await asyncio.gather(
        _list_assets(session, "fiat"),
        _list_assets(session, "commodity"),
        _list_assets(session, "coin"),
    )
    resolved = {}
    missing = []
    for target in TARGETS:
        asset_type = target[2]
        catalog = {"fiat": fiat, "commodity": commodity, "coin": coins}[asset_type]
        asset = _find_target(catalog, target)
        if asset:
            resolved[target[0]] = asset
        else:
            missing.append(target[0])
    if not resolved:
        raise RuntimeError("هیچ‌یک از دارایی‌های موردنیاز در فهرست فعلی ArzDigital پیدا نشد.")
    return resolved, missing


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
            resolved, missing_keys = await _resolve_market_assets(session)
            assets = [resolved[key] for key, *_ in TARGETS if key in resolved]
            labels = {resolved[key]["slug"]: label for key, label, *_ in TARGETS if key in resolved}
        elif menu_key == "crypto_prices":
            assets = await _crypto_assets(session)
            labels = {
                item["slug"]: item.get("display_name") or item.get("name") or item.get("symbol") or item["slug"]
                for item in assets
            }
            resolved = {}
            missing_keys = []
        else:
            raise ValueError("منوی ArzDigital معتبر نیست.")

        prices = await _prices(session, assets) if assets else {}

    lines = []
    template_values = {}
    if menu_key == "rates_gold":
        for key, label, *_ in TARGETS:
            if key not in resolved:
                template_values[key] = "ناموجود"
                lines.append(f"• {label}: دارایی در فهرست API پیدا نشد")

    market_values = {}
    for asset in assets:
        slug = asset["slug"]
        item = prices.get(slug)
        label = labels.get(slug) or asset.get("display_name") or asset.get("name") or slug
        if not isinstance(item, dict):
            value = "ناموجود"
        else:
            price_irt = item.get("price_irt")
            value = f"{_fmt(price_irt)} تومان" if price_irt is not None else "ناموجود"

        if menu_key == "rates_gold":
            target_key = next((key for key, *_ in TARGETS if resolved.get(key, {}).get("slug") == slug), None)
            if target_key:
                market_values[target_key] = value
        else:
            symbol = str(asset.get("symbol") or "").strip().lower()
            if symbol and symbol.isascii() and symbol.replace("_", "").isalnum():
                template_values[symbol] = value
            if isinstance(item, dict) and item.get("change_irt_24h") is not None:
                value += f" | تغییر ۲۴ساعته: {float(item.get('change_irt_24h')):+.2f}٪"
            lines.append(f"• {label}: {value}")

    if menu_key == "rates_gold":
        lines = []
        for key, label, *_ in TARGETS:
            value = market_values.get(key, "ناموجود")
            template_values[key] = value
            lines.append(f"• {label}: {value}")

    title = "آخرین نرخ ارز و طلا" if menu_key == "rates_gold" else "قیمت رمزارزها"
    body = title + "\n" + "\n".join(lines)
    if menu_key == "crypto_prices":
        template_values["crypto_list"] = "\n".join(lines)
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    template_values["rates_updated_at"] = stamp
    item_id = hashlib.sha256((menu_key + "|" + stamp + "|" + body).encode()).hexdigest()
    return [{
        "title": title, "body": body, "image_url": "", "image_bytes": None,
        "source_key": "provider:arzdigital:" + menu_key, "source_item_id": item_id,
        "source_type": "data_api", "source_date": stamp, "skip_ai": True,
        **template_values,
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
