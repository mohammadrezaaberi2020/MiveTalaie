"""مدیریت APIهای قدیمی و پروفایل‌های قابل تعریف توسط مدیر."""
import html
import json
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from database import (
    get_api_setting, save_api_setting, list_api_profiles, get_api_profile,
    save_api_profile, save_post_config, get_post_config,
)
from services.data_api import API_DEFAULTS, test_api

NAMES = {"weather": "آب‌وهوا", "rates": "مجموعه نرخ‌ها", "usd": "دلار", "gold": "طلا و سکه"}
CATEGORY_LABELS = {
    "rates_gold": "ارز و طلا",
    "crypto_prices": "رمزارزها",
    "weather_status": "وضعیت آب‌وهوا",
}

def _mask(value):
    if not value:
        return "تنظیم نشده"
    return "••••••" + value[-4:] if len(value) > 4 else "••••"

def _safe_url(url, key_param):
    if not url:
        return "تنظیم نشده"
    parts = urlsplit(url)
    query = [(k, "[MASKED]" if k.casefold() == (key_param or "").casefold() else v)
             for k, v in parse_qsl(parts.query, keep_blank_values=True)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))

def _kb():
    rows = []
    for key, label in NAMES.items():
        rows.append([InlineKeyboardButton(f"⚙️ {label}", callback_data=f"api_view_{key}"),
                     InlineKeyboardButton("🧪 تست", callback_data=f"api_test_{key}")])
    rows.append([InlineKeyboardButton("🔙 منوی اصلی", callback_data="back_to_main")])
    return InlineKeyboardMarkup(rows)

async def open_menu(update, context):
    q = update.callback_query
    rows = [[InlineKeyboardButton("📂 " + label, callback_data="apicat_" + category)]
            for category, label in CATEGORY_LABELS.items()]
    rows.append([InlineKeyboardButton("🔙 منوی اصلی", callback_data="back_to_main")])
    await q.answer()
    await q.edit_message_text(
        "🔌 <b>مدیریت APIها</b>\n\n"
        "برای منوی نرخ ارز و طلا، رمزارزها یا وضعیت آب‌وهوا، پروفایل API مربوط را انتخاب یا ثبت کن.",
        reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

async def view(update, context, name):
    q = update.callback_query
    row = await get_api_setting(name)
    d = API_DEFAULTS[name]
    url = (row or {}).get("url") or d[0]
    secret = (row or {}).get("secret") or d[1]
    param = (row or {}).get("key_param") or d[2]
    unit = (row or {}).get("unit") or d[3]
    text = (
        f"⚙️ <b>{NAMES[name]}</b>\n\n"
        f"آدرس: <code>{html.escape(_safe_url(url, param))}</code>\n"
        f"کلید: <code>{_mask(secret)}</code>\n"
        f"روش احراز هویت: <code>{html.escape(param or '—')}</code>\n"
        f"واحد: <code>{html.escape(unit or 'بدون واحد')}</code>\n\n"
        "برای ویرایش، اطلاعات را در یک پیام با چهار بخش جداشده با | بفرست:\n"
        "<code>URL|API_KEY|AUTH|UNIT</code>\n\n"
        "AUTH: header:X-API-Key یا bearer یا query:api_key"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ ویرایش تنظیمات", callback_data=f"api_edit_{name}")],
        [InlineKeyboardButton("🧪 تست اتصال و نمونه JSON", callback_data=f"api_test_{name}")],
        [InlineKeyboardButton("🔙 مدیریت APIها", callback_data="api_manage")],
    ])
    await q.answer()
    await q.edit_message_text(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)

async def edit(update, context, name):
    q = update.callback_query
    context.user_data["api_editing"] = name
    await q.answer()
    await q.edit_message_text(
        f"تنظیمات جدید {NAMES[name]} را با این قالب ارسال کن:\n\n"
        "<code>URL|API_KEY|AUTH|UNIT</code>\n\n"
        "AUTH: header:X-API-Key برای هدر، bearer برای توکن Bearer، query:api_key برای پارامتر URL.",
        parse_mode="HTML")

async def save_message(update, context):
    name = context.user_data.pop("api_editing", None)
    if name not in NAMES:
        return False
    parts = update.message.text.split("|")
    if len(parts) != 4:
        context.user_data["api_editing"] = name
        await update.message.reply_text("فرمت صحیح: URL|API_KEY|AUTH|UNIT")
        return True
    url, key, param, unit = [x.strip() for x in parts]
    old = await get_api_setting(name) or {}
    if key == "":
        key = old.get("secret", "") or API_DEFAULTS[name][1]
    elif key.upper() == "CLEAR":
        key = ""
    if not url.startswith(("https://", "http://")):
        context.user_data["api_editing"] = name
        await update.message.reply_text("آدرس باید با http:// یا https:// شروع شود.")
        return True
    await save_api_setting(name, url=url, secret=key, key_param=param, unit=unit)
    await update.message.reply_text(f"✅ تنظیمات {NAMES[name]} ذخیره شد. کلید: {_mask(key)}")
    return True

