
import logging

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from config import BOT_TOKEN, validate_config, AUTHORIZED_USER_IDS
from security import is_authorized_user, is_authenticated
from database import init_db
from handlers.auth import auth_conversation, show_my_id, logout, cancel
from handlers import menus, edit_flow, filter_flow, message_router
from services.scheduler import reschedule_all, publish_menu_once
from config import MAIN_MENU_ITEMS
from services.telegram_reader import close_telegram_client
from handlers import api_management


# ---------- Logging ----------
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------- پیام‌های اطلاع‌رسانی ----------

MAINTENANCE_MESSAGE = (
    "🛠 <b>سرور در حال بروزرسانی است</b>\n\n"
    "ربات موقتاً از دسترس خارج شده است.\n"
    "لطفاً صبور باشید و تا اطلاع ثانوی از دستور /start استفاده نکنید.\n\n"
    "پس از راه‌اندازی مجدد، اطلاع‌رسانی خواهد شد."
)

RESTART_MESSAGE = (
    "✅ <b>ربات با موفقیت مجدداً راه‌اندازی شد</b>\n\n"
    "سرور و ربات فعال هستند و می‌توانید از امکانات ربات استفاده کنید."
)


async def delete_restart_notice(context: ContextTypes.DEFAULT_TYPE):
    """حذف پیام اطلاع‌رسانی راه‌اندازی پس از ۳۰ ثانیه."""
    data = context.job.data

    try:
        await context.bot.delete_message(
            chat_id=data["chat_id"],
            message_id=data["message_id"],
        )
    except TelegramError as exc:
        logger.warning(
            "Could not delete restart notice for user %s: %s",
            data["chat_id"],
            exc,
        )


async def send_startup_notifications(app: Application):
    """ارسال پیام راه‌اندازی به تمام کاربران مجاز."""
    for user_id in AUTHORIZED_USER_IDS:
        try:
            message = await app.bot.send_message(
                chat_id=user_id,
                text=RESTART_MESSAGE,
                parse_mode="HTML",
            )

            if app.job_queue:
                app.job_queue.run_once(
                    delete_restart_notice,
                    when=30,
                    data={
                        "chat_id": user_id,
                        "message_id": message.message_id,
                    },
                    name=f"delete_restart_notice_{user_id}",
                )
            else:
                logger.warning("JobQueue is unavailable; restart notice will remain.")

        except TelegramError as exc:
            logger.warning(
                "Could not send startup notification to user %s: %s",
                user_id,
                exc,
            )


async def send_maintenance_notifications(app: Application):
    """ارسال پیام بروزرسانی قبل از توقف عادی ربات."""
    for user_id in AUTHORIZED_USER_IDS:
        try:
            await app.bot.send_message(
                chat_id=user_id,
                text=MAINTENANCE_MESSAGE,
                parse_mode="HTML",
            )

        except TelegramError as exc:
            logger.warning(
                "Could not send maintenance notification to user %s: %s",
                user_id,
                exc,
            )


# ---------- Callback router ----------

async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if not is_authorized_user(update) or not is_authenticated(context):
        await query.answer(
            "⛔ ابتدا با حساب مجاز وارد شوید.",
            show_alert=True,
        )
        return

    data = query.data or ""

    # مدیریت APIهای داده
    if data == "api_manage":
        await api_management.open_menu(update, context)
        return
    elif data.startswith("api_view_"):
        await api_management.view(update, context, data.removeprefix("api_view_"))
        return
    elif data.startswith("api_edit_"):
        await api_management.edit(update, context, data.removeprefix("api_edit_"))
        return
    elif data.startswith("api_test_"):
        await api_management.test(update, context, data.removeprefix("api_test_"))
        return
    elif data == "api_menu_manage":
        target=context.user_data.get("current_menu")
        if target in {"rates_gold","usd_price","currency_rates","gold_prices","crypto_prices"}:
            await api_management.open_for_menu(update,context,target)
        else:
            await api_management.open_menu(update,context)
        return
    elif data.startswith("apicat_"):
        await api_management.category(update,context,data.removeprefix("apicat_"))
        return
    elif data == "api_profile_add":
        await api_management.add_profile(update,context)
        return
    elif data.startswith("apiselect_"):
        await api_management.select_profile(update,context,data.removeprefix("apiselect_"))
        return
    elif data.startswith("apitestprofile_"):
        await api_management.test_profile(update,context,data.removeprefix("apitestprofile_"))
        return
    elif data.startswith("apieditprofile_"):
        await api_management.edit_profile(update,context,data.removeprefix("apieditprofile_"))
        return
    elif data == "api_no_use":
        await api_management.choose_no_api(update,context)
        return

    # بازگشت‌ها
    if data == "back_to_main":
        await menus.back_to_main(update, context)

    elif data == "back_to_post_view":
        await menus.back_to_post_view(update, context)

    elif data == "back_to_filter_menu":
        await filter_flow.back_to_filter_menu(update, context)

    # منوی اصلی
    elif data.startswith("menu_"):
        await menus.open_menu_item(update, context)

    elif data == "open_filter_menu":
        await menus.open_filter_menu(update, context)

    # ویرایش
    elif data == "edit_post":
        await edit_flow.show_edit_submenu(update, context)

    elif data == "edit_template":
        await edit_flow.start_edit_template(update, context)

    elif data == "edit_schedule":
        await edit_flow.start_edit_schedule(update, context)

    elif data == "edit_photo":
        await edit_flow.start_edit_photo(update, context)

    elif data == "edit_photo_mode":
        await edit_flow.start_edit_photo_mode(update, context)

    elif data in {"photo_mode_enabled", "photo_mode_disabled"}:
        await message_router.handle_photo_mode(update, context)

    elif data == "edit_source":
        await edit_flow.start_edit_source(update, context)

    elif data == "edit_selection_mode":
        await edit_flow.start_edit_selection_mode(update, context)

    elif data.startswith("selection_"):
        await message_router.handle_selection_mode(update, context)

    # زمان‌بندی
    elif data.startswith("time_"):
        await message_router.handle_time_selection(update, context)

    # فیلتر توصیفی
    elif data.startswith("filter_") and data != "filter_menu":
        await filter_flow.open_filter_item(update, context)

    elif data == "edit_filter_prompt":
        await filter_flow.start_edit_filter(update, context)

    elif data == "test_filter_ai":
        await filter_flow.test_filter_ai(update, context)

    # مشاهده برنامه‌ریزی‌ها و انتشار سریع
    elif data == "show_schedules":
        await menus.show_schedules(update, context)

    elif data == "quick_post_menu":
        await menus.open_quick_post_menu(update, context)

    elif data.startswith("quick_post_"):
        menu_key = data.removeprefix("quick_post_")
        if menu_key not in {key for _, key in MAIN_MENU_ITEMS}:
            await query.answer("بخش انتخاب‌شده معتبر نیست.", show_alert=True)
            return
        await query.answer("در حال آماده‌سازی و انتشار پست سریع...")
        await query.edit_message_text(
            "⏳ در حال دریافت خبر، پردازش و انتشار سریع..."
        )
        try:
            success, message = await publish_menu_once(menu_key, context.bot)
        except Exception as exc:
            logger.exception("انتشار سریع بخش %s ناموفق بود.", menu_key)
            success, message = False, f"خطای غیرمنتظره: {type(exc).__name__}"
        prefix = "✅" if success else "⚠️"
        from keyboards import get_quick_post_menu
        await query.edit_message_text(
            f"{prefix} <b>{menus.menu_display_name(menu_key)}</b>\n{message}",
            reply_markup=get_quick_post_menu(),
            parse_mode="HTML",
        )

    else:
        await query.answer()


