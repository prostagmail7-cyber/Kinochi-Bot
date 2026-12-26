"""Admin paneli keyboards."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.database.models import Episode, Movie


def admin_panel_keyboard(is_owner: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="➕ Kino qo‘shish", callback_data="admin:add")],
        [
            InlineKeyboardButton(text="🎬 Kinolarni boshqarish", callback_data="admin:movies:0"),
            InlineKeyboardButton(text="🔎 Kino qidirish", callback_data="admin:find"),
        ],
        [
            InlineKeyboardButton(text="📊 Statistika", callback_data="admin:stats"),
            InlineKeyboardButton(text="🏠 Foydalanuvchi menyusi", callback_data="menu:home"),
        ],
    ]
    if is_owner:
        rows.append([InlineKeyboardButton(text="👑 Egasi paneli", callback_data="owner:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_movie_keyboard(movie: Movie, is_owner: bool = False) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="✏️ Kinoni tahrirlash", callback_data=f"adm:edit:{movie.id}"),
            InlineKeyboardButton(text="👁 Foydalanuvchi sifatida ko‘rish", callback_data=f"movie:{movie.id}"),
        ]
    ]
    if movie.is_series:
        rows.append(
            [
                InlineKeyboardButton(
                    text="➕ Qism qo‘shish", callback_data=f"adm:epadd:{movie.id}"
                ),
                InlineKeyboardButton(
                    text="🎞 Qismlar", callback_data=f"adm:eps:{movie.id}:0"
                ),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(text="📢 Kanallarga joylash", callback_data=f"adm:post:{movie.id}"),
            InlineKeyboardButton(text="🗑 O‘chirish", callback_data=f"adm:del:{movie.id}"),
        ]
    )
    rows.append(
        [InlineKeyboardButton(text="⬅️ Admin paneli", callback_data="admin:home")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def edit_fields_keyboard(movie: Movie) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Nomi", callback_data=f"adm:editf:{movie.id}:title"),
                InlineKeyboardButton(text="Yili", callback_data=f"adm:editf:{movie.id}:year"),
            ],
            [
                InlineKeyboardButton(text="Mamlakat", callback_data=f"adm:editf:{movie.id}:country"),
                InlineKeyboardButton(text="Janrlar", callback_data=f"adm:editf:{movie.id}:genres"),
            ],
            [
                InlineKeyboardButton(text="Reyting", callback_data=f"adm:editf:{movie.id}:rating"),
                InlineKeyboardButton(
                    text="Tavsif", callback_data=f"adm:editf:{movie.id}:description"
                ),
            ],
            [
                InlineKeyboardButton(text="Afisha", callback_data=f"adm:editf:{movie.id}:poster"),
                InlineKeyboardButton(
                    text="VIP: " + ('YOQILGAN' if movie.is_vip else 'O‘CHIRILGAN'),
                    callback_data=f"adm:togglevip:{movie.id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"🎞 480p {'✅' if movie.file_480 else '—'}",
                    callback_data=f"adm:mfq:{movie.id}:480",
                ),
                InlineKeyboardButton(
                    text=f"🎞 720p {'✅' if movie.file_720 else '—'}",
                    callback_data=f"adm:mfq:{movie.id}:720",
                ),
                InlineKeyboardButton(
                    text=f"🎞 1080p {'✅' if movie.file_1080 else '—'}",
                    callback_data=f"adm:mfq:{movie.id}:1080",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Faollik: " + ('YOQILGAN' if movie.is_active else 'O‘CHIRILGAN'),
                    callback_data=f"adm:toggleactive:{movie.id}",
                )
            ],
            [InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"adm:movie:{movie.id}")],
        ]
    )


def kind_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🎬 Alohida kino", callback_data="adm:kind:movie"),
                InlineKeyboardButton(text="📺 Serial", callback_data="adm:kind:series"),
            ],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adm:cancel")],
        ]
    )


def vip_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Ha, faqat VIP uchun", callback_data="adm:vip:yes"),
                InlineKeyboardButton(text="Yo‘q, bepul", callback_data="adm:vip:no"),
            ],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adm:cancel")],
        ]
    )


def add_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Kinoni saqlash", callback_data="adm:save_movie")],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="adm:cancel")],
        ]
    )


def delete_confirm_keyboard(movie: Movie) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Ha, butunlay o‘chirish", callback_data=f"adm:delok:{movie.id}"
                )
            ],
            [InlineKeyboardButton(text="⬅️ Bekor qilish", callback_data=f"adm:movie:{movie.id}")],
        ]
    )


def episode_admin_keyboard(episode: Episode, movie_id: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    quality_row: list[InlineKeyboardButton] = []
    for quality in ("480", "720", "1080"):
        quality_row.append(
            InlineKeyboardButton(
                text=f"🔄 {quality}p", callback_data=f"adm:epq:{episode.id}:{quality}"
            )
        )
    rows.append(quality_row)
    rows.append(
        [
            InlineKeyboardButton(text="✏️ Nomini tahrirlash", callback_data=f"adm:eptitle:{episode.id}"),
            InlineKeyboardButton(text="🗑 O‘chirish", callback_data=f"adm:epdel:{episode.id}"),
        ]
    )
    rows.append(
        [
            InlineKeyboardButton(
                text="⬅️ Qismlar ro‘yxati",
                callback_data=f"adm:eps:{movie_id}:0",
            ),
            InlineKeyboardButton(text="🎬 Kino", callback_data=f"adm:movie:{movie_id}"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def episode_add_confirm_keyboard(movie_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Qismni saqlash", callback_data="adm:ep_save")],
            [
                InlineKeyboardButton(
                    text="❌ Bekor qilish", callback_data=f"adm:movie:{movie_id}"
                )
            ],
        ]
    )


def episode_delete_keyboard(episode: Episode, movie_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Qismni o‘chirish", callback_data=f"adm:epdelok:{episode.id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Bekor qilish", callback_data=f"adm:ep:{episode.id}"
                )
            ],
        ]
    )
