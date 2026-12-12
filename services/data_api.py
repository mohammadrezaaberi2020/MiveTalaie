"""دریافت داده ساختاریافته؛ پشتیبانی از تنظیمات محیطی و تنظیمات مدیریتی دیتابیس."""
import hashlib, json, logging
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import aiohttp
from config import *
from database import get_api_setting, get_api_profile

logger = logging.getLogger(__name__)

API_DEFAULTS = {
    "weather": (WEATHER_API_URL, WEATHER_API_KEY, WEATHER_API_KEY_PARAM, ""),
    "rates": (RATES_API_URL, RATES_API_KEY, RATES_API_KEY_PARAM, ""),
    "usd": (USD_API_URL, USD_API_KEY, USD_API_KEY_PARAM, ""),
    "gold": (GOLD_API_URL, GOLD_API_KEY, GOLD_API_KEY_PARAM, ""),
}

async def _settings(name):
    row = await get_api_setting(name)
    default = API_DEFAULTS[name]
    if row:
        return {"url": row["url"] or default[0], "secret": row["secret"] or default[1],
                "key_param": row["key_param"] or default[2], "unit": row["unit"] or default[3]}
    return {"url": default[0], "secret": default[1], "key_param": default[2], "unit": default[3]}

def _auth_parts(key_param):
    """Return auth mode and name. Legacy bare names remain query parameters."""
    value=str(key_param or "").strip()
    if value.casefold().startswith("header:"):
        return "header", value.split(":",1)[1].strip()
    if value.casefold() in {"bearer", "authorization:bearer"}:
        return "bearer", "Authorization"
    if value.casefold().startswith("query:"):
        return "query", value.split(":",1)[1].strip()
    if value.casefold().startswith("x-") or value.casefold() in {"authorization", "api-key"}:
        return "header", value
    return "query", value

def _with_key(url, key, key_param, location=""):
    parts=urlsplit(url); query=dict(parse_qsl(parts.query,keep_blank_values=True))
    mode, name = _auth_parts(key_param)
    if key and mode == "query" and name: query[name]=key
    if location:
        query.setdefault("q",location); query.setdefault("units","metric"); query.setdefault("lang","fa")
    return urlunsplit((parts.scheme,parts.netloc,parts.path,urlencode(query),parts.fragment))

async def _request(session, cfg, location=""):
    if not cfg["url"]: raise ValueError("آدرس API تنظیم نشده است")
    target=_with_key(cfg["url"],cfg["secret"],cfg["key_param"],location)
    headers={}
    mode, name = _auth_parts(cfg.get("key_param"))
    if cfg.get("secret") and mode == "header" and name:
        headers[name]=cfg["secret"]
    elif cfg.get("secret") and mode == "bearer":
        headers["Authorization"]="Bearer "+cfg["secret"]
    async with session.get(target,headers=headers,allow_redirects=True) as resp:
        status=resp.status
        raw=await resp.text()
        if status < 200 or status >= 300: raise RuntimeError(f"HTTP {status}: {raw[:250]}")
        try: return json.loads(raw), status
        except json.JSONDecodeError: raise ValueError("پاسخ سرویس JSON معتبر نیست")

def _path(data, dotted):
    value=data
    for part in str(dotted or "").split("."):
        if not part: continue
        if isinstance(value,dict): value=value.get(part)
        elif isinstance(value,list) and part.isdigit() and int(part)<len(value): value=value[int(part)]
        else: return None
    return value

def _find(data, aliases):
    wanted={str(x).casefold() for x in aliases}
    if isinstance(data,dict):
        for k,v in data.items():
            if str(k).casefold() in wanted:
                if isinstance(v,dict):
                    for sub in ("value","price","rate","amount","sell","last","close","price_usd"):
                        if v.get(sub) not in (None,""): return v[sub]
                if v not in (None,""): return v
        for v in data.values():
            got=_find(v,aliases)
            if got not in (None,""): return got
    elif isinstance(data,list):
        for item in data:
            if isinstance(item,dict):
                identity=next((item.get(k) for k in ("key","symbol","code","name","currency","slug","id") if item.get(k)),None)
                if str(identity or "").casefold() in wanted:
                    for k in ("value","price","rate","amount","sell","last","close"):
                        if item.get(k) not in (None,""): return item[k]
            got=_find(item,aliases)
            if got not in (None,""): return got
    return None

def _fmt(v):
    if isinstance(v,(int,float)): return f"{v:,.2f}".rstrip("0").rstrip(".")
    return str(v).strip() if v is not None else ""

def _convert_unit(value, unit):
    """واحد نمایشی؛ برای تبدیل ریال به تومان، در فیلد واحد بنویسید ریال->تومان."""
    if unit == "ریال->تومان":
        try:
            number=float(str(value).replace(",", "").replace("ریال", "").strip())
            return number / 10, "تومان"
        except (TypeError, ValueError):
            return value, "ریال (تبدیل نشد)"
    return value, unit

