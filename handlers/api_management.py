"""انتخاب و آزمایش سرویس‌های API از پیش تعریف‌شده؛ کلیدها فقط روی سرور نگهداری می‌شوند."""
import html
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from config import ARZDIGITAL_API_KEY, WEATHER_API_KEY, WEATHER_LOCATION
from database import save_post_config, get_post_config
from services.external_apis import test_provider

CATEGORY_LABELS = {
    "rates_gold": "نرخ ارز و طلا",
    "crypto_prices": "رمزارزها",
    "weather_status": "وضعیت آب‌وهوا",
}
PROVIDERS = {
    "rates_gold": ("arzdigital", "ارزدیجیتال"),
    "crypto_prices": ("arzdigital", "ارزدیجیتال"),
    "weather_status": ("openweather", "OpenWeather"),
}

def _keyboard(menu_key):
    provider_id, provider_name = PROVIDERS[menu_key]
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🧪 آزمایش اتصال " + provider_name, callback_data=f"api_provider_test_{provider_id}")],
        [InlineKeyboardButton("✅ انتخاب " + provider_name + " برای این منو", callback_data=f"api_provider_select_{provider_id}")],
        [InlineKeyboardButton("🚫 بدون استفاده از API", callback_data="api_no_use")],
        [InlineKeyboardButton("🔙 بازگشت به تنظیمات منو", callback_data="back_to_post_view")],
    ])

async def open_menu(update, context):
    q = update.callback_query
    await q.answer()
    await q.edit_message_text(
        "🔌 <b>مدیریت سرویس‌های API</b>\n\n"
        "مدیریت API فقط از داخل سه منوی نرخ ارز و طلا، رمزارزها و وضعیت آب‌وهوا انجام می‌شود.",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 منوی اصلی", callback_data="back_to_main")]]),
        parse_mode="HTML",
    )

async def open_for_menu(update, context, menu_key):
    q = update.callback_query
    if menu_key not in PROVIDERS:
        await q.answer("این منو سرویس API ندارد.", show_alert=True)
        return
    context.user_data["api_menu_target"] = menu_key
    provider_id, provider_name = PROVIDERS[menu_key]
    if provider_id == "arzdigital":
        configured = bool(ARZDIGITAL_API_KEY)
        description = "یک اتصال مشترک برای ارز، طلا، سکه و رمزارزها"
        env_name = "ARZDIGITAL_API_KEY"
    else:
        configured = bool(WEATHER_API_KEY)
        description = f"وضعیت فعلی آب‌وهوا برای شهر {WEATHER_LOCATION}"
        env_name = "OPENWEATHER_API_KEY"
    status = "✅ کلید روی سرور تنظیم شده" if configured else f"⚠️ کلید {env_name} در فایل .env تنظیم نشده"
    await q.answer()
    await q.edit_message_text(
        f"🔌 <b>{html.escape(CATEGORY_LABELS[menu_key])}</b>\n\n"
        f"سرویس: <b>{provider_name}</b>\n{description}\n{status}\n\n"
        "ابتدا اتصال را آزمایش کن و سپس سرویس را برای این منو انتخاب کن.",
        reply_markup=_keyboard(menu_key),
        parse_mode="HTML",
    )

async def test_provider_callback(update, context, provider_id):
    q = update.callback_query
    menu_key = context.user_data.get("api_menu_target")
    if menu_key not in PROVIDERS or PROVIDERS[menu_key][0] != provider_id:
        await q.answer("سرویس با منوی انتخاب‌شده مطابقت ندارد.", show_alert=True)
        return
    await q.answer("در حال آزمایش اتصال...")
    try:
        sample = await test_provider(provider_id, menu_key)
        message = "✅ <b>اتصال موفق بود.</b>\n\n<pre>" + html.escape(sample[:2500]) + "</pre>"
    except Exception as exc:
        message = "⚠️ <b>آزمایش اتصال ناموفق بود.</b>\n<code>" + html.escape(str(exc)[:800]) + "</code>"
    await q.edit_message_text(message, reply_markup=_keyboard(menu_key), parse_mode="HTML")

async def select_provider(update, context, provider_id):
    q = update.callback_query
    menu_key = context.user_data.get("api_menu_target")
    if menu_key not in PROVIDERS or PROVIDERS[menu_key][0] != provider_id:
        await q.answer("سرویس با منوی انتخاب‌شده مطابقت ندارد.", show_alert=True)
        return
    await save_post_config(menu_key, api_profile_id="provider:" + provider_id)
    from services.scheduler import refresh_menu_job
    await refresh_menu_job(context.application.job_queue, menu_key)
    context.user_data.pop("api_menu_target", None)
    await q.answer("سرویس برای این منو انتخاب شد.")
    from handlers.menus import show_config_view
    await show_config_view(q, await get_post_config(menu_key), menu_key)

async def choose_no_api(update, context):
    q = update.callback_query
    menu_key = context.user_data.get("api_menu_target")
    if menu_key not in PROVIDERS:
        await q.answer("منوی مقصد مشخص نیست.", show_alert=True)
        return
    await save_post_config(menu_key, api_profile_id="")
    from services.scheduler import refresh_menu_job
    await refresh_menu_job(context.application.job_queue, menu_key)
    context.user_data.pop("api_menu_target", None)
    await q.answer("استفاده از API غیرفعال شد.")
    from handlers.menus import show_config_view
    await show_config_view(q, await get_post_config(menu_key), menu_key)
