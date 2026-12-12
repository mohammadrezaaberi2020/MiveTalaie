"""جریان ویرایش تنظیمات یک منوی خبری."""

import html

from telegram import Update
from telegram.ext import ContextTypes
from config import MAIN_MENU_ITEMS
from keyboards import get_edit_submenu, get_time_selector, get_selection_mode_selector, get_photo_mode_selector
from database import get_post_config
from security import is_authenticated
from handlers.menus import show_config_view, menu_display_name, template_help

VALID_MENU_KEYS = {key for _, key in MAIN_MENU_ITEMS}


def _has_current_menu(context):
    menu_key = context.user_data.get("current_menu")
    return is_authenticated(context) and menu_key in VALID_MENU_KEYS


async def show_edit_submenu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _has_current_menu(context):
        await query.answer("ابتدا یک بخش خبری انتخاب کنید.", show_alert=True)
        return
    await query.answer()
    context.user_data.pop("state", None)
    await query.edit_message_text("✏️ کدام بخش را می‌خواهید ویرایش کنید؟", reply_markup=get_edit_submenu(context.user_data.get("current_menu")))


async def start_edit_template(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _has_current_menu(context):
        await query.answer("ابتدا یک بخش خبری انتخاب کنید.", show_alert=True)
        return
    await query.answer()
    context.user_data["template_edit_menu_key"] = context.user_data["current_menu"]
    context.user_data["state"] = "template_edit"
    menu_key = context.user_data["current_menu"]
    help_text = template_help(menu_key)
    await query.edit_message_text(
        f"📝 قالب جدید برای «{menu_display_name(menu_key)}» را ارسال کنید:"
        + (f"\n\n<b>راهنمای متغیرها</b>\n{html.escape(help_text)}" if help_text else ""),
        parse_mode="HTML",
    )


async def start_edit_schedule(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _has_current_menu(context):
        await query.answer("ابتدا یک بخش خبری انتخاب کنید.", show_alert=True)
        return
    await query.answer()
    context.user_data["state"] = "schedule_edit"
    await query.edit_message_text("⏰ زمان‌بندی جدید را انتخاب کنید:", reply_markup=get_time_selector())


async def start_edit_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _has_current_menu(context):
        await query.answer("ابتدا یک بخش خبری انتخاب کنید.", show_alert=True)
        return
    await query.answer()
    context.user_data["state"] = "photo_edit"
    await query.edit_message_text("🖼️ عکس جدید را به‌صورت تصویر (Photo) ارسال کنید:")


async def start_edit_source(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _has_current_menu(context):
        await query.answer("ابتدا یک بخش خبری انتخاب کنید.", show_alert=True)
        return
    await query.answer()
    context.user_data["state"] = "source_edit"
    await query.edit_message_text(
        "🔗 منبع جدید را ارسال کنید.\n\n"
        "کانال عمومی: @channel یا https://t.me/channel\n"
        "چند کانال: telegram:@channel1,@channel2\n"
        "API خبر: https://example.com/api/news یا api:https://example.com/api/news\n"
        "آب‌وهوا: data:weather\n"
        "ارز و طلا: data:market"
    )


async def start_edit_selection_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _has_current_menu(context):
        await query.answer("ابتدا یک بخش خبری انتخاب کنید.", show_alert=True)
        return
    await query.answer()
    config = await get_post_config(context.user_data["current_menu"])
    current = (config or {}).get("selection_mode") or "latest"
    await query.edit_message_text(
        "🎯 روش انتخاب خبر برای این منو را مشخص کنید:",
        reply_markup=get_selection_mode_selector(current),
    )


async def start_edit_photo_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not _has_current_menu(context):
        await query.answer("ابتدا یک بخش خبری انتخاب کنید.", show_alert=True)
        return
    await query.answer()
    config = await get_post_config(context.user_data["current_menu"])
    current = bool((config or {}).get("photo_enabled", 1))
    context.user_data["state"] = "photo_mode_edit"
    await query.edit_message_text(
        "📷 وضعیت ارسال عکس برای این بخش را انتخاب کنید:",
        reply_markup=get_photo_mode_selector(current=current),
    )
