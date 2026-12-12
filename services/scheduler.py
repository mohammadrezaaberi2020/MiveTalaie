"""زمان‌بندی و انتشار خبر واقعی با پیمایش چند خبر و قالب تنظیم‌شده."""

import io
import logging
import re
from datetime import time as dt_time
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiohttp
from telegram import Bot
from PIL import Image
from telegram.ext import ContextTypes

from config import CHANNEL_ID, CHANNEL_WATERMARK, TIMEZONE, MAIN_MENU_ITEMS
from services.messenger_publishers import send_messenger_post
from database import get_all_configs, get_post_config, mark_source_item_processed
from services.scraper import fetch_source_contents
from services.ai_processor import process_news_with_ai, select_best_news_with_ai, render_template
from services.image_processor import add_watermark
from services.data_api import fetch_profile_content
from services.external_apis import fetch_provider_content

logger = logging.getLogger(__name__)
VALID_MENU_KEYS = {key for _, key in MAIN_MENU_ITEMS}
TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _remove_menu_jobs(job_queue, menu_key: str) -> None:
    for old_job in job_queue.get_jobs_by_name(f"post:{menu_key}"):
        old_job.schedule_removal()


def schedule_menu_job(job_queue, menu_key: str, time_str: str) -> None:
    if menu_key not in VALID_MENU_KEYS:
        raise ValueError("شناسه منو برای زمان‌بندی معتبر نیست.")
    if not isinstance(time_str, str) or not TIME_PATTERN.fullmatch(time_str):
        raise ValueError("زمان‌بندی باید با قالب HH:MM باشد.")
    hour, minute = map(int, time_str.split(":"))
    timezone = ZoneInfo(TIMEZONE)
    _remove_menu_jobs(job_queue, menu_key)
    job_queue.run_daily(
        scheduled_post_job,
        time=dt_time(hour=hour, minute=minute, tzinfo=timezone),
        days=tuple(range(7)),
        data={"menu_key": menu_key},
        name=f"post:{menu_key}",
        job_kwargs={"max_instances": 1, "coalesce": True, "misfire_grace_time": 600},
    )
    logger.info("زمان‌بندی بخش %s روی %s (%s) ثبت شد.", menu_key, time_str, TIMEZONE)


async def refresh_menu_job(job_queue, menu_key: str) -> bool:
    if menu_key not in VALID_MENU_KEYS:
        raise ValueError("شناسه منو برای به‌روزرسانی زمان‌بندی معتبر نیست.")
    config = await get_post_config(menu_key)
    required = ("template", "schedule_time", "source")
    if not config or not config.get("template") or not config.get("schedule_time") or (not config.get("api_profile_id") and not config.get("source")) or (
        bool(config.get("photo_enabled", 1)) and not config.get("photo_file_id")
    ):
        _remove_menu_jobs(job_queue, menu_key)
        logger.info("زمان‌بندی بخش %s غیرفعال است؛ تنظیمات کامل نیست.", menu_key)
        return False
    schedule_menu_job(job_queue, menu_key, config["schedule_time"])
    return True


async def _download_image_url(url: str) -> bytes | None:
    parsed = urlparse(url or "")
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    timeout = aiohttp.ClientTimeout(total=20, connect=8, sock_read=12)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, allow_redirects=True) as response:
                response.raise_for_status()
                if int(response.headers.get("Content-Length", "0") or 0) > 10 * 1024 * 1024:
                    logger.warning("تصویر منبع بزرگ‌تر از ۱۰ مگابایت است و دریافت نشد.")
                    return None
                data = await response.content.read(10 * 1024 * 1024 + 1)
                return data if len(data) <= 10 * 1024 * 1024 else None
    except Exception:
        logger.exception("دریافت تصویر URL خبر ناموفق بود.")
        return None


async def _get_post_image(bot: Bot, config: dict, content: dict) -> bytes:
    image = content.get("image_bytes")
    if not image and content.get("image_url"):
        image = await _download_image_url(content["image_url"])
    if image:
        try:
            with Image.open(io.BytesIO(image)) as source_image:
                source_image.verify()
            return add_watermark(image, CHANNEL_WATERMARK) if CHANNEL_WATERMARK else image
        except Exception:
            logger.exception("تصویر خبر معتبر یا قابل پردازش نبود؛ تصویر ثابت دسته استفاده می‌شود.")

    # تصویر ثابت دسته، به‌عنوان fallback برای خبرهای بدون تصویر
    telegram_file = await bot.get_file(config["photo_file_id"])
    fallback = bytes(await telegram_file.download_as_bytearray())
    return add_watermark(fallback, CHANNEL_WATERMARK) if CHANNEL_WATERMARK else fallback


