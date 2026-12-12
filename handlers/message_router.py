"""دریافت متن و تصویر بر اساس مرحله جاری کاربر."""

import html
from telegram import Update
from telegram.ext import ContextTypes
from config import MAIN_MENU_ITEMS, TIME_OPTIONS
from database import save_post_config, get_post_config
from keyboards import get_post_view_menu, get_time_selector, get_filter_view_menu, get_photo_mode_selector, get_setup_menu
from security import is_authorized_user, is_authenticated
from handlers.menus import menu_display_name, format_config_view
from services.scheduler import refresh_menu_job

VALID_MENU_KEYS = {key for _, key in MAIN_MENU_ITEMS}
VALID_TIMES = {value for _, value in TIME_OPTIONS}


def _active_menu_for_state(context, state):
    if state in ("filter_create", "filter_edit"):
        return context.user_data.get("current_filter")
    if state == "template_edit":
        return context.user_data.get("template_edit_menu_key")
    return context.user_data.get("current_menu")


async def _show_config_after_save(message, menu_key):
    config = await get_post_config(menu_key)
    if not config:
        await message.reply_text("تنظیمات ذخیره نشد؛ لطفاً دوباره تلاش کنید.")
        return
    await message.reply_text(
        format_config_view(config, menu_key),
        reply_markup=get_post_view_menu(),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized_user(update) or not is_authenticated(context):
        return
    if not update.message or not update.message.text:
        return
    state = context.user_data.get("state")
    if not state:
        return
    if str(state).startswith("channel_post_"):
        from handlers import channel_posts
        await channel_posts.handle_text_message(update, context)
        return

    text = update.message.text.strip()
    menu_key = _active_menu_for_state(context, state)
    if menu_key not in VALID_MENU_KEYS:
        context.user_data.pop("state", None)
        await update.message.reply_text("وضعیت گفتگو نامعتبر شد. از منوی اصلی دوباره انتخاب کنید.")
        return
    if not text:
        await update.message.reply_text("متن خالی قابل ذخیره نیست. دوباره ارسال کنید:")
        return
    if len(text) > 12000:
        await update.message.reply_text("متن بیش از حد طولانی است؛ حداکثر ۱۲۰۰۰ نویسه ارسال کنید.")
        return

    if state == "template_create":
        context.user_data.setdefault("pending_config", {})["template"] = text
        context.user_data["state"] = "schedule_create"
        await update.message.reply_text("⏰ زمان انتشار را از گزینه‌های زیر انتخاب کنید:", reply_markup=get_time_selector(creating=True))

    elif state == "source_create":
        await save_post_config(menu_key, source=text)
        await refresh_menu_job(context.application.job_queue, menu_key)
        context.user_data.pop("state", None)
        context.user_data.pop("pending_config", None)
        await _show_config_after_save(update.message, menu_key)

    elif state == "template_edit":
        await save_post_config(menu_key, template=text)
        await refresh_menu_job(context.application.job_queue, menu_key)
        context.user_data.pop("state", None)
        context.user_data.pop("template_edit_menu_key", None)
        await _show_config_after_save(update.message, menu_key)

    elif state == "source_edit":
        await save_post_config(menu_key, source=text)
        await refresh_menu_job(context.application.job_queue, menu_key)
        context.user_data.pop("state", None)
        await _show_config_after_save(update.message, menu_key)

    elif state in ("filter_create", "filter_edit"):
        await save_post_config(menu_key, filter_prompt=text)
        context.user_data.pop("state", None)
        await update.message.reply_text(
            f"✅ فیلتر توصیفی <b>{html.escape(menu_display_name(menu_key))}</b> ذخیره شد.\n\n"
            f"<pre>{html.escape(text[:3000])}</pre>",
            reply_markup=get_filter_view_menu(),
            parse_mode="HTML",
        )


async def photo_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized_user(update) or not is_authenticated(context):
        return
    state = context.user_data.get("state")
    if str(state or "").startswith("channel_post_"):
        from handlers import channel_posts
        await channel_posts.handle_photo_message(update, context)
        return
    if state not in ("photo_create", "photo_edit") or not update.message or not update.message.photo:
        return
    menu_key = context.user_data.get("current_menu")
    if menu_key not in VALID_MENU_KEYS:
        context.user_data.pop("state", None)
        await update.message.reply_text("ابتدا یک بخش خبری را از منوی اصلی انتخاب کنید.")
        return

    file_id = update.message.photo[-1].file_id
    await save_post_config(menu_key, photo_file_id=file_id)
    await refresh_menu_job(context.application.job_queue, menu_key)

    if state == "photo_create":
        context.user_data["state"] = "source_create"
        await update.message.reply_text(
            "🔗 منبع خبری را ارسال کنید.\n\n"
            "کانال عمومی: @channel یا https://t.me/channel\n"
            "چند کانال: telegram:@channel1,@channel2\n"
            "API خبر: https://example.com/api/news یا api:https://example.com/api/news\n"
            "آب‌وهوا: data:weather\n"
            "ارز و طلا: data:market\nدلار: data:usd | ارز: data:rates | طلا: data:gold\n\n"
            "برای خواندن کانال‌های عمومی، حساب MTProto روی سرور باید یک‌بار وارد شده باشد.",
            reply_markup=get_setup_menu(),
        )
    else:
        context.user_data.pop("state", None)
        await _show_config_after_save(update.message, menu_key)


async def handle_time_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    time_str = (query.data or "").removeprefix("time_")
    if time_str not in VALID_TIMES:
        await query.answer("زمان انتخاب‌شده معتبر نیست.", show_alert=True)
        return
    await query.answer()

    state = context.user_data.get("state")
    menu_key = context.user_data.get("current_menu")
    if menu_key not in VALID_MENU_KEYS or state not in ("schedule_create", "schedule_edit"):
        await query.edit_message_text("درخواست زمان‌بندی منقضی شده است. از منوی اصلی دوباره شروع کنید.")
        context.user_data.pop("state", None)
        return

    if state == "schedule_create":
        pending = context.user_data.setdefault("pending_config", {})
        pending["schedule_time"] = time_str
        await save_post_config(menu_key, **pending)
        await refresh_menu_job(context.application.job_queue, menu_key)
        context.user_data["state"] = "photo_create"
        context.user_data["state"] = "photo_mode_create"
        await query.edit_message_text(
            f"⏰ زمان انتشار ذخیره شد: <b>{html.escape(time_str)}</b>\n\n"
            "📷 مشخص کنید این بخش با عکس منتشر شود یا بدون عکس:",
            reply_markup=get_photo_mode_selector(current=True, creating=True),
            parse_mode="HTML",
        )
    else:
        await save_post_config(menu_key, schedule_time=time_str)
        await refresh_menu_job(context.application.job_queue, menu_key)
        context.user_data.pop("state", None)
        config = await get_post_config(menu_key)
        await query.edit_message_text(
            format_config_view(config, menu_key),
            reply_markup=get_post_view_menu(),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )


async def handle_photo_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    enabled = (query.data or "") == "photo_mode_enabled"
    menu_key = context.user_data.get("current_menu")
    if menu_key not in VALID_MENU_KEYS:
        await query.answer("ابتدا یک منو را انتخاب کنید.", show_alert=True)
        return
    state = context.user_data.get("state")
    await save_post_config(menu_key, photo_enabled=enabled)
    if state == "photo_mode_create":
        if enabled:
            context.user_data["state"] = "photo_create"
            await query.answer("ارسال عکس فعال شد.")
            await query.edit_message_text("🖼️ تصویر مربوط به این بخش را به‌صورت Photo ارسال کنید:", reply_markup=get_setup_menu())
        else:
            context.user_data["state"] = "source_create"
            await query.answer("انتشار بدون عکس فعال شد.")
            await query.edit_message_text(
                "🚫 پست‌ها بدون عکس منتشر می‌شوند.\n\n"
                "🔗 حالا منبع را ارسال کنید:\n"
                "کانال عمومی: @channel یا https://t.me/channel\n"
                "چند کانال: telegram:@channel1,@channel2\n"
                "API خبر: api:https://example.com/api/news\n"
                "داده ساختاریافته: data:weather، data:market، data:usd، data:rates یا data:gold",
                reply_markup=get_setup_menu(),
            )
        return

    if state not in (None, "photo_mode_edit"):
        await query.answer("مرحله ویرایش منقضی شده است.", show_alert=True)
        return
    await query.answer("تنظیم ارسال عکس ذخیره شد.")
    await refresh_menu_job(context.application.job_queue, menu_key)
    context.user_data.pop("state", None)
    config = await get_post_config(menu_key)
    await query.edit_message_text(
        format_config_view(config, menu_key),
        reply_markup=get_post_view_menu(),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def handle_selection_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    mode = (query.data or "").removeprefix("selection_")
    if mode not in {"latest", "popular"}:
        await query.answer("روش انتخاب معتبر نیست.", show_alert=True)
        return
    menu_key = context.user_data.get("current_menu")
    if menu_key not in VALID_MENU_KEYS:
        await query.answer("ابتدا یک منوی خبری انتخاب کنید.", show_alert=True)
        return
    await save_post_config(menu_key, selection_mode=mode)
    await query.answer("روش انتخاب ذخیره شد.")
    config = await get_post_config(menu_key)
    await query.edit_message_text(
        format_config_view(config, menu_key),
        reply_markup=get_post_view_menu(),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
