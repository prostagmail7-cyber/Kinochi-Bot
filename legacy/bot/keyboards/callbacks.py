"""CallbackData sxemalari — barcha inline tugmalar uchun markazlashgan."""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class LangCB(CallbackData, prefix="lng"):
    code: str


class MenuCB(CallbackData, prefix="mn"):
    action: str


class MovieCB(CallbackData, prefix="mv"):
    action: str          # view | watch | save | unsave | share | similar | episodes | later
    movie_id: int
    page: int = 1
    src: str = "movies"  # movies | top | serials | genre | search | favorites
    extra: str = ""      # genre_id kabi qo'shimcha


class PageCB(CallbackData, prefix="pg"):
    section: str         # movies | serials | top | favorites | search | genre
    page: int
    extra: str = ""      # genre_id yoki query kabi qo'shimcha


class GenreCB(CallbackData, prefix="gn"):
    genre_id: int
    page: int = 1


class EpisodeCB(CallbackData, prefix="ep"):
    movie_id: int
    episode_id: int


class PremiumCB(CallbackData, prefix="pr"):
    action: str          # buy | promo
    movie_id: int = 0


class PayCB(CallbackData, prefix="pay"):
    provider: str        # click | payme | stars
    kind: str            # sub1m | sub3m | movie
    movie_id: int = 0


class SubCheckCB(CallbackData, prefix="sc"):
    action: str = "check"


class AdminCB(CallbackData, prefix="adm"):
    action: str
    item_id: int = 0


class AdminGenreCB(CallbackData, prefix="ag"):
    genre_id: int


class OwnerCB(CallbackData, prefix="own"):
    action: str
    item_id: int = 0


class ConfirmCB(CallbackData, prefix="cf"):
    action: str
    item_id: int = 0


class NoopCB(CallbackData, prefix="noop"):
    value: str = ""


class HistoryCB(CallbackData, prefix="hs"):
    action: str          # pick | clear
    value: str = ""      # history item id
