"""JSON asosidagi tarjimon."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from bot.config import settings
from bot.database.models import Language

logger = logging.getLogger(__name__)

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
_FALLBACK_LANG = Language.UZ


def normalize_lang(lang: Any) -> Language:
    """Har xil kirishni Language enum ga aylantiradi."""
    if isinstance(lang, Language):
        return lang
    if isinstance(lang, str):
        value = lang.strip().lower()
        for item in Language:
            if item.value == value:
                return item
    try:
        return Language(settings.default_language)
    except ValueError:
        return _FALLBACK_LANG


class Translator:
    """JSON fayllardan tarjimalarni yuklab, kalit bo'yicha qaytaradi."""

    def __init__(self, locales_dir: Path = LOCALES_DIR) -> None:
        self.locales_dir = locales_dir
        self._data: dict[Language, dict[str, Any]] = {}
        self._reload()

    def _reload(self) -> None:
        for lang in Language:
            path = self.locales_dir / f"{lang.value}.json"
            try:
                with path.open(encoding="utf-8") as f:
                    self._data[lang] = json.load(f)
            except FileNotFoundError:
                logger.warning("Tarjima fayli topilmadi: %s", path)
                self._data[lang] = {}
            except json.JSONDecodeError:
                logger.exception("Tarjima faylida JSON xatosi: %s", path)
                self._data[lang] = {}

    def reload(self) -> None:
        """Tarjimalarni qayta yuklash (fayllar o'zgarganda)."""
        self._reload()

    @staticmethod
    def _lookup(data: dict[str, Any], key: str) -> str | None:
        node: Any = data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return None
            node = node[part]
        return node if isinstance(node, str) else None

    def get(self, lang: Any, key: str, /, **kwargs) -> str:
        language = normalize_lang(lang)

        text = self._lookup(self._data.get(language, {}), key)
        if text is None and language != _FALLBACK_LANG:
            text = self._lookup(self._data.get(_FALLBACK_LANG, {}), key)
        if text is None:
            logger.debug("Tarjima kaliti topilmadi: %s (%s)", key, language.value)
            return key

        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError, ValueError):
                logger.warning("Tarjima formatida xato: %s", key)
                return text
        return text

    def language_name(self, lang: Any) -> str:
        language = normalize_lang(lang)
        return self.get(language, f"lang.{language.value}")
