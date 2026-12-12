"""نمایش و جابه‌جایی بین منوهای اصلی و تنظیمات هر بخش."""

import html
from telegram import Update
from telegram.ext import ContextTypes
from config import MAIN_MENU_ITEMS
from database import get_post_config, get_all_post_configs
from keyboards import get_main_menu, get_post_view_menu, get_filter_menu, get_quick_post_menu, get_setup_menu

VALID_MENU_KEYS = {key for _, key in MAIN_MENU_ITEMS}


def menu_display_name(key: str) -> str:
    return next((label for label, item_key in MAIN_MENU_ITEMS if item_key == key), key)



def template_help(menu_key: str) -> str:
    """راهنمای متغیرهای قابل استفاده در قالب هر منوی API."""
    guides = {
        "rates_gold": (
            "متغیرهای نرخ ارز و طلا:\\n"
            "{eur} {usd} {usdt} {gbp} {aed} {cny} {try_} {kwd}\\n"
            "{gold18} {emami} {full_bahar} {half_coin} {quarter_coin} {gram_coin}\\n"
            "همه قیمت‌ها به تومان هستند؛ {rates_updated_at} زمان دریافت داده است."
        ),
        "crypto_prices": (
            "متغیرهای رمزارز:\\n"
            "{crypto_list} فهرست کامل رمزارزهای دریافت‌شده را نمایش می‌دهد.\\n"
            "برای هر رمزارز، متغیر نماد آن نیز قابل استفاده است؛ مثل {btc} و {eth}.\\n"
            "قیمت‌ها فقط به تومان نمایش داده می‌شوند."
        ),
        "weather_status": (
            "متغیرهای آب‌وهوا:\\n"
            "{city} {weather_description} {temperature} {feels_like}\\n"
            "{humidity} {pressure} {wind_speed}\\n"
            "دما بر حسب سانتی‌گراد، فشار بر حسب hPa و سرعت باد بر حسب متر بر ثانیه است."
        ),
    }
    return guides.get(menu_key, "")


def has_any_saved_setting(config: dict | None) -> bool:
    """ردیف خالیِ باقی‌مانده از نسخه‌های قبلی، تنظیم واقعی محسوب نمی‌شود."""
    if not config:
        return False
    meaningful = (
        "template", "schedule_time", "source", "photo_file_id",
        "api_profile_id", "filter_prompt",
    )
    if any(config.get(field) not in (None, "") for field in meaningful):
        return True
    if config.get("photo_enabled") in (0, False):
        return True
    if config.get("selection_mode") not in (None, "", "latest"):
        return True
    return False


def format_config_view(config: dict, menu_key: str) -> str:
    name = html.escape(menu_display_name(menu_key))
    template_value = config.get("template")
    template = html.escape(template_value) if template_value else "➖ تنظیم نشده"
    schedule_value = config.get("schedule_time")
    schedule = html.escape(schedule_value) if schedule_value else "➖ تنظیم نشده"
    source_value = config.get("source")
    source = html.escape(source_value) if source_value else "➖ تنظیم نشده"
    selection_mode = (
        "محبوب‌ترین خبر" if config.get("selection_mode") == "popular"
        else "جدیدترین خبر (پیش‌فرض)" if config.get("selection_mode") == "latest"
        else "➖ تنظیم نشده"
    )
    if config.get("photo_enabled") in (0, False):
        photo = "🚫 غیرفعال — پست بدون عکس"
    elif config.get("photo_file_id"):
        photo = "✅ فعال و تصویر ثبت شده"
    elif config.get("photo_enabled") in (1, True):
        photo = "⚠️ فعال، اما تصویر تنظیم نشده"
    else:
        photo = "➖ تنظیم نشده"
    api_id = config.get("api_profile_id")
    api_labels = {"provider:arzdigital": "ارزدیجیتال", "provider:openweather": "OpenWeather"}
    api_status = (f"✅ {api_labels.get(str(api_id), 'پروفایل شماره ' + str(api_id))}" if api_id else "➖ انتخاب نشده")
    configured = sum(bool(config.get(k)) for k in ("template", "schedule_time", "source"))
    return (
        f"📌 <b>{name}</b>\n"
        f"وضعیت تنظیمات: <b>{configured} از ۳ مورد اصلی ثبت شده</b>\n\n"
        f"📝 <b>قالب:</b>\n<pre>{template[:2500]}</pre>\n"
        f"⏰ <b>زمان‌بندی:</b> {schedule}\n"
        f"🎯 <b>روش انتخاب:</b> {selection_mode}\n"
        f"🔗 <b>منبع:</b> {source[:1500]}\n"
        f"🔌 <b>پروفایل API:</b> {api_status}\n"
        f"🖼️ <b>ارسال عکس:</b> {photo}"
    )


