"""لایه دسترسی به SQLite برای تنظیمات منوها و سابقه انتشار."""

import aiosqlite
from config import DB_PATH, MAIN_MENU_ITEMS

VALID_MENU_KEYS = {key for _, key in MAIN_MENU_ITEMS}
POST_FIELDS = {"template", "schedule_time", "photo_file_id", "photo_enabled", "source", "filter_prompt", "selection_mode", "api_profile_id"}
VALID_SELECTION_MODES = {"latest", "popular"}


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA foreign_keys=ON")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS processed_source_items (
                source_key TEXT NOT NULL,
                item_id TEXT NOT NULL,
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (source_key, item_id)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS post_configs (
                menu_key TEXT PRIMARY KEY,
                template TEXT,
                schedule_time TEXT,
                photo_file_id TEXT,
                photo_enabled INTEGER NOT NULL DEFAULT 1,
                source TEXT,
                filter_prompt TEXT,
                selection_mode TEXT NOT NULL DEFAULT 'latest',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # مهاجرت امن دیتابیس نسخه‌های قبلی؛ ستون موجود دوباره ساخته نمی‌شود.
        async with db.execute("PRAGMA table_info(post_configs)") as cursor:
            columns = {row[1] for row in await cursor.fetchall()}
        if "selection_mode" not in columns:
            await db.execute("ALTER TABLE post_configs ADD COLUMN selection_mode TEXT NOT NULL DEFAULT 'latest'")
        if "photo_enabled" not in columns:
            await db.execute("ALTER TABLE post_configs ADD COLUMN photo_enabled INTEGER NOT NULL DEFAULT 1")
        if "api_profile_id" not in columns:
            await db.execute("ALTER TABLE post_configs ADD COLUMN api_profile_id TEXT")
        await db.execute("""CREATE TABLE IF NOT EXISTS api_profiles (
            profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL, name TEXT NOT NULL, url TEXT NOT NULL,
            secret TEXT NOT NULL DEFAULT '', auth TEXT NOT NULL DEFAULT 'none',
            sample_json TEXT NOT NULL DEFAULT '', field_map_json TEXT NOT NULL DEFAULT '{}',
            unit TEXT NOT NULL DEFAULT '', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS channel_posts (
            post_id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL DEFAULT '',
            entities_json TEXT NOT NULL DEFAULT '[]',
            photo_file_id TEXT,
            scheduled_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_by INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            sent_at TEXT,
            last_error TEXT
        )""")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_channel_posts_status_time ON channel_posts(status, scheduled_at)")
        await db.execute("""CREATE TABLE IF NOT EXISTS messenger_menu_settings (
            menu_key TEXT NOT NULL,
            provider TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (menu_key, provider)
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS api_settings (
            api_key TEXT PRIMARY KEY, url TEXT NOT NULL DEFAULT '', secret TEXT NOT NULL DEFAULT '',
            key_param TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT '', updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        await db.commit()


async def get_api_setting(api_key: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT api_key,url,secret,key_param,unit,updated_at FROM api_settings WHERE api_key=?", (api_key,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def save_api_setting(api_key: str, **fields):
    allowed = {"url", "secret", "key_param", "unit"}
    if api_key not in {"weather", "rates", "usd", "gold"} or set(fields) - allowed:
        raise ValueError("تنظیم API نامعتبر است.")
    current = await get_api_setting(api_key) or {"url":"", "secret":"", "key_param":"", "unit":""}
    current.update(fields)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""INSERT INTO api_settings(api_key,url,secret,key_param,unit,updated_at)
            VALUES(?,?,?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(api_key) DO UPDATE SET
            url=excluded.url,secret=excluded.secret,key_param=excluded.key_param,unit=excluded.unit,updated_at=CURRENT_TIMESTAMP""",
            (api_key,current["url"],current["secret"],current["key_param"],current["unit"]))
        await db.commit()


def _validate_menu_key(menu_key: str) -> None:
    if menu_key not in VALID_MENU_KEYS:
        raise ValueError("شناسه منو معتبر نیست.")


async def get_post_config(menu_key: str):
    _validate_menu_key(menu_key)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT menu_key, template, schedule_time, photo_file_id, photo_enabled, source,
                      filter_prompt, selection_mode, api_profile_id, updated_at
               FROM post_configs WHERE menu_key = ?""",
            (menu_key,),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def save_post_config(menu_key: str, **fields) -> None:
    """فقط فیلدهای مجاز را به‌روزرسانی می‌کند و سایر مقادیر را حفظ می‌کند."""
    _validate_menu_key(menu_key)
    unknown = set(fields) - POST_FIELDS
    if unknown:
        raise ValueError(f"فیلد غیرمجاز برای ذخیره: {', '.join(sorted(unknown))}")
    if not fields:
        return
    for name, value in fields.items():
        if name == "photo_enabled":
            if not isinstance(value, bool):
                raise TypeError("مقدار photo_enabled باید True یا False باشد.")
            continue
        if value is not None and not isinstance(value, str):
            raise TypeError(f"مقدار {name} باید متن باشد.")
        if isinstance(value, str) and len(value) > 12000:
            raise ValueError(f"مقدار {name} بیش از حد طولانی است.")
    if "schedule_time" in fields and fields["schedule_time"] is not None:
        import re
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", fields["schedule_time"]):
            raise ValueError("زمان باید با قالب HH:MM باشد.")
    if "selection_mode" in fields and fields["selection_mode"] not in VALID_SELECTION_MODES:
        raise ValueError("روش انتخاب خبر معتبر نیست.")

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("BEGIN IMMEDIATE")
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT template, schedule_time, photo_file_id, photo_enabled, source, filter_prompt, selection_mode, api_profile_id "
            "FROM post_configs WHERE menu_key = ?", (menu_key,)
        ) as cursor:
            row = await cursor.fetchone()
        current = dict(row) if row else {field: None for field in POST_FIELDS}
        current.setdefault("selection_mode", "latest")
        if current.get("photo_enabled") is None:
            current["photo_enabled"] = 1
        current.update(fields)
        if not current.get("selection_mode"):
            current["selection_mode"] = "latest"
        await db.execute(
            """INSERT INTO post_configs
               (menu_key, template, schedule_time, photo_file_id, photo_enabled, source, filter_prompt, selection_mode, api_profile_id, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(menu_key) DO UPDATE SET
                 template=excluded.template,
                 schedule_time=excluded.schedule_time,
                 photo_file_id=excluded.photo_file_id,
                 photo_enabled=excluded.photo_enabled,
                 source=excluded.source,
                 filter_prompt=excluded.filter_prompt,
                 selection_mode=excluded.selection_mode,
                 api_profile_id=excluded.api_profile_id,
                 updated_at=CURRENT_TIMESTAMP""",
            (menu_key, current.get("template"), current.get("schedule_time"),
             current.get("photo_file_id"), int(bool(current.get("photo_enabled", 1))), current.get("source"),
             current.get("filter_prompt"), current.get("selection_mode", "latest"), current.get("api_profile_id")),
        )
        await db.commit()


async def get_all_configs():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT menu_key, template, schedule_time, photo_file_id, photo_enabled, source,
                      filter_prompt, selection_mode, api_profile_id, updated_at
               FROM post_configs
               WHERE template IS NOT NULL AND template != ''
                 AND schedule_time IS NOT NULL
                 AND (photo_enabled = 0 OR photo_file_id IS NOT NULL)
                 AND ((source IS NOT NULL AND source != '') OR api_profile_id IS NOT NULL)"""
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]


async def get_filter_prompt(menu_key: str):
    config = await get_post_config(menu_key)
    return config.get("filter_prompt") if config else None


async def save_filter_prompt(menu_key: str, prompt: str) -> None:
    await save_post_config(menu_key, filter_prompt=prompt)


async def is_source_item_processed(source_key: str, item_id: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT 1 FROM processed_source_items WHERE source_key = ? AND item_id = ? LIMIT 1",
            (source_key, item_id),
        ) as cursor:
            return await cursor.fetchone() is not None


async def mark_source_item_processed(source_key: str, item_id: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO processed_source_items (source_key, item_id) VALUES (?, ?)",
            (source_key, item_id),
        )
        await db.commit()


async def get_all_post_configs():
    """تمام تنظیمات ثبت‌شده را برمی‌گرداند؛ حتی تنظیمات ناقص و بدون زمان‌بندی."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT menu_key, template, schedule_time, photo_file_id, photo_enabled, source,
                      filter_prompt, selection_mode, api_profile_id, updated_at
               FROM post_configs ORDER BY menu_key"""
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]


