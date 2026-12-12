"""نمایش و جابه‌جایی بین منوهای اصلی و تنظیمات هر بخش."""

import html
from telegram import Update
from telegram.ext import ContextTypes
from config import MAIN_MENU_ITEMS
from database import get_post_config, get_all_post_configs
from keyboards import get_main_menu, get_post_view_menu, get_filter_menu, get_quick_post_menu

VALID_MENU_KEYS = {key for _, key in MAIN_MENU_ITEMS}


def menu_display_name(key: str) -> str:
    return next((label for label, item_key in MAIN_MENU_ITEMS if item_key == key), key)


def format_config_view(config: dict, menu_key: str) -> str:
    name = html.escape(menu_display_name(menu_key))
    template = html.escape(config.get("template") or "—")
    schedule = html.escape(config.get("schedule_time") or "—")
    source = html.escape(config.get("source") or "—")
    photo_enabled = bool(config.get("photo_enabled", 1))
    photo = ("✅ فعال" if config.get("photo_file_id") else "⚠️ فعال، اما تصویر تنظیم نشده") if photo_enabled else "🚫 غیرفعال — پست بدون عکس"
    selection_mode = "محبوب‌ترین خبر" if config.get("selection_mode") == "popular" else "جدیدترین خبر"
    return (
        f"📌 <b>{name}</b>\n\n"
        f"📝 <b>قالب:</b>\n<pre>{template[:2500]}</pre>\n"
        f"⏰ <b>زمان‌بندی:</b> {schedule}\n"
        f"🎯 <b>روش انتخاب:</b> {selection_mode}\n"
        f"🔗 <b>منبع:</b> {source[:1500]}\n"
        f"🔌 <b>منبع داده:</b> {'API شماره ' + html.escape(str(config.get('api_profile_id'))) if config.get('api_profile_id') else 'بدون API — استفاده از منبع ثبت‌شده'}\n"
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

    if config and config.get("template"):
        await show_config_view(query, config, menu_key)
        return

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
        "این قالب فقط برای همین منو ذخیره می‌شود؛ قالب منوهای دیگر تغییر نمی‌کند.\n"
        "عنوان به‌صورت خودکار Bold می‌شود.\n"
        "منبع را بعداً می‌توانید از نوع کانال، API خبر، آب‌وهوا (data:weather) یا بازار (data:market) تنظیم کنید.",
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
    if config:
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