def _market_text(payloads, kind="market"):
    # payloads: list of (service_name, JSON, unit)
    fields=[("دلار", "usd", USD_VALUE_PATH, ("usd","usd_sell","usd_buy","dollar","dollar_price","price_usd","usd_irr","دلار")),
            ("یورو", "rates", EUR_VALUE_PATH, ("eur","eur_sell","euro","euro_price","price_eur","یورو")),
            ("طلای ۱۸ عیار", "gold", GOLD_18_VALUE_PATH, ("gold_18","gold18","18k","18ayar","gold_18k","geram18","gold_price_18","طلای ۱۸ عیار")),
            ("طلای ۲۴ عیار", "gold", GOLD_24_VALUE_PATH, ("gold_24","gold24","24k","gold_24k","طلای ۲۴ عیار")),
            ("سکه امامی", "gold", COIN_EMAMI_VALUE_PATH, ("emami","coin_emami","sekke_emami","full_coin","imami_coin","سکه امامی"))]
    lines=[]; missing=[]
    if kind == "usd": fields=[fields[0]]
    elif kind == "rates": fields=[fields[1]]
    elif kind == "gold": fields=fields[2:]
    for label, source, path, aliases in fields:
        candidates=[(payload,unit) for name,payload,unit in payloads if name==source or (source=="rates" and name=="rates")]
        if source=="rates": candidates=[(p,u) for _,p,u in payloads]
        val=None; unit=""
        for payload, candidate_unit in candidates:
            val=_path(payload,path) if path else None
            if val in (None, ""): val=_find(payload,aliases)
            if val not in (None, ""):
                unit=candidate_unit; break
        if val is None: missing.append(label)
        else:
            val, display_unit=_convert_unit(val,unit)
            lines.append(f"💰 {label}: {_fmt(val)}{(' '+display_unit) if display_unit else ''}")
    if not lines: raise ValueError("هیچ فیلد نرخ قابل‌شناسایی در پاسخ API پیدا نشد؛ نمونه JSON را در مدیریت API بررسی و مسیر/نام فیلد را تطبیق دهید.")
    if missing: lines.append("\n⚠️ داده دریافت‌نشده: "+"، ".join(missing))
    return "آخرین داده‌های بازار\n"+"\n".join(lines)

def _weather_text(payload, location):
    city=(_path(payload,WEATHER_CITY_PATH) if WEATHER_CITY_PATH else None) or _find(payload,("name","city","city_name")) or location
    temp=(_path(payload,WEATHER_TEMP_PATH) if WEATHER_TEMP_PATH else None) or _find(payload,("temp","temperature","temperature_2m","temp_c","current_temp"))
    desc=(_path(payload,WEATHER_CONDITION_PATH) if WEATHER_CONDITION_PATH else None) or _find(payload,("description","condition","weather_description"))
    feels=(_path(payload,WEATHER_FEELS_LIKE_PATH) if WEATHER_FEELS_LIKE_PATH else None) or _find(payload,("feels_like","apparent_temperature","feelslike_c"))
    humidity=(_path(payload,WEATHER_HUMIDITY_PATH) if WEATHER_HUMIDITY_PATH else None) or _find(payload,("humidity","relative_humidity","relative_humidity_2m"))
    wind=(_path(payload,WEATHER_WIND_PATH) if WEATHER_WIND_PATH else None) or _find(payload,("wind_speed","windspeed","wind_kph","wind_speed_10m","speed"))
    parts=[f"وضعیت فعلی آب‌وهوا در {city}"]
    for label,val,suffix in (("وضعیت",desc,""),("دما",temp," درجه"),("دمای احساسی",feels," درجه"),("رطوبت",humidity,"٪"),("سرعت باد",wind,"")):
        if val not in (None,""): parts.append(f"{label}: {_fmt(val)}{suffix}")
    if len(parts)==1: raise ValueError("در پاسخ هواشناسی فیلد دما یا وضعیت پیدا نشد؛ JSON نمونه را بررسی کنید.")
    return str(city),"🌤 "+"\n".join(parts)

async def test_api(name):
    """تست مستقل API؛ خروجی نمونه بدون نمایش کلید یا URL دارای کلید."""
    if name not in API_DEFAULTS: raise ValueError("شناسه API معتبر نیست")
    cfg=await _settings(name)
    timeout=aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS,connect=8,sock_read=12)
    async with aiohttp.ClientSession(timeout=timeout,headers={"User-Agent":"GoldenFruitNewsBot/3.0"}) as session:
        payload,status=await _request(session,cfg,WEATHER_LOCATION if name=="weather" else "")
    sample=json.dumps(payload,ensure_ascii=False,indent=2)
    if cfg["secret"]:
        sample=sample.replace(cfg["secret"], "[MASKED]")
    return status,sample[:2500]

