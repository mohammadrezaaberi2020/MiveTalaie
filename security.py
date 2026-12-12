"""کنترل دسترسی مشترک برای همه ورودی‌های ربات."""

from config import AUTHORIZED_USER_IDS


def is_authorized_user(update) -> bool:
    """فقط شناسه‌های مجاز در گفت‌وگوی خصوصی اجازه استفاده دارند."""
    user = update.effective_user
    chat = update.effective_chat
    return bool(
        user
        and chat
        and chat.type == "private"
        and user.id in AUTHORIZED_USER_IDS
    )


def is_authenticated(context) -> bool:
    """وضعیت ورود فقط برای نشست جاری کاربر نگهداری می‌شود."""
    return bool(context.user_data.get("authenticated", False))


def clear_user_session(context) -> None:
    """پاک‌کردن وضعیت ورود و جریان‌های نیمه‌کاره کاربر."""
    for key in (
        "authenticated", "state", "current_menu", "current_filter",
        "pending_config",
    ):
        context.user_data.pop(key, None)
