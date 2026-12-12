"""دریافت وضعیت فعلی آب‌وهوا از OpenWeather؛ شهر از WEATHER_LOCATION خوانده می‌شود."""
import hashlib
import json
from datetime import datetime, timezone

import aiohttp

from config import WEATHER_API_KEY, WEATHER_LOCATION, API_TIMEOUT_SECONDS

URL = "https://api.openweathermap.org/data/2.5/weather"

async def _fetch():
    if not WEATHER_API_KEY:
        raise RuntimeError("متغیر OPENWEATHER_API_KEY در فایل .env سرور تنظیم نشده است.")
    timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS, connect=8, sock_read=12)
    params = {"q": WEATHER_LOCATION, "appid": WEATHER_API_KEY, "units": "metric", "lang": "fa"}
    async with aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": "MiveTalaeiBot/1.0"}) as session:
        async with session.get(URL, params=params) as response:
            raw = await response.text()
            if response.status < 200 or response.status >= 300:
                try:
                    detail = json.loads(raw).get("message", "")
                except (TypeError, ValueError):
                    detail = ""
                raise RuntimeError(f"OpenWeather HTTP {response.status}: {str(detail or 'خطای سرویس')[:180]}")
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                raise RuntimeError("پاسخ OpenWeather، JSON معتبر نیست.") from None

async def _build():
    payload = await _fetch()
    main = payload.get("main") or {}
    weather = (payload.get("weather") or [{}])[0]
    wind = payload.get("wind") or {}
    city = payload.get("name") or WEATHER_LOCATION
    parts = [
        f"🌤 وضعیت فعلی آب‌وهوا در {city}",
        f"وضعیت: {weather.get('description', 'نامشخص')}",
    ]
    for label, value, suffix in (
        ("دما", main.get("temp"), " درجه سانتی‌گراد"),
        ("دمای احساسی", main.get("feels_like"), " درجه"),
        ("رطوبت", main.get("humidity"), "٪"),
        ("فشار هوا", main.get("pressure"), " hPa"),
        ("سرعت باد", wind.get("speed"), " متر بر ثانیه"),
    ):
        if value is not None:
            parts.append(f"{label}: {value}{suffix}")
    body = "\n".join(parts)
    template_values = {
        "city": city,
        "weather_description": weather.get("description") or "نامشخص",
        "temperature": main.get("temp") if main.get("temp") is not None else "ناموجود",
        "feels_like": main.get("feels_like") if main.get("feels_like") is not None else "ناموجود",
        "humidity": main.get("humidity") if main.get("humidity") is not None else "ناموجود",
        "pressure": main.get("pressure") if main.get("pressure") is not None else "ناموجود",
        "wind_speed": wind.get("speed") if wind.get("speed") is not None else "ناموجود",
    }
    stamp = datetime.now(timezone.utc).isoformat(timespec="minutes")
    item_id = hashlib.sha256((city + "|" + stamp + "|" + body).encode()).hexdigest()
    return [{
        "title": f"آب‌وهوای فعلی {city}", "body": body, "image_url": "", "image_bytes": None,
        "source_key": "provider:openweather:weather", "source_item_id": item_id,
        "source_type": "data_api", "source_date": stamp, "skip_ai": True,
        **template_values,
    }]

async def fetch_content():
    return await _build()

async def test_connection():
    items = await _build()
    return json.dumps({"title": items[0]["title"], "body": items[0]["body"]}, ensure_ascii=False, indent=2)
