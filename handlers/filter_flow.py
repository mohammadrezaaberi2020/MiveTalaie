"""جریان مشاهده و ویرایش فیلتر توصیفی هر بخش."""

import html
from telegram import Update
from telegram.ext import ContextTypes
from config import MAIN_MENU_ITEMS
from database import get_filter_prompt, get_post_config
from keyboards import get_filter_view_menu, get_filter_menu
from services.scraper import fetch_source_contents
from services.ai_processor import process_news_with_ai, select_best_news_with_ai

VALID_MENU_KEYS = {key for _, key in MAIN_MENU_ITEMS}


def _name(key):
    return next((label for label, item_key in MAIN_MENU_ITEMS if item_key == key), key)


async def open_filter_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    menu_key = (query.data or "").removeprefix("filter_")
    if menu_key not in VALID_MENU_KEYS:
        await query.edit_message_text("این بخش معتبر نیست.", reply_markup=get_filter_menu())
        return
    context.user_data.pop("current_menu", None)
    context.user_data["current_filter"] = menu_key
    context.user_data.pop("state", None)
    prompt = await get_filter_prompt(menu_key)

    if prompt:
        await query.edit_message_text(
            f"🔍 <b>فیلتر توصیفی {_name(menu_key)}</b>\n\n<pre>{html.escape(prompt[:3000])}</pre>",
            reply_markup=get_filter_view_menu(),
            parse_mode="HTML",
        )
    else:
        context.user_data["state"] = "filter_create"
        await query.edit_message_text(
            f"🔍 <b>فیلتر توصیفی {_name(menu_key)}</b>\n\n"
            "لطفاً دستور موردنظر را به فارسی و واضح بنویسید.\n"
            "مثال: در منابع خبری بگرد، مهم‌ترین خبر مرتبط با کشاورزی را انتخاب کن و برای انتشار آماده کن.",
            parse_mode="HTML",
        )


async def start_edit_filter(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if context.user_data.get("current_filter") not in VALID_MENU_KEYS:
        await query.edit_message_text("ابتدا یک فیلتر را انتخاب کنید.", reply_markup=get_filter_menu())
        return
    context.user_data["state"] = "filter_edit"
    await query.edit_message_text("✏️ پرامپت جدید فیلتر توصیفی را ارسال کنید:")


async def back_to_filter_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.pop("state", None)
    context.user_data.pop("current_filter", None)
    await query.edit_message_text(
        "🔍 <b>فیلتر توصیفی</b> — یک بخش را انتخاب کنید:",
        reply_markup=get_filter_menu(),
        parse_mode="HTML",
    )


async def test_filter_ai(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """آزمایش واقعی فیلتر: مقایسه گروهی نامزدها و پیش‌نمایش خبر منتخب، بدون انتشار."""
    query = update.callback_query
    menu_key = context.user_data.get("current_filter")
    if menu_key not in VALID_MENU_KEYS:
        await query.answer("ابتدا یک فیلتر را انتخاب کنید.", show_alert=True)
        return
    await query.answer("در حال بررسی نامزدهای خبری...")
    config = await get_post_config(menu_key)
    if not config or not config.get("source"):
        await query.edit_message_text(
            "برای این بخش هنوز منبع خبری ثبت نشده است.",
            reply_markup=get_filter_view_menu(),
        )
        return
    try:
        if config.get("api_profile_id"):
            from services.data_api import fetch_profile_content
            items = await fetch_profile_content(config["api_profile_id"])
        else:
            items = await fetch_source_contents(
                config["source"], limit=10, include_processed=True
            )
        if not items:
            await query.edit_message_text(
                "خبری برای آزمایش در منابع پیدا نشد.",
                reply_markup=get_filter_view_menu(),
            )
            return

        prompt = str(config.get("filter_prompt") or "").strip()
        if prompt:
            selection = await select_best_news_with_ai(items, prompt, max_candidates=10)
            if not selection.get("accepted"):
                reason = html.escape(str(selection.get("reason") or "هیچ خبر مناسبی انتخاب نشد.")[:900])
                mode = (
                    "⚠️ ارزیابی AI انجام نشد؛ انتشار در این وضعیت متوقف می‌شود."
                    if not selection.get("_selection_processed")
                    else "❌ هیچ‌یک از خبرهای بررسی‌شده با فیلتر مطابقت کافی نداشت."
                )
                await query.edit_message_text(
                    f"🧪 <b>نتیجه آزمایش فیلتر — {_name(menu_key)}</b>\n"
                    f"<i>{mode}</i>\n\n"
                    f"<b>دلیل:</b> {reason}\n\n"
                    "این آزمایش هیچ پستی در کانال منتشر نمی‌کند.",
                    reply_markup=get_filter_view_menu(),
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                )
                return
            selected_index = selection.get("selected_index")
            if not isinstance(selected_index, int) or not (0 <= selected_index < len(items)):
                await query.edit_message_text(
                    "پاسخ انتخاب AI معتبر نبود؛ آزمایش متوقف شد.",
                    reply_markup=get_filter_view_menu(),
                )
                return
            selected = dict(items[selected_index])
        else:
            selection = {
                "reason": "برای این منو هنوز فیلتر توصیفی ثبت نشده؛ اولین خبر برای پیش‌نمایش انتخاب شد.",
                "relevance_score": 0, "freshness_score": 0, "information_value_score": 0,
            }
            selected = dict(items[0])

        result = selected if selected.get("skip_ai") else await process_news_with_ai(selected, "")
        if prompt and not result.get("_ai_processed"):
            await query.edit_message_text(
                "⚠️ خبر انتخاب شد اما بازنویسی AI موفق نبود؛ در حالت انتشار واقعی، خبر منتشر نخواهد شد.",
                reply_markup=get_filter_view_menu(),
            )
            return

        title = html.escape(str(result.get("title") or "—")[:300])
        body = html.escape(str(result.get("body") or "—")[:2400])
        reason = html.escape(str(selection.get("reason") or "")[:700])
        mode = "✅ انتخاب و بازنویسی AI موفق بود" if result.get("_ai_processed") else "⚠️ بازنویسی AI انجام نشد"
        scores = (
            f"ارتباط: {selection.get('relevance_score', 0)}/۱۰۰ | "
            f"تازگی: {selection.get('freshness_score', 0)}/۱۰۰ | "
            f"ارزش اطلاعاتی: {selection.get('information_value_score', 0)}/۱۰۰"
        )
        await query.edit_message_text(
            f"🧪 <b>نتیجه آزمایش فیلتر — {_name(menu_key)}</b>\n"
            f"<i>{mode}</i>\n\n"
            f"<b>دلیل انتخاب:</b> {reason}\n"
            f"<i>{scores}</i>\n\n"
            f"📰 <b>{title}</b>\n\n{body}\n\n"
            "این خروجی فقط پیش‌نمایش است و در کانال منتشر نشده.",
            reply_markup=get_filter_view_menu(),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception:
        import logging
        logging.getLogger(__name__).exception("آزمایش فیلتر AI ناموفق بود.")
        await query.edit_message_text(
            "اجرای آزمایش ناموفق بود. منبع، اتصال اینترنت سرور و لاگ خطا را بررسی کنید.",
            reply_markup=get_filter_view_menu(),
        )