async def test(update, context, name):
    q = update.callback_query
    await q.answer("در حال آزمایش API...")
    try:
        status, sample = await test_api(name)
        msg = f"✅ <b>{NAMES[name]} پاسخ داد.</b>\nHTTP: <code>{status}</code>\n\n<pre>{html.escape(sample[:3000])}</pre>"
    except Exception as exc:
        msg = f"⚠️ <b>آزمایش ناموفق بود.</b>\n<code>{html.escape(str(exc)[:900])}</code>"
    await q.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 مدیریت APIها", callback_data="api_manage")]]), parse_mode="HTML")

async def open_for_menu(update, context, menu_key):
    q = update.callback_query
    context.user_data["api_menu_target"] = menu_key
    rows = [
        [InlineKeyboardButton("📂 " + CATEGORY_LABELS[menu_key], callback_data="apicat_" + menu_key)],
        [InlineKeyboardButton("🚫 بدون استفاده از API", callback_data="api_no_use")],
        [InlineKeyboardButton("🔙 بازگشت", callback_data="back_to_post_view")],
    ]
    await q.answer()
    await q.edit_message_text("🔌 <b>مدیریت API این منو</b>\nAPI موردنظر را انتخاب یا ثبت کن:", reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

async def category(update, context, category_key):
    q = update.callback_query
    if category_key not in CATEGORY_LABELS:
        await q.answer("دسته نامعتبر است.", show_alert=True)
        return
    target = context.user_data.get("api_menu_target")
    if target and target != category_key:
        await q.answer("این دسته با منوی انتخاب‌شده مطابقت ندارد.", show_alert=True)
        return
    context.user_data["api_profile_category"] = category_key
    profiles = await list_api_profiles(category_key)
    rows = [[InlineKeyboardButton("➕ افزودن API جدید", callback_data="api_profile_add")]]
    for p in profiles:
        rows.append([
            InlineKeyboardButton("🌐 " + p["name"], callback_data=f"apiselect_{p['profile_id']}"),
            InlineKeyboardButton("🧪 تست", callback_data=f"apitestprofile_{p['profile_id']}"),
            InlineKeyboardButton("✏️ ویرایش", callback_data=f"apieditprofile_{p['profile_id']}"),
        ])
    rows.append([InlineKeyboardButton("🚫 بدون استفاده از API", callback_data="api_no_use")])
    rows.append([InlineKeyboardButton("🔙 بازگشت", callback_data="api_menu_manage")])
    await q.answer()
    await q.edit_message_text(
        f"🔌 <b>{CATEGORY_LABELS[category_key]}</b>\nAPI موردنظر را انتخاب کن یا API جدید بساز:",
        reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")

async def add_profile(update, context):
    q = update.callback_query
    if not context.user_data.get("api_profile_category"):
        await q.answer("ابتدا دسته را انتخاب کن.", show_alert=True)
        return
    context.user_data["api_profile_state"] = "name"
    # پاسخ به callback فقط برای بستن حالت انتظار تلگرام است؛ timeout آن
    # نباید مانع ادامه جریان ساخت پروفایل شود.
    from telegram.error import TimedOut
    try:
        await q.answer()
    except TimedOut:
        pass
    await q.edit_message_text("نام نمایشی API را ارسال کن:")

async def select_profile(update, context, profile_id):
    q = update.callback_query
    menu_key = context.user_data.get("api_menu_target")
    profile = await get_api_profile(profile_id)
    if not profile:
        await q.answer("API پیدا نشد.", show_alert=True)
        return
    if menu_key:
        await save_post_config(menu_key, api_profile_id=str(profile_id))
        from services.scheduler import refresh_menu_job
        await refresh_menu_job(context.application.job_queue, menu_key)
        context.user_data.pop("api_menu_target", None)
        await q.answer("API برای این منو انتخاب شد.")
        from handlers.menus import show_config_view
        await show_config_view(q, await get_post_config(menu_key), menu_key)
    else:
        await q.answer()
        await q.edit_message_text(
            f"API: <b>{html.escape(profile['name'])}</b>\nURL: <code>{html.escape(profile['url'])}</code>\n"
            "نمونه JSON و مسیرهای فیلد در پروفایل ذخیره شده‌اند.", parse_mode="HTML")

async def choose_no_api(update, context):
    q = update.callback_query
    menu_key = context.user_data.get("api_menu_target")
    if not menu_key:
        await q.answer("منوی مقصد مشخص نیست.", show_alert=True)
        return
    await save_post_config(menu_key, api_profile_id="")
    from services.scheduler import refresh_menu_job
    await refresh_menu_job(context.application.job_queue, menu_key)
    context.user_data.pop("api_menu_target", None)
    await q.answer("حالت بدون API فعال شد.")
    from handlers.menus import show_config_view
    await show_config_view(q, await get_post_config(menu_key), menu_key)

async def profile_text(update, context):
    state = context.user_data.get("api_profile_state")
    if not state:
        return False
    value = update.message.text.strip()
    if state == "name":
        context.user_data["api_profile_name"] = value
        context.user_data["api_profile_state"] = "url"
        await update.message.reply_text(
            "تنظیم اتصال را در یک خط بفرست:\nURL|API_KEY|AUTH|UNIT\n"
            "AUTH: none یا header:X-API-Key یا bearer یا query:api_key")
    elif state == "url":
        parts = value.split("|", 3)
        if len(parts) != 4 or not parts[0].startswith(("http://", "https://")):
            await update.message.reply_text("فرمت صحیح: URL|API_KEY|AUTH|UNIT")
            return True
        context.user_data["api_profile_connection"] = parts
        context.user_data["api_profile_state"] = "sample"
        await update.message.reply_text("حالا نمونه خروجی JSON این API را کامل ارسال کن:")
    elif state == "sample":
        try:
            json.loads(value)
        except Exception:
            await update.message.reply_text("JSON معتبر نیست؛ نمونه را دوباره بفرست.")
            return True
        context.user_data["api_profile_sample"] = value
        context.user_data["api_profile_state"] = "mapping"
        await update.message.reply_text(
            "مسیر فیلدها را خط‌به‌خط بفرست؛ هر خط: نام_متغیر=مسیر.JSON\n"
            "مثال: dollar=data.usd.price\nدر قالب از {dollar} استفاده کن.")
    elif state == "mapping":
        mapping = {}
        for line in value.splitlines():
            if "=" in line:
                key, path = line.split("=", 1)
                key, path = key.strip(), path.strip()
                if not key or not key.isascii() or not key.replace("_", "a").isalnum() or not key[0].isalpha() or not path:
                    continue
                mapping[key] = path
        if not mapping:
            await update.message.reply_text("حداقل یک مسیر لازم است؛ مثل dollar=data.usd.price")
            return True
        url, key, auth, unit = context.user_data["api_profile_connection"]
        profile_id = await save_api_profile(
            profile_id=context.user_data.get("api_profile_edit_id"),
            category=context.user_data["api_profile_category"],
            name=context.user_data["api_profile_name"], url=url, secret=key, auth=auth,
            sample_json=context.user_data["api_profile_sample"],
            field_map_json=json.dumps(mapping, ensure_ascii=False), unit=unit)
        for k in ("api_profile_state", "api_profile_name", "api_profile_connection",
                  "api_profile_sample", "api_profile_edit_id"):
            context.user_data.pop(k, None)
        await update.message.reply_text(
            f"✅ API ذخیره شد. شناسه: {profile_id}\nاکنون از مدیریت API آن را انتخاب کن.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("↩️ بازگشت به تنظیمات منو", callback_data="back_to_post_view")]
            ])
        )
    return True

