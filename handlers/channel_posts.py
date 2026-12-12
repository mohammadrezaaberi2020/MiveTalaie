"""Conversation and inline UI for scheduled manual channel posts."""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from telegram import MessageEntity
from telegram.ext import ContextTypes

from config import TIMEZONE
from database import (
    create_channel_post, delete_channel_post, get_channel_post,
    list_channel_posts, update_channel_post,
)
from keyboards import (
    get_channel_posts_menu, get_channel_post_edit_menu, get_channel_calendar,
    get_channel_hours, get_channel_minutes, get_main_menu,
)
from security import is_authorized_user, is_authenticated
from services.channel_post_scheduler import schedule_channel_post, _remove_job


def _authorized(update, context):
    return is_authorized_user(update) and is_authenticated(context)


def _entities(message):
    values = message.entities or message.caption_entities or []
    return json.dumps([x.to_dict() for x in values], ensure_ascii=False)


def _read_message(message):
    return (
        message.text if message.text is not None else (message.caption or ""),
        _entities(message),
        message.photo[-1].file_id if message.photo else None,
    )


async def _calendar(target, context, year=None, month=None):
    now = datetime.now(ZoneInfo(TIMEZONE))
    year, month = year or now.year, month or now.month
    context.user_data["channel_post_calendar"] = (year, month)
    markup = get_channel_calendar(year, month)
    if hasattr(target, "edit_message_text"):
        await target.edit_message_text("🗓 تاریخ انتشار را انتخاب کنید:", reply_markup=markup)
    else:
        await target.reply_text("🗓 تاریخ انتشار را انتخاب کنید:", reply_markup=markup)


async def _preview(bot, chat_id, post):
    statuses = {"pending": "⏳ در انتظار انتشار", "sent": "✅ منتشرشده", "failed": "⚠️ ناموفق"}
    when = datetime.fromisoformat(post["scheduled_at"]).astimezone(ZoneInfo(TIMEZONE))
    head = f"📌 پست شماره {post['post_id']}\n{statuses.get(post['status'], post['status'])}\n🗓 {when:%Y-%m-%d %H:%M}"
    markup = get_channel_post_edit_menu(post["post_id"], bool(post.get("photo_file_id"))) if post["status"] == "pending" else None
    text = post.get("text") or ""
    if post.get("photo_file_id"):
        await bot.send_photo(chat_id=chat_id, photo=post["photo_file_id"], caption=head)
        if text:
            await bot.send_message(chat_id=chat_id, text=text, entities=[
                MessageEntity.de_json(x, bot) for x in json.loads(post.get("entities_json") or "[]")
            ], reply_markup=markup)
        elif markup:
            await bot.send_message(chat_id=chat_id, text="عملیات این پست:", reply_markup=markup)
    else:
        await bot.send_message(chat_id=chat_id, text=head)
        if text:
            await bot.send_message(
                chat_id=chat_id, text=text,
                entities=[MessageEntity.de_json(x, bot) for x in json.loads(post.get("entities_json") or "[]")],
                reply_markup=markup, disable_web_page_preview=True,
            )
        elif markup:
            await bot.send_message(chat_id=chat_id, text="عملیات این پست:", reply_markup=markup)


