"""مدیریت فعال‌سازی و تست ارسال در پیام‌رسان‌های ایرانی."""
import logging
from telegram import Update
from telegram.ext import ContextTypes
from config import is_messenger_configured, MAIN_MENU_ITEMS
from database import is_messenger_enabled, set_messenger_enabled
from keyboards import get_messenger_settings_menu
from security import is_authorized_user, is_authenticated
from services.scheduler import publish_menu_once

logger = logging.getLogger(__name__)
PROVIDERS = {"eitaa":"ایتا","rubika":"روبیکا","bale":"بله"}
MENU_LABELS = {key: label for label, key in MAIN_MENU_ITEMS}
VALID_MENU_KEYS = set(MENU_LABELS)


async def _show(query, provider, menu_key, note=""):
    enabled = await is_messenger_enabled(menu_key, provider)
    configured = is_messenger_configured(provider)
    status = "✅ فعال" if enabled else "🚫 غیرفعال"
    connection = "✅ اطلاعات اتصال تنظیم شده" if configured else "⚠️ اطلاعات اتصال در .env کامل نیست"
    text = (
        f"📡 <b>ارسال به {PROVIDERS[provider]}</b>\n"
        f"بخش: <b>{MENU_LABELS[menu_key]}</b>\nوضعیت: <b>{status}</b>\nاتصال: {connection}\n\n"
        "تست سریع، خبر را با همان قالب آماده‌شده برای تلگرام پردازش می‌کند "
        "و فقط به همین پیام‌رسان می‌فرستد؛ پست تلگرام منتشر نمی‌شود."
    )
    if note:
        text += f"\n\n{note}"
    await query.edit_message_text(text, reply_markup=get_messenger_settings_menu(provider, menu_key, enabled), parse_mode="HTML")


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not is_authorized_user(update) or not is_authenticated(context):
        await query.answer("⛔ ابتدا با حساب مجاز وارد شوید.", show_alert=True)
        return
    parts = (query.data or "").split(":")
    if len(parts) != 4 or parts[0] != "ms":
        await query.answer("درخواست معتبر نیست.", show_alert=True)
        return
    _, action, provider, menu_key = parts
    if provider not in PROVIDERS or menu_key not in VALID_MENU_KEYS:
        await query.answer("بخش یا پیام‌رسان معتبر نیست.", show_alert=True)
        return
    if action == "open":
        await query.answer()
        await _show(query, provider, menu_key)
        return
    if action == "back":
        await query.answer()
        from database import get_post_config
        from handlers.menus import has_any_saved_setting, show_config_view
        config = await get_post_config(menu_key)
        if has_any_saved_setting(config):
            await show_config_view(query, config, menu_key)
        else:
            from keyboards import get_main_menu
            await query.edit_message_text("👋 منوی اصلی را انتخاب کنید:", reply_markup=get_main_menu())
        return
    if action == "toggle":
        current = await is_messenger_enabled(menu_key, provider)
        if not current and not is_messenger_configured(provider):
            await query.answer(f"ابتدا توکن و شناسه کانال {PROVIDERS[provider]} را در .env تنظیم کنید.", show_alert=True)
            return
        await set_messenger_enabled(menu_key, provider, not current)
        await query.answer("وضعیت ارسال به‌روزرسانی شد.")
        await _show(query, provider, menu_key)
        return
    if action == "test":
        if not await is_messenger_enabled(menu_key, provider):
            await query.answer("ابتدا ارسال به این پیام‌رسان را فعال کنید.", show_alert=True)
            return
        if not is_messenger_configured(provider):
            await query.answer("اطلاعات اتصال در .env کامل نیست.", show_alert=True)
            return
        await query.answer("در حال آماده‌سازی و ارسال تست...")
        await query.edit_message_text("⏳ در حال دریافت خبر، پردازش و ارسال آزمایشی...")
        try:
            success, message = await publish_menu_once(menu_key, context.bot, target_provider=provider)
        except Exception as exc:
            logger.exception("تست ارسال منوی %s به %s ناموفق بود.", menu_key, provider)
            success, message = False, f"خطای غیرمنتظره: {type(exc).__name__}: {str(exc)[:220]}"
        prefix = "✅" if success else "⚠️"
        await query.edit_message_text(
            f"{prefix} <b>{PROVIDERS[provider]}</b>\n{message}",
            reply_markup=get_messenger_settings_menu(provider, menu_key, await is_messenger_enabled(menu_key, provider)),
            parse_mode="HTML",
        )
        return
    await query.answer("عملیات شناخته‌شده نیست.", show_alert=True)