API_CATEGORIES = {"rates_gold", "crypto_prices", "weather_status"}

async def list_api_profiles(category=None):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if category:
            cur = await db.execute("SELECT * FROM api_profiles WHERE category=? ORDER BY profile_id", (category,))
        else:
            cur = await db.execute("SELECT * FROM api_profiles ORDER BY category,profile_id")
        return [dict(x) for x in await cur.fetchall()]

async def get_api_profile(profile_id):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM api_profiles WHERE profile_id=?", (int(profile_id),))
        row = await cur.fetchone()
        return dict(row) if row else None

async def save_api_profile(profile_id=None, **data):
    allowed={"category","name","url","secret","auth","sample_json","field_map_json","unit"}
    if set(data)-allowed or data.get("category") not in API_CATEGORIES:
        raise ValueError("اطلاعات پروفایل API معتبر نیست.")
    if not data.get("name") or not str(data.get("url","")).startswith(("https://","http://")):
        raise ValueError("نام و URL معتبر الزامی است.")
    async with aiosqlite.connect(DB_PATH) as db:
        if profile_id:
            await db.execute("""UPDATE api_profiles SET category=?,name=?,url=?,secret=?,auth=?,sample_json=?,field_map_json=?,unit=?,updated_at=CURRENT_TIMESTAMP WHERE profile_id=?""",
                (data["category"],data["name"],data["url"],data.get("secret",""),data.get("auth","none"),data.get("sample_json",""),data.get("field_map_json","{}"),data.get("unit",""),int(profile_id)))
        else:
            cur=await db.execute("""INSERT INTO api_profiles(category,name,url,secret,auth,sample_json,field_map_json,unit) VALUES(?,?,?,?,?,?,?,?)""",
                (data["category"],data["name"],data["url"],data.get("secret",""),data.get("auth","none"),data.get("sample_json",""),data.get("field_map_json","{}"),data.get("unit","")))
            profile_id=cur.lastrowid
        await db.commit()
    return int(profile_id)