async def test_profile(update, context, profile_id):
    q = update.callback_query
    await q.answer("در حال تست API...")
    try:
        from services.data_api import fetch_profile_content
        items = await fetch_profile_content(profile_id)
        p = await get_api_profile(profile_id)
        sample = html.escape(json.dumps(items[0], ensure_ascii=False, indent=2)[:2500])
        msg = f"✅ <b>{html.escape(p['name'])} پاسخ داد.</b>\n\n<pre>{sample}</pre>"
    except Exception as exc:
        msg = f"⚠️ تست ناموفق بود:\n<code>{html.escape(str(exc)[:900])}</code>"
    await q.edit_message_text(msg, reply_markup=InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 بازگشت", callback_data="api_menu_manage")]]), parse_mode="HTML")

async def edit_profile(update, context, profile_id):
    q = update.callback_query
    p = await get_api_profile(profile_id)
    if not p:
        await q.answer("API پیدا نشد.", show_alert=True)
        return
    context.user_data["api_profile_edit_id"] = int(profile_id)
    context.user_data["api_profile_category"] = p["category"]
    context.user_data["api_profile_name"] = p["name"]
    context.user_data["api_profile_connection"] = [p["url"], p["secret"], p["auth"], p["unit"]]
    context.user_data["api_profile_sample"] = p.get("sample_json", "")
    context.user_data["api_profile_state"] = "sample"
    await q.answer()
    await q.edit_message_text(
        "نمونه JSON جدید را ارسال کن؛ سپس مسیر فیلدها را دوباره تعریف می‌کنی.")
