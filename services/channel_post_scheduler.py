"""One-shot scheduling and delivery for manually composed channel posts."""
import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from telegram import MessageEntity
from config import CHANNEL_ID, TIMEZONE
from database import get_channel_post, list_channel_posts, set_channel_post_status

logger = logging.getLogger(__name__)

def _remove_job(job_queue, post_id):
    for job in job_queue.get_jobs_by_name(f"channel-post:{post_id}"):
        job.schedule_removal()

def schedule_channel_post(job_queue, post):
    if job_queue is None:
        raise RuntimeError("JobQueue در دسترس نیست.")
    scheduled = datetime.fromisoformat(post["scheduled_at"])
    delay = max(0, (scheduled - datetime.now(ZoneInfo(TIMEZONE))).total_seconds())
    _remove_job(job_queue, post["post_id"])
    job_queue.run_once(
        publish_channel_post_job, when=delay,
        data={"post_id": int(post["post_id"])},
        name=f"channel-post:{post['post_id']}",
        job_kwargs={"max_instances": 1, "coalesce": True, "misfire_grace_time": 3600},
    )

async def publish_channel_post_job(context):
    post_id = int(context.job.data["post_id"])
    post = await get_channel_post(post_id)
    if not post or post["status"] != "pending":
        return
    if not CHANNEL_ID:
        await set_channel_post_status(post_id, "failed", "CHANNEL_ID تنظیم نشده است.")
        return
    try:
        text = post.get("text") or ""
        raw_entities = json.loads(post.get("entities_json") or "[]")
        entities = [MessageEntity.de_json(item, context.bot) for item in raw_entities]
        if post.get("photo_file_id"):
            if len(text) <= 1024:
                await context.bot.send_photo(
                    chat_id=CHANNEL_ID, photo=post["photo_file_id"],
                    caption=text or None, caption_entities=entities or None,
                )
            else:
                await context.bot.send_photo(chat_id=CHANNEL_ID, photo=post["photo_file_id"])
                if text:
                    await context.bot.send_message(chat_id=CHANNEL_ID, text=text, entities=entities or None)
        elif text:
            await context.bot.send_message(chat_id=CHANNEL_ID, text=text, entities=entities or None)
        else:
            raise ValueError("پست فاقد متن و عکس است.")
        await set_channel_post_status(post_id, "sent")
        logger.info("پست دستی شماره %s منتشر شد.", post_id)
    except Exception as exc:
        await set_channel_post_status(post_id, "failed", f"{type(exc).__name__}: {str(exc)[:400]}")
        logger.exception("ارسال پست دستی شماره %s ناموفق بود.", post_id)

async def reschedule_channel_posts(job_queue):
    posts = await list_channel_posts()
    count = 0
    for post in posts:
        if post["status"] == "pending":
            try:
                schedule_channel_post(job_queue, post)
                count += 1
            except Exception:
                logger.exception("بازیابی زمان‌بندی پست %s ناموفق بود.", post["post_id"])
    logger.info("بازیابی پست‌های دستی انجام شد؛ %s مورد در صف قرار گرفت.", count)
    return count