async def handle_callback(update, context):
    q = update.callback_query
    data = q.data or ""
    if not _authorized(update, context):
        await q.answer("⛔ ابتدا وارد حساب مجاز شوید.", show_alert=True)
        return
    await q.answer()

    if data == "cp_open":
        context.user_data.pop("state", None)
        await q.edit_message_text("📨 پست ارسالی کانال\n\nیکی از گزینه‌ها را انتخاب کنید:", reply_markup=get_channel_posts_menu())
        return
    if data == "cp_main":
        context.user_data.pop("state", None)
        await q.edit_message_text("👋 منوی اصلی را انتخاب کنید:", reply_markup=get_main_menu())
        return
    if data == "cp_noop":
        return
    if data == "cp_create":
        context.user_data["state"] = "channel_post_wait_content"
        context.user_data.pop("channel_post_draft", None)
        await q.edit_message_text(
            "✍️ پست موردنظر را همین‌جا ارسال کنید.\n\nمتن ساده یا عکس همراه کپشن قابل قبول است؛ قالب‌بندی متن نیز حفظ می‌شود.",
            reply_markup=get_channel_posts_menu(),
        )
        return
    if data == "cp_list":
        context.user_data.pop("state", None)
        posts = await list_channel_posts()
        await q.edit_message_text(f"📋 پست‌های ثبت‌شده: {len(posts)}\nبرای ویرایش از دکمه زیر هر پست استفاده کنید.")
        for post in posts:
            await _preview(context.bot, update.effective_chat.id, post)
        await context.bot.send_message(update.effective_chat.id, "پایان فهرست پست‌ها.", reply_markup=get_channel_posts_menu())
        return
    if data.startswith("cp_month_"):
        parts = data.split("_")
        year, month, delta = int(parts[2][:4]), int(parts[2][4:]), int(parts[3])
        month += delta
        if month < 1:
            year, month = year - 1, 12
        elif month > 12:
            year, month = year + 1, 1
        await _calendar(q, context, year, month)
        return
    if data == "cp_calendar_back":
        year, month = context.user_data.get("channel_post_calendar", (None, None))
        await _calendar(q, context, year, month)
        return
    if data == "cp_hours_back":
        await q.edit_message_text("⏰ ساعت را انتخاب کنید:", reply_markup=get_channel_hours())
        return
    if data.startswith("cp_day_"):
        try:
            chosen = date(int(data[7:11]), int(data[11:13]), int(data[13:15]))
        except ValueError:
            await q.edit_message_text("تاریخ انتخاب‌شده معتبر نیست.")
            return
        context.user_data["channel_post_date"] = chosen.isoformat()
        await q.edit_message_text(f"تاریخ: {chosen:%Y-%m-%d}\n⏰ ساعت را انتخاب کنید:", reply_markup=get_channel_hours())
        return
    if data.startswith("cp_hour_"):
        hour = int(data[-2:])
        if not 0 <= hour <= 23:
            await q.edit_message_text("ساعت معتبر نیست.")
            return
        context.user_data["channel_post_hour"] = hour
        await q.edit_message_text(f"ساعت {hour:02d}؛ دقیقه را انتخاب کنید:", reply_markup=get_channel_minutes())
        return
    if data.startswith("cp_minute_"):
        minute = int(data[-2:])
        selected_date = context.user_data.get("channel_post_date")
        hour = context.user_data.get("channel_post_hour")
        if not selected_date or hour is None or not 0 <= minute <= 59:
            await q.edit_message_text("اطلاعات زمان‌بندی کامل نیست؛ دوباره شروع کنید.")
            return
        when = datetime.fromisoformat(selected_date).replace(hour=hour, minute=minute, tzinfo=ZoneInfo(TIMEZONE))
        if when <= datetime.now(ZoneInfo(TIMEZONE)):
            await q.edit_message_text("زمان گذشته است؛ تاریخ و ساعت آینده‌ای انتخاب کنید.", reply_markup=get_channel_hours())
            return
        state = context.user_data.get("state")
        if state == "channel_post_schedule_new":
            draft = context.user_data.get("channel_post_draft") or {}
            post_id = await create_channel_post(draft["text"], draft["entities_json"], draft["photo_file_id"], when.isoformat(), update.effective_user.id)
            schedule_channel_post(context.application.job_queue, await get_channel_post(post_id))
            context.user_data.pop("state", None)
            context.user_data.pop("channel_post_draft", None)
            await q.edit_message_text(f"✅ پست شماره {post_id} ثبت شد.\nزمان انتشار: {when:%Y-%m-%d %H:%M}", reply_markup=get_channel_posts_menu())
            return
        if state == "channel_post_schedule_edit":
            post_id = int(context.user_data["channel_post_edit_id"])
            await update_channel_post(post_id, scheduled_at=when.isoformat())
            post = await get_channel_post(post_id)
            _remove_job(context.application.job_queue, post_id)
            schedule_channel_post(context.application.job_queue, post)
            context.user_data.pop("state", None)
            await q.edit_message_text("✅ زمان‌بندی پست ویرایش شد.", reply_markup=get_channel_posts_menu())
            return
        await q.edit_message_text("مرحله زمان‌بندی منقضی شده است.")
        return
    if data.startswith("cp_remove_photo_"):
        post_id = int(data.removeprefix("cp_remove_photo_"))
        post = await get_channel_post(post_id)
        if not post or not post.get("text"):
            await q.edit_message_text("این پست فقط عکس دارد؛ ابتدا متن جایگزین ثبت کنید تا پست خالی نشود.")
            return
        await update_channel_post(post_id, photo_file_id=None)
        post = await get_channel_post(post_id)
        _remove_job(context.application.job_queue, post_id)
        schedule_channel_post(context.application.job_queue, post)
        await q.edit_message_text("✅ عکس پست حذف شد.", reply_markup=get_channel_posts_menu())
        return
    if data.startswith("cp_add_photo_"):
        context.user_data["channel_post_edit_id"] = int(data.removeprefix("cp_add_photo_"))
        context.user_data["state"] = "channel_post_add_photo"
        await q.edit_message_text("🖼 عکس جدید را به‌صورت Photo ارسال کنید:")
        return
    if data.startswith("cp_edit_content_"):
        context.user_data["channel_post_edit_id"] = int(data.removeprefix("cp_edit_content_"))
        context.user_data["state"] = "channel_post_edit_content"
        await q.edit_message_text("✍️ متن جدید را ارسال کنید. برای جایگزینی عکس، عکس همراه کپشن بفرستید؛ متن تنها، عکس قبلی را حفظ می‌کند.")
        return
    if data.startswith("cp_edit_time_"):
        context.user_data["channel_post_edit_id"] = int(data.removeprefix("cp_edit_time_"))
        context.user_data["state"] = "channel_post_schedule_edit"
        now = datetime.now(ZoneInfo(TIMEZONE))
        await _calendar(q, context, now.year, now.month)
        return
    if data.startswith("cp_delete_"):
        post_id = int(data.removeprefix("cp_delete_"))
        await delete_channel_post(post_id)
        _remove_job(context.application.job_queue, post_id)
        await q.edit_message_text("🗑 پست زمان‌بندی‌شده حذف شد.", reply_markup=get_channel_posts_menu())
        return
    if data.startswith("cp_edit_"):
        post_id = int(data.removeprefix("cp_edit_"))
        post = await get_channel_post(post_id)
        if not post or post["status"] != "pending":
            await q.edit_message_text("این پست دیگر قابل ویرایش نیست.", reply_markup=get_channel_posts_menu())
            return
        context.user_data["channel_post_edit_id"] = post_id
        await q.edit_message_text("✏️ عملیات موردنظر را انتخاب کنید:", reply_markup=get_channel_post_edit_menu(post_id, bool(post.get("photo_file_id"))))