# ---------- انتشار آزمایشی ----------

async def test_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """انتشار آزمایشی یک خبر با درخواست صریح مدیر مجاز."""

    if not is_authorized_user(update) or not is_authenticated(context):
        await update.message.reply_text(
            "⛔ ابتدا با حساب مجاز وارد شوید."
        )
        return

    if not context.args:
        keys = ", ".join(key for _, key in MAIN_MENU_ITEMS)
        await update.message.reply_text(
            f"روش استفاده: /testpost menu_key\nشناسه‌های معتبر: {keys}"
        )
        return

    menu_key = context.args[0].strip()

    if menu_key not in {key for _, key in MAIN_MENU_ITEMS}:
        await update.message.reply_text(
            "شناسه بخش معتبر نیست. دستور /testpost را بدون آرگومان بفرست."
        )
        return

    await update.message.reply_text(
        "⏳ در حال دریافت خبر و آماده‌سازی پست آزمایشی..."
    )

    try:
        success, message = await publish_menu_once(menu_key, context.bot)
    except Exception as exc:
        logger.exception("testpost برای %s ناموفق بود.", menu_key)
        success, message = False, f"خطای دریافت یا انتشار: {type(exc).__name__}: {str(exc)[:250]}"
    prefix = "✅" if success else "⚠️"

    await update.message.reply_text(f"{prefix} {message}")


# ---------- راه‌اندازی ----------

async def post_init(app: Application):
    """اقدامات پس از شروع ربات."""
    await init_db()
    await reschedule_all(app.job_queue)

    await send_startup_notifications(app)

    logger.info("Startup initialization completed.")


async def post_stop(app: Application):
    """اطلاع‌رسانی پیش از توقف عادی ربات."""
    logger.info("Sending maintenance notifications...")

    await send_maintenance_notifications(app)

    logger.info("Maintenance notifications completed.")


async def post_shutdown(app: Application):
    """بستن ارتباط Telethon هنگام خاموش شدن."""
    await close_telegram_client()


# ---------- مدیریت خطاهای پیش‌بینی‌نشده ----------

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE,
):
    error = context.error

    if error:
        logger.error(
            "Unhandled exception while processing update",
            exc_info=(
                type(error),
                error,
                error.__traceback__,
            ),
        )


# ---------- اجرای اصلی ----------

def main():
    validate_config()

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_stop(post_stop)
        .post_shutdown(post_shutdown)
        .build()
    )

    # نمایش شناسه عددی
    app.add_handler(CommandHandler("myid", show_my_id))
    app.add_handler(CommandHandler("logout", logout))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CommandHandler("testpost", test_post))

    # احراز هویت
    app.add_handler(auth_conversation)

    # دکمه‌ها
    app.add_handler(CallbackQueryHandler(callback_router))

    # متن و عکس
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            message_router.text_router,
        )
    )

    app.add_handler(
        MessageHandler(
            filters.PHOTO,
            message_router.photo_router,
        )
    )

    # مدیریت خطاها
    app.add_error_handler(error_handler)

    logger.info("Bot is starting...")

    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