async def publish_menu_once(menu_key: str, bot: Bot, target_provider: str | None = None) -> tuple[bool, str]:
    """انتخاب اقتصادی یک خبر و انتشار آن؛ فیلتر فعال با ارزیابی گروهی اجرا می‌شود."""
    if menu_key not in VALID_MENU_KEYS:
        return False, "شناسه بخش خبری معتبر نیست."
    config = await get_post_config(menu_key)
    required = ("template", "source")
    if not config or not config.get("template") or (not config.get("api_profile_id") and not config.get("source")):
        return False, "تنظیمات این بخش کامل نیست؛ قالب، منبع یا API انتخابی را بررسی کن."
    photo_enabled = bool(config.get("photo_enabled", 1))
    if photo_enabled and not config.get("photo_file_id"):
        return False, "ارسال عکس فعال است اما تصویر ثابت این بخش تنظیم نشده؛ تصویر را ثبت یا ارسال عکس را غیرفعال کن."
    if target_provider is None and not CHANNEL_ID:
        return False, "CHANNEL_ID در فایل تنظیمات سرور تعیین نشده است."

    filter_prompt = str(config.get("filter_prompt") or "").strip()
    try:
        api_selection = str(config.get("api_profile_id") or "")
        if api_selection.startswith("provider:"):
            provider_id = api_selection.split(":", 1)[1]
            items = await fetch_provider_content(provider_id, menu_key)
        elif api_selection:
            items = await fetch_profile_content(api_selection)
        else:
            items = await fetch_source_contents(config["source"], limit=50)
    except Exception as exc:
        logger.exception("دریافت منبع %s برای بخش %s ناموفق بود.", config.get("source"), menu_key)
        return False, f"دریافت اطلاعات از منبع ناموفق بود: {type(exc).__name__}: {str(exc)[:300]}"
    if not items:
        return False, "در منابع این بخش خبر تازه و منتشرنشده‌ای پیدا نشد."

    selection_mode = config.get("selection_mode") or "latest"
    if selection_mode == "popular":
        def popularity_score(item):
            views = max(0, int(item.get("views") or 0))
            reactions = max(0, int(item.get("reactions") or 0))
            forwards = max(0, int(item.get("forwards") or 0))
            return (views + reactions * 20 + forwards * 10, item.get("source_date") or "")
        items.sort(key=popularity_score, reverse=True)
    else:
        items.sort(key=lambda item: item.get("source_date") or "", reverse=True)

    # حذف تکرارهای واضح پیش از AI؛ هیچ توکنی برای این مرحله مصرف نمی‌شود.
    unique_items = []
    seen = set()
    for item in items:
        title_key = re.sub(r"\W+", "", str(item.get("title") or "").casefold())
        body_key = re.sub(r"\W+", "", str(item.get("body") or "")[:220].casefold())
        key = title_key or body_key
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        unique_items.append(item)

    if filter_prompt:
        # فقط ۱۵ نامزد با متادیتا و چکیده کوتاه برای یک درخواست ارزیابی ارسال می‌شوند.
        shortlist = unique_items[:15]
        selection = await select_best_news_with_ai(shortlist, filter_prompt, max_candidates=15)
        if not selection.get("accepted"):
            reason = str(selection.get("reason") or "هیچ خبر مناسبی پیدا نشد.")
            logger.info("فیلتر بخش %s خبر مناسبی انتخاب نکرد: %s", menu_key, reason)
            if not selection.get("_selection_processed"):
                return False, "ارزیابی هوشمند انجام نشد؛ برای جلوگیری از انتشار خبر تأییدنشده، انتشار متوقف شد."
            return False, "هیچ خبر منطبق با فیلتر پیدا نشد: " + reason
        selected_index = selection.get("selected_index")
        if not isinstance(selected_index, int) or not (0 <= selected_index < len(shortlist)):
            return False, "نتیجه انتخاب خبر معتبر نبود؛ انتشار برای جلوگیری از خطا متوقف شد."
        content = dict(shortlist[selected_index])
        logger.info(
            "خبر منتخب منوی %s؛ دلیل=%s؛ ارتباط=%s تازگی=%s ارزش=%s",
            menu_key, selection.get("reason"), selection.get("relevance_score"),
            selection.get("freshness_score"), selection.get("information_value_score"),
        )
    else:
        # بدون فیلتر، فقط یک نامزد برتر بازنویسی می‌شود؛ از فراخوانی AI برای تک‌تک خبرها جلوگیری می‌کنیم.
        content = dict(unique_items[0])
        selection = {"accepted": True, "reason": "فیلتر توصیفی تنظیم نشده است."}

    if not (content.get("title") or content.get("body")):
        return False, "خبر منتخب محتوای قابل انتشار ندارد."

    # درخواست دوم فقط برای متن کامل خبر منتخب است؛ پرامپت انتخاب دوباره به مدل داده نمی‌شود.
    if not content.get("skip_ai"):
        content = await process_news_with_ai(content, "")
        if filter_prompt and not content.get("_ai_processed"):
            return False, "بازنویسی خبر منتخب با هوش مصنوعی ناموفق بود؛ خبر منتشر نشد."

    caption = render_template(config.get("template") or "", content)
    if not caption.strip():
        return False, "قالب خروجی خالی یا نامعتبر ساخت؛ متغیرهای قالب را بررسی کن."
    if len(caption) > 4096:
        return False, f"متن نهایی {len(caption)} نویسه است؛ حداکثر پیام تلگرام ۴۰۹۶ نویسه است."

    try:
        image = await _get_post_image(bot, config, content) if photo_enabled else None
        if target_provider:
            await send_messenger_post(target_provider, caption, image)
        elif image:
            photo = io.BytesIO(image)
            photo.name = "news.jpg"
            if len(caption) <= 1024:
                await bot.send_photo(chat_id=CHANNEL_ID, photo=photo, caption=caption, parse_mode="HTML")
            else:
                await bot.send_photo(chat_id=CHANNEL_ID, photo=photo)
                await bot.send_message(chat_id=CHANNEL_ID, text=caption, parse_mode="HTML", disable_web_page_preview=True)
        else:
            await bot.send_message(
                chat_id=CHANNEL_ID, text=caption, parse_mode="HTML",
                disable_web_page_preview=True,
            )
        source_key = content.get("source_key")
        source_item_id = content.get("source_item_id")
        # تست پیام‌رسان نباید خبر را برای انتشار اصلی تلگرام مصرف‌شده علامت بزند.
        if target_provider is None and source_key and source_item_id:
            await mark_source_item_processed(source_key, source_item_id)
        logger.info("خبر %s از %s در بخش %s برای مقصد %s ارسال شد.", source_item_id, source_key, menu_key, target_provider or "telegram")
        if target_provider:
            provider_titles = {"eitaa": "ایتا", "rubika": "روبیکا", "bale": "بله"}
            return True, f"ارسال آزمایشی به {provider_titles.get(target_provider, target_provider)} موفق بود. شناسه خبر: {source_item_id}"
        return True, f"انتشار موفق بود. شناسه خبر: {source_item_id}"
    except Exception as exc:
        logger.exception("ارسال خبر در بخش %s ناموفق بود.", menu_key)
        return False, f"ارسال انجام نشد: {type(exc).__name__}. جزئیات در لاگ سرور ثبت شده است."