async def handle_text_message(update, context):
    if not _authorized(update, context) or not update.message:
        return
    msg, state = update.message, context.user_data.get("state")
    if state == "channel_post_wait_content":
        if not msg.text:
            await msg.reply_text("لطفاً متن یا عکس همراه کپشن ارسال کنید.")
            return
        text, entities, photo = _read_message(msg)
        if not text and not photo:
            await msg.reply_text("پست خالی است؛ متن یا عکس ارسال کنید.")
            return
        context.user_data["channel_post_draft"] = {"text": text, "entities_json": entities, "photo_file_id": photo}
        context.user_data["state"] = "channel_post_schedule_new"
        now = datetime.now(ZoneInfo(TIMEZONE))
        await _calendar(msg, context, now.year, now.month)
        return
    if state == "channel_post_edit_content":
        post_id = int(context.user_data["channel_post_edit_id"])
        post = await get_channel_post(post_id)
        if not post or post["status"] != "pending":
            await msg.reply_text("این پست دیگر قابل ویرایش نیست.")
            context.user_data.pop("state", None)
            return
        text, entities, _ = _read_message(msg)
        await update_channel_post(post_id, text=text, entities_json=entities)
        post = await get_channel_post(post_id)
        _remove_job(context.application.job_queue, post_id)
        schedule_channel_post(context.application.job_queue, post)
        context.user_data.pop("state", None)
        await msg.reply_text("✅ متن پست ویرایش شد؛ عکس قبلی حفظ شد.", reply_markup=get_channel_posts_menu())


async def handle_photo_message(update, context):
    if not _authorized(update, context) or not update.message or not update.message.photo:
        return
    msg, state = update.message, context.user_data.get("state")
    if state == "channel_post_wait_content":
        text, entities, photo = _read_message(msg)
        context.user_data["channel_post_draft"] = {"text": text, "entities_json": entities, "photo_file_id": photo}
        context.user_data["state"] = "channel_post_schedule_new"
        now = datetime.now(ZoneInfo(TIMEZONE))
        await _calendar(msg, context, now.year, now.month)
        return
    if state in {"channel_post_add_photo", "channel_post_edit_content"}:
        post_id = int(context.user_data["channel_post_edit_id"])
        post = await get_channel_post(post_id)
        if not post or post["status"] != "pending":
            await msg.reply_text("این پست دیگر قابل ویرایش نیست.")
            context.user_data.pop("state", None)
            return
        fields = {"photo_file_id": msg.photo[-1].file_id}
        if state == "channel_post_edit_content":
            fields.update({"text": msg.caption or "", "entities_json": _entities(msg)})
        await update_channel_post(post_id, **fields)
        post = await get_channel_post(post_id)
        _remove_job(context.application.job_queue, post_id)
        schedule_channel_post(context.application.job_queue, post)
        context.user_data.pop("state", None)
        await msg.reply_text("✅ عکس پست ثبت شد.", reply_markup=get_channel_posts_menu())
