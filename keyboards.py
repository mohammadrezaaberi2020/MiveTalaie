from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from config import MAIN_MENU_ITEMS, FILTER_MENU_ITEM, TIME_OPTIONS


def get_main_menu():
    buttons = [[InlineKeyboardButton(text, callback_data=f"menu_{key}")] for text, key in MAIN_MENU_ITEMS]
    buttons.extend([
        [InlineKeyboardButton("📅 مشاهده برنامه‌ریزی‌ها", callback_data="show_schedules")],
        [InlineKeyboardButton("⚡ پست سریع", callback_data="quick_post_menu")],
        [InlineKeyboardButton(FILTER_MENU_ITEM[0], callback_data=FILTER_MENU_ITEM[1])],
    ])
    return InlineKeyboardMarkup(buttons)


def get_quick_post_menu():
    buttons = [
        [InlineKeyboardButton(f"⚡ پست سریع {text}", callback_data=f"quick_post_{key}")]
        for text, key in MAIN_MENU_ITEMS
    ]
    buttons.append([InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="back_to_main")])
    return InlineKeyboardMarkup(buttons)


def get_post_view_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ ویرایش", callback_data="edit_post")],
        [InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="back_to_main")],
    ])


def get_setup_menu():
    """دکمهٔ ثابت خروج از مراحل ایجاد تنظیمات."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="back_to_main")],
    ])


def get_edit_submenu(menu_key=None):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📝 قالب", callback_data="edit_template")],
        [InlineKeyboardButton("⏰ زمان‌بندی", callback_data="edit_schedule")],
        [InlineKeyboardButton("🎯 روش انتخاب خبر", callback_data="edit_selection_mode")],
        [InlineKeyboardButton("🖼️ عکس ثابت دسته", callback_data="edit_photo")],
        [InlineKeyboardButton("📷 ارسال عکس در پست", callback_data="edit_photo_mode")],
        [InlineKeyboardButton("🔗 منبع", callback_data="edit_source")],
        *([[InlineKeyboardButton("🔌 مدیریت API", callback_data="api_menu_manage")]]
          if menu_key in {"rates_gold", "crypto_prices", "weather_status"} else []),
        [InlineKeyboardButton("🔙 بازگشت به نمایش قالب", callback_data="back_to_post_view")],
    ])


def get_filter_menu():
    buttons = [[InlineKeyboardButton(f"🔍 فیلتر توصیفی {text}", callback_data=f"filter_{key}")] for text, key in MAIN_MENU_ITEMS]
    buttons.extend([
        [InlineKeyboardButton("📅 مشاهده برنامه‌ریزی‌ها", callback_data="show_schedules")],
        [InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="back_to_main")],
    ])
    return InlineKeyboardMarkup(buttons)


def get_filter_view_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ ویرایش", callback_data="edit_filter_prompt")],
        [InlineKeyboardButton("🧪 آزمایش AI روی آخرین خبر", callback_data="test_filter_ai")],
        [InlineKeyboardButton("🔙 بازگشت به منوی فیلتر توصیفی", callback_data="back_to_filter_menu")],
    ])


def get_time_selector(creating=False):
    rows = []
    for index in range(0, len(TIME_OPTIONS), 2):
        pair = TIME_OPTIONS[index:index + 2]
        rows.append([InlineKeyboardButton(label, callback_data=f"time_{value}") for label, value in pair])
    if creating:
        rows.append([InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="back_to_main")])
    return InlineKeyboardMarkup(rows)


def get_selection_mode_selector(current="latest"):
    latest = "✅ جدیدترین خبر" if current == "latest" else "🕒 جدیدترین خبر"
    popular = "✅ محبوب‌ترین خبر" if current == "popular" else "🔥 محبوب‌ترین خبر"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(latest, callback_data="selection_latest")],
        [InlineKeyboardButton(popular, callback_data="selection_popular")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="back_to_post_view")],
    ])


def get_photo_mode_selector(current=True, creating=False):
    enabled = "✅ ارسال عکس فعال" if current else "📷 ارسال عکس فعال"
    disabled = "🚫 بدون عکس فعال" if not current else "🚫 ارسال بدون عکس"
    rows = [
        [InlineKeyboardButton(enabled, callback_data="photo_mode_enabled")],
        [InlineKeyboardButton(disabled, callback_data="photo_mode_disabled")],
    ]
    if creating:
        rows.append([InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="back_to_main")])
    else:
        rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="back_to_post_view")])
    return InlineKeyboardMarkup(rows)
