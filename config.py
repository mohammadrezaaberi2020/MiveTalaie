"""تنظیمات برنامه؛ مقادیر محرمانه فقط از محیط یا فایل .env خوانده می‌شوند."""

import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
STATIC_PASSWORD = os.getenv("STATIC_PASSWORD", "")

# فهرست شناسه‌های عددی مجاز، با کاما جدا شوند؛ برای مثال: 123456789,987654321
_raw_authorized_ids = os.getenv("AUTHORIZED_USER_IDS", "")
_authorized_id_parts = [value.strip() for value in _raw_authorized_ids.split(",") if value.strip()]
_invalid_authorized_ids = [value for value in _authorized_id_parts if not value.isdigit()]
AUTHORIZED_USER_IDS = {int(value) for value in _authorized_id_parts if value.isdigit()}

CHANNEL_ID = os.getenv("CHANNEL_ID", "").strip()
CHANNEL_WATERMARK = os.getenv("CHANNEL_WATERMARK", "").strip()
# امضای قابل نمایش در انتهای پست؛ مثلاً @YourChannel
CHANNEL_SIGNATURE = os.getenv("CHANNEL_SIGNATURE", "").strip()
DB_PATH = os.getenv("DB_PATH", "bot_data.db").strip() or "bot_data.db"
# تنظیمات سرویس هوش مصنوعی؛ پشتیبانی از OpenAI و سرویس‌های سازگار
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
AI_API_KEY = os.getenv("AI_API_KEY", "").strip() or OPENAI_API_KEY
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
AI_MODEL = os.getenv("AI_MODEL", "gpt-4o-mini").strip()

# مشخصات اپلیکیشن MTProto؛ تا زمان تنظیم روی سرور می‌توانند خالی/ستاره باشند.
_raw_api_id = os.getenv("API_ID", "").strip()
API_ID = int(_raw_api_id) if _raw_api_id.isdigit() else None
API_HASH = os.getenv("API_HASH", "").strip()
if API_HASH in {"********", "*", "CHANGE_ME", "PASTE_API_HASH_HERE"}:
    API_HASH = ""
TELETHON_SESSION = os.getenv("TELETHON_SESSION", "sessions/news_reader").strip() or "sessions/news_reader"
SOURCE_MAX_AGE_HOURS = int(os.getenv("SOURCE_MAX_AGE_HOURS", "72"))

# APIهای داده ساختاریافته؛ آدرس و کلید هر سرویس جداگانه قابل تنظیم است.
WEATHER_API_URL = os.getenv("WEATHER_API_URL", "").strip()
WEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "").strip() or os.getenv("WEATHER_API_KEY", "").strip()
WEATHER_API_KEY_PARAM = os.getenv("WEATHER_API_KEY_PARAM", "appid").strip() or "appid"
WEATHER_LOCATION = os.getenv("WEATHER_LOCATION", "TEHRAN").strip() or "TEHRAN"
ARZDIGITAL_API_KEY = os.getenv("ARZDIGITAL_API_KEY", "").strip()
RATES_API_URL = os.getenv("RATES_API_URL", "").strip()
RATES_API_KEY = os.getenv("RATES_API_KEY", "").strip()
RATES_API_KEY_PARAM = os.getenv("RATES_API_KEY_PARAM", "api_key").strip() or "api_key"
USD_API_URL = os.getenv("USD_API_URL", "").strip()
USD_API_KEY = os.getenv("USD_API_KEY", "").strip()
USD_API_KEY_PARAM = os.getenv("USD_API_KEY_PARAM", "api_key").strip() or "api_key"
GOLD_API_URL = os.getenv("GOLD_API_URL", "").strip()
GOLD_API_KEY = os.getenv("GOLD_API_KEY", "").strip()
GOLD_API_KEY_PARAM = os.getenv("GOLD_API_KEY_PARAM", "api_key").strip() or "api_key"
API_TIMEOUT_SECONDS = max(5, min(60, int(os.getenv("API_TIMEOUT_SECONDS", "20"))))

# مسیرهای اختیاری فیلدهای JSON؛ برای سازگار کردن APIهایی با ساختار متفاوت.
WEATHER_CITY_PATH = os.getenv("WEATHER_CITY_PATH", "").strip()
WEATHER_TEMP_PATH = os.getenv("WEATHER_TEMP_PATH", "").strip()
WEATHER_FEELS_LIKE_PATH = os.getenv("WEATHER_FEELS_LIKE_PATH", "").strip()
WEATHER_CONDITION_PATH = os.getenv("WEATHER_CONDITION_PATH", "").strip()
WEATHER_HUMIDITY_PATH = os.getenv("WEATHER_HUMIDITY_PATH", "").strip()
WEATHER_WIND_PATH = os.getenv("WEATHER_WIND_PATH", "").strip()
WEATHER_PRESSURE_PATH = os.getenv("WEATHER_PRESSURE_PATH", "").strip()
USD_VALUE_PATH = os.getenv("USD_VALUE_PATH", "").strip()
EUR_VALUE_PATH = os.getenv("EUR_VALUE_PATH", "").strip()
GOLD_18_VALUE_PATH = os.getenv("GOLD_18_VALUE_PATH", "").strip()
GOLD_24_VALUE_PATH = os.getenv("GOLD_24_VALUE_PATH", "").strip()
COIN_EMAMI_VALUE_PATH = os.getenv("COIN_EMAMI_VALUE_PATH", "").strip()

