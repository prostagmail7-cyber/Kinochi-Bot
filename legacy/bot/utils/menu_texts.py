"""Reply-klaviatura matnlarini 2 tilda to'plam sifatida qaytaradi.

Handlerlarda:
    @router.message(F.text.in_(menu_texts("movies")))
"""

from __future__ import annotations

from bot.i18n import t

LANGS = ("uz", "ru")


def section_texts(section: str, key: str) -> set[str]:
    return {t(lang, f"{section}.{key}") for lang in LANGS}


def menu_texts(key: str) -> set[str]:
    return section_texts("menu", key)


def admin_texts(key: str) -> set[str]:
    return section_texts("admin", key)


def owner_texts(key: str) -> set[str]:
    return section_texts("owner", key)


def common_texts(key: str) -> set[str]:
    return section_texts("common", key)


def all_service_texts() -> set[str]:
    """Qidiruvga tushmasligi kerak bo'lgan tugma matnlari."""
    result: set[str] = set()
    for key in (
        "movies",
        "search",
        "top",
        "favorites",
        "serials",
        "genres",
        "profile",
        "premium",
        "support",
        "settings",
        "admin",
        "owner",
        "language",
        "movies_list",
        "find_code",
    ):
        result |= menu_texts(key)
    for key in (
        "add_movie",
        "add_serial",
        "edit_movie",
        "delete_movie",
        "post",
        "broadcast",
        "stats",
    ):
        result |= admin_texts(key)
    for key in ("admins", "channels_force", "channels_post", "pricing", "promo", "settings", "stats", "logs"):
        result |= owner_texts(key)
    result |= common_texts("main_menu")
    result |= common_texts("cancel")
    result |= common_texts("skip")
    return result
