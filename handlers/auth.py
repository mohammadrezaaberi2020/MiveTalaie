"""ورود با گذرواژه ثابت، پس از کنترل شناسه مجاز تلگرام."""

import hmac
import time

from telegram import Update
from telegram.ext import (
    ConversationHandler, CommandHandler, MessageHandler,
    filters, ContextTypes,
)
from config import STATIC_PASSWORD
from keyboards import get_main_menu
from security import is_authorized_user, clear_user_session

WAITING_PASSWORD = 1
MAX_PASSWORD_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized_user(update):
        await update.message.reply_text("⛔ شما مجاز به استفاده از این ربات نیستید.")
        return ConversationHandler.END

    lock_until = context.user_data.get("password_lock_until", 0)
    if lock_until > time.time():
        remaining = int(lock_until - time.time())
        await update.message.reply_text(
            f"⛔ ورود موقتاً قفل است. حدود {max(1, (remaining + 59) // 60)} دقیقه دیگر تلاش کنید."
        )
        return ConversationHandler.END

    if context.user_data.get("authenticated"):
        await update.message.reply_text("👋 منوی اصلی:", reply_markup=get_main_menu())
        return ConversationHandler.END

    context.user_data.setdefault("password_attempts", 0)
    await update.message.reply_text("🔐 لطفاً گذرواژه ورود را وارد کنید:")
    return WAITING_PASSWORD


async def check_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized_user(update):
        return ConversationHandler.END

    lock_until = context.user_data.get("password_lock_until", 0)
    if lock_until > time.time():
        await update.message.reply_text("⛔ ورود موقتاً قفل است. بعداً دوباره تلاش کنید.")
        return ConversationHandler.END

    supplied_password = update.message.text or ""
    try:
        await update.message.delete()
    except Exception:
        # حذف پیام گذرواژه به تنظیمات و شرایط تلگرام وابسته است.
        pass

    if hmac.compare_digest(supplied_password, STATIC_PASSWORD):
        context.user_data["authenticated"] = True
        context.user_data.pop("password_attempts", None)
        context.user_data.pop("password_lock_until", None)
        await update.effective_chat.send_message(
            "✅ ورود موفق بود. یکی از منوها را انتخاب کنید:",
            reply_markup=get_main_menu(),
        )
        return ConversationHandler.END

    attempts = context.user_data.get("password_attempts", 0) + 1
    context.user_data["password_attempts"] = attempts
    if attempts >= MAX_PASSWORD_ATTEMPTS:
        context.user_data.pop("password_attempts", None)
        context.user_data["password_lock_until"] = time.time() + LOCKOUT_SECONDS
        await update.effective_chat.send_message(
            "⛔ پنج تلاش ناموفق انجام شد. ورود برای ۱۵ دقیقه قفل شد."
        )
        return ConversationHandler.END

    await update.effective_chat.send_message(
        f"❌ گذرواژه اشتباه است. تلاش {attempts} از {MAX_PASSWORD_ATTEMPTS}. دوباره تلاش کنید:"
    )
    return WAITING_PASSWORD


async def logout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_authorized_user(update):
        await update.message.reply_text("⛔ دسترسی غیرمجاز.")
        return
    if not context.user_data.get("authenticated"):
        await update.message.reply_text("در حال حاضر وارد حساب نشده‌اید. برای ورود /start را بزنید.")
        return
    clear_user_session(context)
    await update.message.reply_text("🔒 از حساب خارج شدید. برای ورود دوباره /start را بزنید.")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """لغو مرحله نیمه‌کاره بدون خروج از حساب."""
    if not is_authorized_user(update):
        await update.message.reply_text("⛔ دسترسی غیرمجاز.")
        return
    for key in ("state", "current_menu", "current_filter", "pending_config"):
        context.user_data.pop(key, None)
    if context.user_data.get("authenticated"):
        await update.message.reply_text("مرحله جاری لغو شد. منوی اصلی:", reply_markup=get_main_menu())
    else:
        await update.message.reply_text("مرحله لغو شد. برای ورود /start را بزنید.")


async def show_my_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    if user and chat and chat.type == "private":
        await update.message.reply_text(f"شناسه عددی تلگرام شما: {user.id}")


auth_conversation = ConversationHandler(
    entry_points=[CommandHandler("start", start)],
    states={WAITING_PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, check_password)]},
    fallbacks=[],
    allow_reentry=True,
)