# Independent scheduled channel posts
async def create_channel_post(text, entities_json, photo_file_id, scheduled_at, created_by):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO channel_posts(text,entities_json,photo_file_id,scheduled_at,status,created_by) VALUES(?,?,?,?, 'pending',?)",
            (text or "", entities_json or "[]", photo_file_id, scheduled_at, created_by),
        )
        await db.commit()
        return int(cur.lastrowid)


async def get_channel_post(post_id):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM channel_posts WHERE post_id=?", (int(post_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def list_channel_posts():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("""SELECT * FROM channel_posts
            ORDER BY CASE status WHEN 'pending' THEN 0 WHEN 'failed' THEN 1 ELSE 2 END,
            scheduled_at ASC, post_id DESC""") as cur:
            return [dict(row) for row in await cur.fetchall()]


async def update_channel_post(post_id, **fields):
    allowed = {"text", "entities_json", "photo_file_id", "scheduled_at"}
    if not fields or set(fields) - allowed:
        raise ValueError("فیلدهای ویرایش پست معتبر نیستند.")
    assignments = ", ".join(f"{key}=?" for key in fields)
    values = list(fields.values()) + [int(post_id)]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"UPDATE channel_posts SET {assignments}, status='pending', last_error=NULL WHERE post_id=? AND status='pending'",
            values,
        )
        await db.commit()


async def delete_channel_post(post_id):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM channel_posts WHERE post_id=?", (int(post_id),))
        await db.commit()


async def set_channel_post_status(post_id, status, error=None):
    if status not in {"pending", "sent", "failed"}:
        raise ValueError("وضعیت پست معتبر نیست.")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""UPDATE channel_posts SET status=?, last_error=?,
            sent_at=CASE WHEN ?='sent' THEN CURRENT_TIMESTAMP ELSE sent_at END
            WHERE post_id=?""", (status, error, status, int(post_id)))
        await db.commit()


# ---------- فعال‌سازی انتشار در پیام‌رسان‌های ایرانی ----------

VALID_MESSENGERS = {"eitaa", "rubika", "bale"}


async def get_messenger_menu_settings(menu_key: str):
    _validate_menu_key(menu_key)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT provider, enabled FROM messenger_menu_settings WHERE menu_key=?",
            (menu_key,),
        ) as cur:
            rows = await cur.fetchall()
    return {row["provider"]: bool(row["enabled"]) for row in rows}


async def is_messenger_enabled(menu_key: str, provider: str) -> bool:
    _validate_menu_key(menu_key)
    if provider not in VALID_MESSENGERS:
        raise ValueError("پیام‌رسان انتخاب‌شده معتبر نیست.")
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT enabled FROM messenger_menu_settings WHERE menu_key=? AND provider=?",
            (menu_key, provider),
        ) as cur:
            row = await cur.fetchone()
    return bool(row and row[0])


async def set_messenger_enabled(menu_key: str, provider: str, enabled: bool) -> None:
    _validate_menu_key(menu_key)
    if provider not in VALID_MESSENGERS or not isinstance(enabled, bool):
        raise ValueError("تنظیم پیام‌رسان معتبر نیست.")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO messenger_menu_settings(menu_key,provider,enabled,updated_at)
               VALUES(?,?,?,CURRENT_TIMESTAMP)
               ON CONFLICT(menu_key,provider) DO UPDATE SET
                 enabled=excluded.enabled, updated_at=CURRENT_TIMESTAMP""",
            (menu_key, provider, int(enabled)),
        )
        await db.commit()
