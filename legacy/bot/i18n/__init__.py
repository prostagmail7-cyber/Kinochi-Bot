"""Ko'p tillilik (i18n) tizimi.

Foydalanish:
    from bot.i18n import t
    text = t(user.language, "start.welcome", name="Ali", bot_name="@bot")
"""

from __future__ import annotations

from bot.i18n.translator import Translator, normalize_lang

_translator = Translator()


def t(lang, key: str, /, **kwargs) -> str:
    """Tarjima matnini qaytaradi (o'rinbosarlar bilan)."""
    return _translator.get(lang, key, **kwargs)


def get_translator() -> Translator:
    return _translator


__all__ = ["t", "get_translator", "normalize_lang", "Translator"]