async def show_config_view(target, config: dict, menu_key: str):
    await target.edit_message_text(
        format_config_view(config, menu_key),
        reply_markup=get_post_view_menu(),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def back_to_main(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    for key in ("state", "current_menu", "current_filter", "pending_config", "api_menu_target", "api_profile_state", "template_edit_menu_key"):
        context.user_data.pop(key, None)
    context.user_data["current_view"] = "main"
    await query.edit_message_text("👋 منوی اصلی را انتخاب کنید:", reply_markup=get_main_menu())


async def open_menu_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    menu_key = (query.data or "").removeprefix("menu_")
    if menu_key not in VALID_MENU_KEYS:
        await query.edit_message_text("این منو معتبر نیست.", reply_markup=get_main_menu())
        return

    context.user_data["current_menu"] = menu_key
    context.user_data["current_view"] = "main"
    context.user_data.pop("current_filter", None)
    context.user_data.pop("pending_config", None)
    context.user_data.pop("state", None)
    context.user_data.pop("template_edit_menu_key", None)
    config = await get_post_config(menu_key)

    if has_any_saved_setting(config):
        await show_config_view(query, config, menu_key)
        return

    # ردیف خالیِ قدیمی نباید کاربر را از ویزارد مرحله‌به‌مرحله عبور دهد.
    context.user_data["state"] = "template_create"
    context.user_data["pending_config"] = {}
    name = html.escape(menu_display_name(menu_key))
    default_template = "📰 {title}\n\n{body}"
    if menu_key == "agri_news":
        default_template += "\n\n#اخبار_کشاورزی\n#کشاورزی_مدیا"
    await query.edit_message_text(
        f"🆕 <b>ایجاد تنظیمات {name}</b>\n\n"
        "📝 لطفاً قالب اختصاصی همین منو را ارسال کنید.\n\n"
        "قالب پیشنهادی (قابل ویرایش):\n"
        f"<pre>{html.escape(default_template)}</pre>\n\n"
        + (f"<b>راهنمای متغیرها</b>\n{html.escape(template_help(menu_key))}\n\n" if template_help(menu_key) else "")
        + "این قالب فقط برای همین منو ذخیره می‌شود؛ قالب منوهای دیگر تغییر نمی‌کند.\n"
        "عنوان به‌صورت خودکار Bold می‌شود.\n"
        "منبع را بعداً می‌توانید از نوع کانال، API خبر، آب‌وهوا (data:weather) یا بازار (data:market) تنظیم کنید.",
        reply_markup=get_setup_menu(),
        parse_mode="HTML",
    )


async def back_to_post_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.pop("state", None)
    menu_key = context.user_data.get("current_menu")
    if menu_key not in VALID_MENU_KEYS:
        await query.edit_message_text("ابتدا یک بخش خبری را از منوی اصلی انتخاب کنید.", reply_markup=get_main_menu())
        return
    config = await get_post_config(menu_key)
    if has_any_saved_setting(config):
        await show_config_view(query, config, menu_key)
    else:
        await query.edit_message_text("هنوز تنظیماتی برای این بخش ثبت نشده است.", reply_markup=get_main_menu())


async def open_filter_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.pop("state", None)
    context.user_data.pop("current_menu", None)
    context.user_data.pop("current_filter", None)
    context.user_data["current_view"] = "filter"
    await query.edit_message_text(
        "🔍 <b>فیلتر توصیفی</b> — یک بخش را انتخاب کنید:",
        reply_markup=get_filter_menu(),
        parse_mode="HTML",
    )


async def show_schedules(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """نمایش وضعیت زمان‌بندی و فیلتر توصیفی تمام منوها."""
    query = update.callback_query
    await query.answer()
    configs = await get_all_post_configs()
    by_key = {item["menu_key"]: item for item in configs}
    sections = ["📅 <b>برنامه‌ریزی‌های ثبت‌شده</b>", "وضعیت زمان‌بندی و فیلتر توصیفی همه بخش‌ها:\n"]
    for label, key in MAIN_MENU_ITEMS:
        config = by_key.get(key) or {}
        has_schedule = bool(config.get("schedule_time"))
        photo_ok = (not bool(config.get("photo_enabled", 1))) or bool(config.get("photo_file_id"))
        complete = all(config.get(field) for field in ("template", "schedule_time", "source")) and photo_ok
        if complete:
            schedule_status = f"✅ فعال — {html.escape(config['schedule_time'])}"
        elif has_schedule:
            missing = []
            for field, title in (("template", "قالب"), ("source", "منبع")):
                if not config.get(field):
                    missing.append(title)
            if bool(config.get("photo_enabled", 1)) and not config.get("photo_file_id"):
                missing.append("تصویر (ارسال عکس فعال است)")
            schedule_status = "⚠️ ناقص — " + "، ".join(missing)
        else:
            schedule_status = "➖ زمان‌بندی ثبت نشده"
        filter_status = "✅ تنظیم شده" if config.get("filter_prompt") else "➖ تنظیم نشده"
        sections.append(
            f"<b>{html.escape(label)}</b>\n"
            f"  ⏰ زمان‌بندی: {schedule_status}\n"
            f"  🔍 فیلتر توصیفی: {filter_status}"
        )
    await query.edit_message_text(
        "\n\n".join(sections),
        reply_markup=(get_filter_menu() if context.user_data.get("current_view") == "filter" else get_main_menu()),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def open_quick_post_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.pop("state", None)
    await query.edit_message_text(
        "⚡ <b>پست سریع</b>\nبخش موردنظر را انتخاب کنید؛ انتشار بدون توجه به ساعت زمان‌بندی اجرا می‌شود.",
        reply_markup=get_quick_post_menu(),
        parse_mode="HTML",
    )