async def fetch_data_content(kind):
    timeout=aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS,connect=8,sock_read=12)
    async with aiohttp.ClientSession(timeout=timeout,headers={"User-Agent":"GoldenFruitNewsBot/3.0"}) as session:
        if kind=="weather":
            cfg=await _settings("weather")
            try: payload,_=await _request(session,cfg,WEATHER_LOCATION)
            except Exception as exc: raise RuntimeError(f"API آب‌وهوا ناموفق بود: {type(exc).__name__}: {str(exc)[:180]}") from None
            title,body=_weather_text(payload,WEATHER_LOCATION)
        elif kind in {"market","rates","gold","usd"}:
            names=("rates","usd","gold") if kind=="market" else ("usd",) if kind=="usd" else ("rates",) if kind=="rates" else ("gold",)
            payloads=[]; failures=[]; seen_requests={}
            for name in names:
                cfg=await _settings(name)
                if not cfg["url"]: failures.append(f"{name}: آدرس تنظیم نشده"); continue
                # اگر URL و پارامتر/کلید یکسان باشند، یک بار درخواست می‌زنیم.
                signature=(cfg["url"],cfg["secret"],cfg["key_param"])
                try:
                    if signature not in seen_requests:
                        seen_requests[signature]=await _request(session,cfg)
                    data,_=seen_requests[signature]
                    payloads.append((name,data,cfg["unit"]))
                except Exception as exc:
                    failures.append(f"{name}: {type(exc).__name__} - {str(exc)[:120]}")
                    logger.warning("API %s failed: %s",name,type(exc).__name__)
            if not payloads: raise RuntimeError("هیچ API بازار پاسخ معتبر نداد. "+" | ".join(failures))
            title={"usd":"آخرین نرخ دلار", "rates":"آخرین نرخ ارز", "gold":"آخرین قیمت طلا و سکه"}.get(kind, "آخرین نرخ ارز و طلا")
            body=_market_text(payloads, kind)
            if failures: body+="\n\n⚠️ سرویس‌های ناموفق:\n"+"\n".join(failures)
        else: raise ValueError("نوع داده API پشتیبانی نمی‌شود")
    stamp=datetime.now(timezone.utc).isoformat(timespec="minutes")
    item_id=hashlib.sha256(f"{kind}|{stamp}|{body}".encode()).hexdigest()
    return [{"title":title,"body":body,"image_url":"","image_bytes":None,"source_key":f"data-api:{kind}","source_item_id":item_id,"source_type":"data_api","source_date":stamp,"skip_ai":True}]


async def fetch_profile_content(profile_id):
    """خواندن API سفارشی بر اساس مسیرهای JSON که مدیر تعریف کرده است."""
    profile = await get_api_profile(profile_id)
    if not profile:
        raise ValueError("پروفایل API انتخاب‌شده وجود ندارد.")
    timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS, connect=8, sock_read=12)
    headers = {"User-Agent": "GoldenFruitNewsBot/3.0"}
    auth = (profile.get("auth") or "none").strip()
    if auth.startswith("header:"):
        headers[auth.split(":", 1)[1].strip()] = profile.get("secret") or ""
    elif auth == "bearer":
        headers["Authorization"] = "Bearer " + (profile.get("secret") or "")
    elif auth.startswith("query:") and profile.get("secret"):
        profile["url"] = _with_key(profile["url"], profile["secret"], auth)
    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        async with session.get(profile["url"], allow_redirects=True) as resp:
            raw = await resp.text()
            if resp.status < 200 or resp.status >= 300:
                raise RuntimeError(f"HTTP {resp.status}: {raw[:250]}")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                raise ValueError("پاسخ API انتخاب‌شده JSON معتبر نیست.")
    try:
        mapping = json.loads(profile.get("field_map_json") or "{}")
    except json.JSONDecodeError:
        raise ValueError("تعریف مسیرهای JSON این API معتبر نیست.")
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("برای این API هنوز مسیر فیلدهای JSON تعریف نشده است.")
    values = {}
    missing = []
    for placeholder, path in mapping.items():
        value = _path(payload, str(path))
        if value in (None, ""):
            missing.append(str(placeholder))
        else:
            values[str(placeholder)] = _fmt(value) + ((" " + str(profile.get("unit")).strip()) if profile.get("unit") else "")
    if not values:
        raise ValueError("هیچ‌یک از مسیرهای تعریف‌شده در پاسخ API پیدا نشد.")
    body = "\n".join(f"{key}: {value}" for key, value in values.items())
    if missing:
        body += "\n⚠️ فیلدهای ناموجود در پاسخ API: " + "، ".join(missing)
    title = profile.get("name") or "داده API"
    content = {"title": title, "body": body, "image_url": "", "image_bytes": None,
               "source_key": f"api-profile:{profile_id}", "source_item_id": hashlib.sha256((str(profile_id)+json.dumps(values,ensure_ascii=False)).encode()).hexdigest(),
               "source_type": "data_api", "source_date": datetime.now(timezone.utc).isoformat(timespec="minutes"),
               "skip_ai": True}
    content.update(values)
    return [content]
