from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from config import MAIN_MENU_ITEMS, FILTER_MENU_ITEM, TIME_OPTIONS


def get_main_menu():
    buttons = [[InlineKeyboardButton(text, callback_data=f"menu_{key}")] for text, key in MAIN_MENU_ITEMS]
    buttons.extend([
        [InlineKeyboardButton("📨 پست ارسالی کانال", callback_data="cp_open")],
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


def get_post_view_menu(menu_key):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ ویرایش", callback_data="edit_post")],
        [InlineKeyboardButton("🟠 ایتا", callback_data=f"ms:open:eitaa:{menu_key}")],
        [InlineKeyboardButton("🔵 روبیکا", callback_data=f"ms:open:rubika:{menu_key}")],
        [InlineKeyboardButton("🟢 بله", callback_data=f"ms:open:bale:{menu_key}")],
        [InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="back_to_main")],
    ])


def get_messenger_settings_menu(provider, menu_key, enabled):
    labels = {"eitaa": "ایتا", "rubika": "روبیکا", "bale": "بله"}
    title = labels[provider]
    toggle_text = f"🚫 غیرفعال‌سازی ارسال به {title}" if enabled else f"✅ فعال‌سازی ارسال به {title}"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(toggle_text, callback_data=f"ms:toggle:{provider}:{menu_key}")],
        [InlineKeyboardButton("⚡ تست سریع", callback_data=f"ms:test:{provider}:{menu_key}")],
        [InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data=f"ms:back:{provider}:{menu_key}")],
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



# Scheduled channel-post keyboards
def get_channel_posts_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📋 مشاهده پست‌ها", callback_data="cp_list")],
        [InlineKeyboardButton("➕ ایجاد پست جدید", callback_data="cp_create")],
        [InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="cp_main")],
    ])


def get_channel_post_edit_menu(post_id, has_photo):
    action = "cp_remove_photo" if has_photo else "cp_add_photo"
    label = "🗑 حذف عکس" if has_photo else "🖼 افزودن عکس"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, callback_data=f"{action}_{post_id}")],
        [InlineKeyboardButton("✏️ ویرایش پست", callback_data=f"cp_edit_content_{post_id}")],
        [InlineKeyboardButton("🗓 ویرایش زمان‌بندی", callback_data=f"cp_edit_time_{post_id}")],
        [InlineKeyboardButton("🗑 حذف پست", callback_data=f"cp_delete_{post_id}")],
        [InlineKeyboardButton("🔙 بازگشت به پست‌های کانال", callback_data="cp_list")],
    ])


def get_channel_calendar(year, month):
    import calendar
    rows = [[
        InlineKeyboardButton("‹", callback_data=f"cp_month_{year:04d}{month:02d}_-1"),
        InlineKeyboardButton(f"{year:04d}/{month:02d}", callback_data="cp_noop"),
        InlineKeyboardButton("›", callback_data=f"cp_month_{year:04d}{month:02d}_1"),
    ], [InlineKeyboardButton(x, callback_data="cp_noop") for x in ("ش", "ی", "د", "س", "چ", "پ", "ج")]]
    for week in calendar.Calendar(firstweekday=5).monthdayscalendar(year, month):
        rows.append([InlineKeyboardButton(str(day) if day else "·",
            callback_data=f"cp_day_{year:04d}{month:02d}{day:02d}" if day else "cp_noop") for day in week])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="cp_open")])
    return InlineKeyboardMarkup(rows)


def get_channel_hours():
    rows = [[InlineKeyboardButton(f"{h:02d}", callback_data=f"cp_hour_{h:02d}") for h in range(i, i+4)] for i in range(0,24,4)]
    rows.append([InlineKeyboardButton("🔙 بازگشت به تقویم", callback_data="cp_calendar_back")])
    return InlineKeyboardMarkup(rows)


def get_channel_minutes():
    rows = [[InlineKeyboardButton(f"{m:02d}", callback_data=f"cp_minute_{m:02d}") for m in range(i,i+10)] for i in range(0,60,10)]
    rows.append([InlineKeyboardButton("🔙 بازگشت به ساعت", callback_data="cp_hours_back")])
    return InlineKeyboardMarkup(rows)