TIMEZONE = os.getenv("TIMEZONE", "Asia/Tehran").strip() or "Asia/Tehran"

# اتصال سه پیام‌رسان ایرانی؛ مقصد هر سرویس یک کانال مستقل است.
EITAA_BOT_TOKEN = os.getenv("EITAA_BOT_TOKEN", "").strip()
EITAA_CHANNEL_ID = os.getenv("EITAA_CHANNEL_ID", "").strip()
EITAA_API_BASE_URL = os.getenv("EITAA_API_BASE_URL", "https://eitaayar.ir/api").strip().rstrip("/")
RUBIKA_BOT_TOKEN = os.getenv("RUBIKA_BOT_TOKEN", "").strip()
RUBIKA_CHANNEL_ID = os.getenv("RUBIKA_CHANNEL_ID", "").strip()
RUBIKA_API_BASE_URL = os.getenv("RUBIKA_API_BASE_URL", "https://botapi.rubika.ir/v3").strip().rstrip("/")
BALE_BOT_TOKEN = os.getenv("BALE_BOT_TOKEN", "").strip()
BALE_CHANNEL_ID = os.getenv("BALE_CHANNEL_ID", "").strip()
BALE_API_BASE_URL = os.getenv("BALE_API_BASE_URL", "https://tapi.bale.ai/bot").strip().rstrip("/")

MESSENGER_CONFIG = {
    "eitaa": {"title": "ایتا", "token": EITAA_BOT_TOKEN, "chat_id": EITAA_CHANNEL_ID},
    "rubika": {"title": "روبیکا", "token": RUBIKA_BOT_TOKEN, "chat_id": RUBIKA_CHANNEL_ID},
    "bale": {"title": "بله", "token": BALE_BOT_TOKEN, "chat_id": BALE_CHANNEL_ID},
}

def is_messenger_configured(provider: str) -> bool:
    item = MESSENGER_CONFIG.get(provider)
    return bool(item and item.get("token") and item.get("chat_id"))


def validate_config() -> None:
    """پیش از روشن‌شدن برنامه، تنظیمات امنیتی ضروری را بررسی می‌کند."""
    missing = []
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        missing.append("BOT_TOKEN")
    if not STATIC_PASSWORD or STATIC_PASSWORD == "1234":
        missing.append("STATIC_PASSWORD")
    if len(STATIC_PASSWORD) < 12:
        missing.append("STATIC_PASSWORD (حداقل ۱۲ کاراکتر)")
    if not AUTHORIZED_USER_IDS:
        missing.append("AUTHORIZED_USER_IDS")
    if _invalid_authorized_ids:
        missing.append("AUTHORIZED_USER_IDS (فقط شناسه‌های عددی و جداشده با کاما)")
    try:
        ZoneInfo(TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        missing.append("TIMEZONE (شناسه منطقه زمانی معتبر، مانند Asia/Tehran)")

    if missing:
        raise RuntimeError(
            "تنظیمات ضروری یا امن نیستند: " + ", ".join(missing)
            + " | فایل .env را طبق .env.example تکمیل کنید."
        )


# ================= منوهای اصلی =================
MAIN_MENU_ITEMS = [
    ("📰 اخبار و رویدادها", "news_events"),
    ("📊 اخبار بازار", "market_news"),
    ("🌾 اخبار کشاورزی", "agri_news"),
    ("🛒 اخبار تجاری", "trade_news"),
    ("👥 فعالان بازار", "market_actors"),
    ("📝 گزارش و مصاحبه", "report_interview"),
    ("⚡ اخبار فوری", "breaking_news"),
    ("💰 نرخ ارز و طلا", "rates_gold"),
    ("🪙 رمزارزها", "crypto_prices"),
    ("📹 ویدئوهای اینستاگرام", "instagram_video"),
    ("🌤️ وضعیت آب‌وهوا", "weather_status"),
]

FILTER_MENU_ITEM = ("🔍 فیلتر توصیفی", "open_filter_menu")

TIME_OPTIONS = [(f"{hour:02d}:00", f"{hour:02d}:00") for hour in range(24)]