async def scheduled_post_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    menu_key = context.job.data.get("menu_key") if context.job and context.job.data else None
    if menu_key not in VALID_MENU_KEYS:
        logger.error("جاب بدون شناسه منوی معتبر اجرا شد.")
        return
    try:
        success, message = await publish_menu_once(menu_key, context.bot)
        if success:
            logger.info("%s: %s", menu_key, message)
        else:
            logger.warning("انتشار %s انجام نشد: %s", menu_key, message)
    except Exception:
        logger.exception("خطا هنگام انتشار بخش %s", menu_key)


async def reschedule_all(job_queue) -> int:
    for _, menu_key in MAIN_MENU_ITEMS:
        _remove_menu_jobs(job_queue, menu_key)
    configs = await get_all_configs()
    scheduled = 0
    for config in configs:
        menu_key = config.get("menu_key")
        if menu_key not in VALID_MENU_KEYS:
            continue
        try:
            if await refresh_menu_job(job_queue, menu_key):
                scheduled += 1
        except (ValueError, ZoneInfoNotFoundError):
            logger.exception("تنظیم زمان‌بندی بخش %s معتبر نیست.", menu_key)
    logger.info("بازیابی زمان‌بندی کامل شد؛ %s بخش فعال است.", scheduled)
    return scheduled
