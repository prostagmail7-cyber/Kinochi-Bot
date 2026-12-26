"""Owner panel: adminlar, kanallar, narxlar, promo, sozlamalar, statistika, loglar."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from html import escape

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import settings
from bot.database.models import Admin, AdminRole, ChannelType, User
from bot.database.queries import admins as admins_q
from bot.database.queries import audit as audit_q
from bot.database.queries import channels as channels_q
from bot.database.queries import promo as promo_q
from bot.database.queries import settings as settings_q
from bot.database.queries import stats as stats_q
from bot.database.queries import users as users_q
from bot.filters.admin import IsOwner
from bot.handlers.common import safe_edit, send_welcome
from bot.i18n import normalize_lang, t
from bot.keyboards.callbacks import ConfirmCB, OwnerCB
from bot.keyboards.owner import (
    PRICE_KEYS,
    SETTING_KEYS,
    TEXT_SETTING_KEYS,
    admin_confirm_kb,
    admins_list_kb,
    channel_confirm_kb,
    channels_list_kb,
    owner_back_kb,
    owner_cancel_kb,
    pricing_kb,
    promo_confirm_kb,
    promos_list_kb,
    settings_kb,
)
from bot.services import pricing
from bot.states.owner import AddAdmin, AddChannel, CreatePromo, EditSetting, SetPrice
from bot.utils.formatting import fmt_number, fmt_price
from bot.utils.menu_texts import common_texts, menu_texts, owner_texts

router = Router(name="owner")
router.message.filter(IsOwner())
router.callback_query.filter(IsOwner())

logger = logging.getLogger(__name__)

OWNER_STATES = (AddChannel, AddAdmin, SetPrice, CreatePromo, EditSetting)
CANCEL_TEXTS = common_texts("cancel")

_SECTION_ACTIONS = {
    "admins",
    "force",
    "post",
    "pricing",
    "promo",
    "settings",
    "stats",
    "logs",
}

_PRICE_ASK_KEYS = {
    "price_1m": "owner.ask_price_1m",
    "price_3m": "owner.ask_price_3m",
    "default_movie_price": "owner.ask_price_movie",
    "stars_price_1m": "owner.ask_price_stars_1m",
    "stars_price_3m": "owner.ask_price_stars_3m",
    "stars_price_movie": "owner.ask_price_stars_movie",
}

_STARS_KEYS = {"stars_price_1m", "stars_price_3m", "stars_price_movie"}

_PROMO_RE = re.compile(r"^[A-Z0-9_-]{3,32}$")
_SUPPORT_RE = re.compile(r"^@[A-Za-z0-9_]{4,31}$")
_TME_RE = re.compile(
    r"^(?:https?://)?(?:t|telegram)\.me/(?P<name>[A-Za-z0-9_]{4,32})/?$"
)
_TME_C_RE = re.compile(
    r"^(?:https?://)?(?:t|telegram)\.me/c/(?P<id>\d+)(?:/\d+)?/?$"
)
_INVITE_RE = re.compile(
    r"^(?:https?://)?(?:t|telegram)\.me/(?:\+|joinchat/)[A-Za-z0-9_-]{5,}/?$"
)
_USERNAME_RE = re.compile(r"^@?([A-Za-z][A-Za-z0-9_]{4,31})$")


def _section_labels() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for action in _SECTION_ACTIONS:
        for label in owner_texts(action):
            mapping[label] = action
    return mapping


SECTION_LABELS = _section_labels()


# ------------------------------------------------------------------
#  Yordamchilar
# ------------------------------------------------------------------
def _panel_text(lang) -> str:
    return t(lang, "owner.panel_title")


async def _respond(
    target: Message | CallbackQuery,
    text: str,
    keyboard: InlineKeyboardMarkup | None = None,
    *,
    toast: str | None = None,
) -> None:
    if isinstance(target, CallbackQuery):
        await safe_edit(target, text, keyboard)
        await target.answer(toast or "")
    else:
        await target.answer(text, reply_markup=keyboard)


async def _audit(
    session: AsyncSession,
    actor: Message | CallbackQuery,
    action: str,
    **details: object,
) -> None:
    from_user = getattr(actor, "from_user", None)
    await audit_q.log_action(
        session,
        admin_user_id=getattr(from_user, "id", None),
        action=action,
        details=details,
    )


async def _show_panel(
    target: Message | CallbackQuery, state: FSMContext, lang
) -> None:
    await state.clear()
    text = _panel_text(lang)
    if isinstance(target, CallbackQuery):
        await safe_edit(target, text)
        await target.answer()
    else:
        from bot.keyboards.reply import owner_menu_kb

        await target.answer(text, reply_markup=owner_menu_kb(lang))


async def _section_view(
    session: AsyncSession, lang, action: str
) -> tuple[str, InlineKeyboardMarkup]:
    if action == "admins":
        admins = await admins_q.list_admins(session)
        text = t(lang, "owner.admins_title", count=len(admins))
        if not admins:
            text += "\n\n" + t(lang, "owner.admins_empty")
        return text, admins_list_kb(admins, lang)

    if action in {"force", "post"}:
        ch_type = ChannelType.FORCE if action == "force" else ChannelType.POST
        channels = await channels_q.list_channels(
            session, type=ch_type, active_only=False
        )
        title_key = (
            "owner.channels_force_title"
            if action == "force"
            else "owner.channels_post_title"
        )
        text = t(lang, title_key, count=len(channels))
        if not channels:
            text += "\n\n" + t(lang, "owner.channels_empty")
        if action == "post":
            text += "\n\n" + t(lang, "owner.post_hint")
        return text, channels_list_kb(channels, lang, ch_type=ch_type)

    if action == "pricing":
        prices = await pricing.get_prices(session)
        return t(lang, "owner.pricing_title"), pricing_kb(prices, lang)

    if action == "promo":
        promos = await promo_q.list_promos(session)
        text = t(lang, "owner.promo_title", count=len(promos))
        if not promos:
            text += "\n\n" + t(lang, "owner.promos_empty")
        text += "\n\n" + t(lang, "owner.promos_hint")
        return text, promos_list_kb(promos, lang)

    if action == "settings":
        values = await settings_q.get_all(session)
        values.setdefault("support_username", settings.support_username)
        return (
            t(lang, "owner.settings_title") + "\n\n" + t(lang, "owner.settings_hint"),
            settings_kb(values, lang),
        )

    if action == "stats":
        return await _stats_view(session, lang)

    if action == "logs":
        return await _logs_view(session, lang)

    return _panel_text(lang), owner_back_kb(lang)


async def _render_section(
    target: Message | CallbackQuery,
    session: AsyncSession,
    lang,
    action: str,
    *,
    prefix: str | None = None,
    toast: str | None = None,
) -> None:
    text, keyboard = await _section_view(session, lang, action)
    if prefix:
        text = f"{prefix}\n\n{text}"
    await _respond(target, text, keyboard, toast=toast)


async def _stats_view(session: AsyncSession, lang) -> tuple[str, InlineKeyboardMarkup]:
    overview = await stats_q.get_overview(session)
    extra = await stats_q.get_owner_extra(session)
    top = await stats_q.top_movies(session, limit=5)
    daily = await stats_q.daily_new_users(session, days=7)

    lines = [
        t(lang, "owner.stats_header"),
        "━━━━━━━━━━━━━━",
        t(lang, "owner.stats_users", count=fmt_number(overview["users"])),
        t(lang, "owner.stats_today", count=fmt_number(overview["today_users"])),
        t(lang, "owner.stats_premium", count=fmt_number(overview["premium"])),
        t(lang, "owner.stats_movies", count=fmt_number(overview["movies"])),
        t(lang, "owner.stats_episodes", count=fmt_number(extra["episodes"])),
        t(lang, "owner.stats_views", count=fmt_number(overview["views"])),
        t(lang, "owner.stats_revenue", amount=fmt_price(overview["revenue"])),
        t(lang, "owner.stats_payments", count=fmt_number(extra["payments"])),
        t(
            lang,
            "owner.stats_channels",
            force=fmt_number(extra["force_channels"]),
            post=fmt_number(extra["post_channels"]),
        ),
        t(lang, "owner.stats_promos", count=fmt_number(extra["active_promos"])),
    ]

    if top:
        lines += ["", t(lang, "owner.stats_top_title")]
        for index, (title, views) in enumerate(top, start=1):
            lines.append(
                t(
                    lang,
                    "owner.stats_top_line",
                    i=index,
                    title=escape(str(title)),
                    views=fmt_number(views),
                )
            )

    if daily:
        lines += ["", t(lang, "owner.stats_daily_title")]
        for day, count in daily:
            label = str(day)[5:] if day else "—"
            lines.append(
                t(lang, "owner.stats_daily_line", day=label, count=fmt_number(count))
            )

    return "\n".join(lines), owner_back_kb(lang)


async def _logs_view(session: AsyncSession, lang) -> tuple[str, InlineKeyboardMarkup]:
    entries = await audit_q.list_logs(session, limit=20)
    text = t(lang, "owner.logs_title", count=len(entries))
    if not entries:
        text += "\n\n" + t(lang, "owner.logs_empty")
        return text, owner_back_kb(lang)

    lines = [text, "━━━━━━━━━━━━━━"]
    for entry in entries:
        created = entry.created_at
        if isinstance(created, datetime):
            stamp = created.strftime("%m-%d %H:%M")
        else:
            stamp = "—"
        lines.append(
            t(
                lang,
                "owner.log_line",
                id=entry.id,
                action=entry.action,
                tg=entry.admin_user_id or "—",
                time=stamp,
            )
        )
    return "\n".join(lines), owner_back_kb(lang)


def _channel_ref(value: str) -> str | int | None:
    raw = value.strip()
    if not raw:
        return None
    match = _TME_C_RE.match(raw)
    if match:
        return int(f"-100{match.group('id')}")
    match = _TME_RE.match(raw)
    if match:
        return f"@{match.group('name')}"
    if raw.startswith("-") and raw.lstrip("-").isdigit():
        try:
            return int(raw)
        except ValueError:
            return None
    if raw.lstrip("-").isdigit():
        try:
            return int(raw)
        except ValueError:
            return None
    match = _USERNAME_RE.match(raw)
    if match:
        return f"@{match.group(1)}"
    return None


async def _resolve_channel(bot: Bot, value: str):
    ref = _channel_ref(value)
    if ref is None:
        return None
    try:
        return await bot.get_chat(ref)
    except (TelegramBadRequest, TelegramForbiddenError) as error:
        logger.warning("Kanal aniqlanmadi (%r): %s", value, error)
        return None


async def _bot_is_admin(bot: Bot, chat_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    except (TelegramBadRequest, TelegramForbiddenError) as error:
        logger.warning("Kanal adminligini tekshirib bo'lmadi (%s): %s", chat_id, error)
        return False
    return member.status in {"administrator", "creator"}


async def _bot_can_post(bot: Bot, chat_id: int) -> bool:
    """Post kanalda botga «Post messages» huquqi yetarlimi."""
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    except (TelegramBadRequest, TelegramForbiddenError) as error:
        logger.warning("Post huquqini tekshirib bo'lmadi (%s): %s", chat_id, error)
        return False
    if member.status == "creator":
        return True
    if member.status != "administrator":
        return False
    return getattr(member, "can_post_messages", True) is not False


async def _channel_invite_link(
    bot: Bot, chat, *, create: bool = True
) -> str | None:
    link = getattr(chat, "invite_link", None)
    if link:
        return link
    username = getattr(chat, "username", None)
    if username:
        return f"https://t.me/{username}"
    if not create:
        return None
    try:
        invite = await bot.create_chat_invite_link(chat_id=chat.id, name="Kino bot")
        return invite.invite_link
    except (TelegramBadRequest, TelegramForbiddenError) as error:
        logger.warning(
            "Taklif havolasini yaratib bo'lmadi (%s): %s", chat.id, error
        )
        return None


# ------------------------------------------------------------------
#  Panel kirish / bekor qilish
# ------------------------------------------------------------------
@router.message(Command("owner"))
@router.message(F.text.in_(menu_texts("owner")))
async def open_owner_panel(
    message: Message, state: FSMContext, lang
) -> None:
    await _show_panel(message, state, lang)


@router.callback_query(OwnerCB.filter(F.action == "panel"))
async def panel_callback(
    callback: CallbackQuery, state: FSMContext, lang
) -> None:
    await _show_panel(callback, state, lang)


@router.callback_query(OwnerCB.filter(F.action == "cancel"))
async def cancel_callback(
    callback: CallbackQuery, state: FSMContext, lang
) -> None:
    await _show_panel(callback, state, lang)


@router.message(StateFilter(*OWNER_STATES), F.text.in_(CANCEL_TEXTS))
@router.message(Command("cancel"), StateFilter(*OWNER_STATES))
async def cancel_flow(message: Message, state: FSMContext, lang) -> None:
    await _show_panel(message, state, lang)


@router.message(F.text.in_(common_texts("main_menu")))
async def main_menu_message(
    message: Message,
    session: AsyncSession,
    user: User,
    state: FSMContext,
    lang,
) -> None:
    await state.clear()
    await send_welcome(message, session, user, lang)


@router.callback_query(OwnerCB.filter(F.action.in_(_SECTION_ACTIONS)))
async def section_callback(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    await state.clear()
    await _render_section(callback, session, lang, callback_data.action)


@router.message(F.text.in_(set(SECTION_LABELS)))
async def section_message(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    action = SECTION_LABELS.get((message.text or "").strip())
    if action is None:
        return
    await state.clear()
    await _render_section(message, session, lang, action)


# ------------------------------------------------------------------
#  Adminlar
# ------------------------------------------------------------------
@router.callback_query(OwnerCB.filter(F.action == "adm_add"))
async def admin_add_start(
    callback: CallbackQuery, state: FSMContext, lang
) -> None:
    await state.clear()
    await state.set_state(AddAdmin.tg_id)
    if callback.message is not None:
        await callback.message.answer(
            t(lang, "owner.ask_admin_id"), reply_markup=owner_cancel_kb(lang)
        )
    await callback.answer()


@router.message(AddAdmin.tg_id, F.text)
async def admin_add_save(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    user: User,
    lang,
) -> None:
    raw = (message.text or "").strip()
    try:
        tg_id = int(raw)
    except ValueError:
        await message.answer(t(lang, "admin.invalid_number"))
        return
    if tg_id <= 0:
        await message.answer(t(lang, "admin.invalid_number"))
        return

    target_user = await users_q.get_by_tg_id(session, tg_id)
    if target_user is None:
        await message.answer(t(lang, "owner.admin_user_not_found"))
        return
    if await admins_q.is_admin(session, target_user.id):
        await message.answer(t(lang, "owner.admin_exists"))
        return

    await admins_q.add_admin(
        session,
        user_id=target_user.id,
        role=AdminRole.ADMIN,
        permissions={"movies": True, "broadcast": True},
        added_by=user.tg_id,
    )
    await _audit(
        session, message, "owner_admin_add", tg_id=tg_id, user_id=target_user.id
    )
    await session.commit()
    await state.clear()
    await _render_section(
        message, session, lang, "admins", prefix=t(lang, "owner.admin_added")
    )


@router.callback_query(OwnerCB.filter(F.action == "adm_info"))
async def admin_info(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    lang,
) -> None:
    admin = await session.get(Admin, callback_data.item_id)
    if admin is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    target_user = admin.user
    role = t(
        lang,
        "owner.role_owner" if admin.role == AdminRole.OWNER else "owner.role_admin",
    )
    created = admin.created_at.strftime("%Y-%m-%d") if admin.created_at else "—"
    text = t(
        lang,
        "owner.admin_info",
        name=escape(target_user.full_name or str(target_user.tg_id)),
        tg_id=target_user.tg_id,
        role=role,
        date=created,
    )
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "common.back"),
                    callback_data=OwnerCB(action="admins").pack(),
                )
            ]
        ]
    )
    await _respond(callback, text, keyboard)


@router.callback_query(OwnerCB.filter(F.action == "adm_del"))
async def admin_delete_ask(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    lang,
) -> None:
    admin = await session.get(Admin, callback_data.item_id)
    if admin is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    if admin.role == AdminRole.OWNER:
        await callback.answer(
            t(lang, "owner.admin_cannot_remove_owner"), show_alert=True
        )
        return
    name = escape(admin.user.full_name or str(admin.user.tg_id))
    await _respond(
        callback,
        t(lang, "owner.admin_confirm_remove", name=name),
        admin_confirm_kb(admin, lang),
    )


@router.callback_query(ConfirmCB.filter(F.action == "owner_adm_del"))
async def admin_delete(
    callback: CallbackQuery,
    callback_data: ConfirmCB,
    session: AsyncSession,
    lang,
) -> None:
    admin = await session.get(Admin, callback_data.item_id)
    if admin is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    if admin.role == AdminRole.OWNER:
        await callback.answer(
            t(lang, "owner.admin_cannot_remove_owner"), show_alert=True
        )
        return
    tg_id = admin.user.tg_id
    await admins_q.remove_admin(session, admin)
    await _audit(session, callback, "owner_admin_remove", tg_id=tg_id)
    await session.commit()
    await _render_section(
        callback, session, lang, "admins", toast=t(lang, "owner.admin_removed")
    )


# ------------------------------------------------------------------
#  Kanallar
# ------------------------------------------------------------------
@router.callback_query(OwnerCB.filter(F.action.startswith("ch_add_")))
async def channel_add_start(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    state: FSMContext,
    lang,
) -> None:
    raw_type = callback_data.action.removeprefix("ch_add_")
    try:
        ch_type = ChannelType(raw_type)
    except ValueError:
        await callback.answer(t(lang, "errors.generic"), show_alert=True)
        return
    await state.clear()
    await state.set_state(AddChannel.chat_id)
    await state.update_data(channel_type=ch_type.value)
    prompt_key = (
        "owner.channel_ask_force"
        if ch_type == ChannelType.FORCE
        else "owner.channel_ask_post"
    )
    if callback.message is not None:
        await callback.message.answer(
            t(lang, prompt_key), reply_markup=owner_cancel_kb(lang)
        )
    await callback.answer()


@router.message(AddChannel.chat_id, F.text | F.forward_from_chat)
async def channel_add_save(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    try:
        ch_type = ChannelType(data.get("channel_type", ChannelType.FORCE.value))
    except ValueError:
        ch_type = ChannelType.FORCE

    value = (message.text or "").strip()
    forwarded = message.forward_from_chat
    if forwarded is not None:
        # Kanaldan forward qilingan xabar — chat_id ni to'g'ridan-to'g'ri olamiz
        if getattr(forwarded, "type", None) != "channel":
            await message.answer(t(lang, "owner.channel_forward_wrong"))
            return
        try:
            chat = await bot.get_chat(forwarded.id)
        except (TelegramBadRequest, TelegramForbiddenError) as error:
            logger.warning("Forward kanalini olishda xato: %s", error)
            chat = forwarded
    else:
        if _INVITE_RE.match(value):
            await message.answer(t(lang, "owner.channel_invite_unsupported"))
            return
        chat = await _resolve_channel(bot, value)

    if chat is None:
        await message.answer(t(lang, "owner.channel_not_found"))
        return

    existing = await channels_q.get_by_chat_id(session, chat.id)
    if existing is not None:
        await message.answer(t(lang, "owner.channel_exists"))
        return

    if not await _bot_is_admin(bot, chat.id):
        await message.answer(t(lang, "owner.channel_not_admin"))
        return

    if ch_type == ChannelType.POST and not await _bot_can_post(bot, chat.id):
        await message.answer(t(lang, "owner.channel_no_post_right"))
        return

    # Post kanal uchun taklif havolasi shart emas — faqat chat_id yetarli
    invite_link = await _channel_invite_link(
        bot, chat, create=ch_type == ChannelType.FORCE
    )
    if ch_type == ChannelType.FORCE and invite_link is None:
        await message.answer(t(lang, "owner.channel_link_error"))
        return

    total = await channels_q.count_channels(session)
    await channels_q.add_channel(
        session,
        chat_id=chat.id,
        title=chat.title or str(chat.id),
        invite_link=invite_link,
        type=ch_type,
        sort_order=total + 1,
    )
    await _audit(
        session,
        message,
        "owner_channel_add",
        chat_id=chat.id,
        title=chat.title or "",
        type=ch_type.value,
    )
    await session.commit()
    await state.clear()
    logger.info(
        "Kanal qo'shildi: chat_id=%s title=%r type=%s",
        chat.id,
        chat.title,
        ch_type.value,
    )
    action = "force" if ch_type == ChannelType.FORCE else "post"
    await _render_section(
        message, session, lang, action, prefix=t(lang, "owner.channel_added")
    )


@router.callback_query(OwnerCB.filter(F.action == "ch_toggle"))
async def channel_toggle(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    lang,
) -> None:
    channel = await channels_q.get_by_id(session, callback_data.item_id)
    if channel is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    channel = await channels_q.set_active(session, channel, not channel.is_active)
    await _audit(
        session,
        callback,
        "owner_channel_toggle",
        chat_id=channel.chat_id,
        active=channel.is_active,
    )
    await session.commit()
    action = "force" if channel.type == ChannelType.FORCE else "post"
    toast_key = (
        "owner.channel_toggled_on"
        if channel.is_active
        else "owner.channel_toggled_off"
    )
    await _render_section(callback, session, lang, action, toast=t(lang, toast_key))


@router.callback_query(OwnerCB.filter(F.action == "ch_del"))
async def channel_delete_ask(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    lang,
) -> None:
    channel = await channels_q.get_by_id(session, callback_data.item_id)
    if channel is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    await _respond(
        callback,
        t(
            lang,
            "owner.channel_confirm_remove",
            title=escape(channel.title or str(channel.chat_id)),
        ),
        channel_confirm_kb(channel, lang),
    )


@router.callback_query(ConfirmCB.filter(F.action == "owner_ch_del"))
async def channel_delete(
    callback: CallbackQuery,
    callback_data: ConfirmCB,
    session: AsyncSession,
    lang,
) -> None:
    channel = await channels_q.get_by_id(session, callback_data.item_id)
    if channel is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    action = "force" if channel.type == ChannelType.FORCE else "post"
    chat_id = channel.chat_id
    await channels_q.remove_channel(session, channel)
    await _audit(session, callback, "owner_channel_remove", chat_id=chat_id)
    await session.commit()
    await _render_section(
        callback, session, lang, action, toast=t(lang, "owner.channel_removed")
    )


# ------------------------------------------------------------------
#  Narxlar
# ------------------------------------------------------------------
@router.callback_query(OwnerCB.filter(F.action.startswith("price_")))
async def price_start(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    state: FSMContext,
    lang,
) -> None:
    key = callback_data.action.removeprefix("price_")
    if key not in PRICE_KEYS:
        await callback.answer(t(lang, "errors.generic"), show_alert=True)
        return
    await state.clear()
    await state.set_state(SetPrice.value)
    await state.update_data(price_key=key)
    if callback.message is not None:
        await callback.message.answer(
            t(lang, _PRICE_ASK_KEYS[key]), reply_markup=owner_cancel_kb(lang)
        )
    await callback.answer()


@router.message(SetPrice.value, F.text)
async def price_save(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    key = data.get("price_key", "")
    if key not in PRICE_KEYS:
        await state.clear()
        await _show_panel(message, state, lang)
        return

    raw = (message.text or "").strip().replace(" ", "").replace(",", "")
    try:
        value = int(raw)
    except ValueError:
        await message.answer(t(lang, "owner.price_invalid"))
        return

    if key in _STARS_KEYS:
        if not (1 <= value <= 1_000_000):
            await message.answer(t(lang, "owner.price_invalid"))
            return
    elif not (0 <= value <= 100_000_000_000):
        await message.answer(t(lang, "owner.price_invalid"))
        return

    await settings_q.set_setting(session, key, str(value))
    await _audit(session, message, "owner_price_update", key=key, value=value)
    await session.commit()
    await state.clear()
    await _render_section(
        message, session, lang, "pricing", prefix=t(lang, "owner.price_saved")
    )


# ------------------------------------------------------------------
#  Promo-kodlar
# ------------------------------------------------------------------
@router.callback_query(OwnerCB.filter(F.action == "promo_add"))
async def promo_add_start(
    callback: CallbackQuery, state: FSMContext, lang
) -> None:
    await state.clear()
    await state.set_state(CreatePromo.code)
    if callback.message is not None:
        await callback.message.answer(
            t(lang, "owner.ask_promo_code"), reply_markup=owner_cancel_kb(lang)
        )
    await callback.answer()


@router.message(CreatePromo.code, F.text)
async def promo_code_value(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    code = (message.text or "").strip().upper().replace(" ", "")
    if not _PROMO_RE.match(code):
        await message.answer(t(lang, "owner.promo_invalid_code"))
        return
    if await promo_q.get_by_code(session, code) is not None:
        await message.answer(t(lang, "owner.promo_exists"))
        return
    await state.update_data(promo_code=code)
    await state.set_state(CreatePromo.days)
    await message.answer(
        t(lang, "owner.ask_promo_days"), reply_markup=owner_cancel_kb(lang)
    )


@router.message(CreatePromo.days, F.text)
async def promo_days_value(
    message: Message, state: FSMContext, lang
) -> None:
    try:
        days = int((message.text or "").strip())
    except ValueError:
        await message.answer(t(lang, "owner.promo_invalid_days"))
        return
    if not (1 <= days <= 3650):
        await message.answer(t(lang, "owner.promo_invalid_days"))
        return
    await state.update_data(promo_days=days)
    await state.set_state(CreatePromo.max_uses)
    await message.answer(
        t(lang, "owner.ask_promo_max_uses"), reply_markup=owner_cancel_kb(lang)
    )


@router.message(CreatePromo.max_uses, F.text)
async def promo_max_uses_value(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    try:
        max_uses = int((message.text or "").strip())
    except ValueError:
        await message.answer(t(lang, "owner.promo_invalid_max"))
        return
    if not (0 <= max_uses <= 1_000_000):
        await message.answer(t(lang, "owner.promo_invalid_max"))
        return

    data = await state.get_data()
    code = str(data.get("promo_code", ""))
    days = int(data.get("promo_days", 30))
    if not code:
        await state.clear()
        await _show_panel(message, state, lang)
        return

    promo = await promo_q.create_promo(
        session, code=code, days=days, max_uses=max_uses
    )
    await _audit(
        session,
        message,
        "owner_promo_create",
        code=code,
        days=days,
        max_uses=max_uses,
    )
    await session.commit()
    await state.clear()

    limit_text = "∞" if max_uses == 0 else str(max_uses)
    details = t(
        lang,
        "owner.promo_created_details",
        code=promo.code,
        days=promo.days,
        max_uses=limit_text,
    )
    await _render_section(message, session, lang, "promo", prefix=details)


@router.callback_query(OwnerCB.filter(F.action == "promo_toggle"))
async def promo_toggle(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    lang,
) -> None:
    promo = await promo_q.get_by_id(session, callback_data.item_id)
    if promo is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    promo.is_active = not promo.is_active
    await _audit(
        session,
        callback,
        "owner_promo_toggle",
        code=promo.code,
        active=promo.is_active,
    )
    await session.commit()
    toast_key = (
        "owner.promo_toggled_on" if promo.is_active else "owner.promo_toggled_off"
    )
    await _render_section(callback, session, lang, "promo", toast=t(lang, toast_key))


@router.callback_query(OwnerCB.filter(F.action == "promo_del"))
async def promo_delete_ask(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    lang,
) -> None:
    promo = await promo_q.get_by_id(session, callback_data.item_id)
    if promo is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    await _respond(
        callback,
        t(lang, "owner.promo_confirm_delete", code=promo.code),
        promo_confirm_kb(promo, lang),
    )


@router.callback_query(ConfirmCB.filter(F.action == "owner_promo_del"))
async def promo_delete(
    callback: CallbackQuery,
    callback_data: ConfirmCB,
    session: AsyncSession,
    lang,
) -> None:
    promo = await promo_q.get_by_id(session, callback_data.item_id)
    if promo is None:
        await callback.answer(t(lang, "common.not_found"), show_alert=True)
        return
    code = promo.code
    await session.delete(promo)
    await _audit(session, callback, "owner_promo_remove", code=code)
    await session.commit()
    await _render_section(
        callback, session, lang, "promo", toast=t(lang, "owner.promo_deleted")
    )


# ------------------------------------------------------------------
#  Sozlamalar
# ------------------------------------------------------------------
@router.callback_query(OwnerCB.filter(F.action.startswith("toggle_")))
async def setting_toggle(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    lang,
) -> None:
    key = callback_data.action.removeprefix("toggle_")
    if key not in SETTING_KEYS:
        await callback.answer(t(lang, "errors.generic"), show_alert=True)
        return
    current = await settings_q.get_bool(session, key, default=False)
    await settings_q.set_setting(session, key, "false" if current else "true")
    await _audit(
        session, callback, "owner_setting_update", key=key, value=not current
    )
    await session.commit()
    await _render_section(
        callback, session, lang, "settings", toast=t(lang, "owner.setting_saved")
    )


@router.callback_query(OwnerCB.filter(F.action.startswith("settext_")))
async def setting_text_start(
    callback: CallbackQuery,
    callback_data: OwnerCB,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    key = callback_data.action.removeprefix("settext_")
    if key not in TEXT_SETTING_KEYS:
        await callback.answer(t(lang, "errors.generic"), show_alert=True)
        return
    current = await settings_q.get_setting(session, key)
    if current is None and key == "support_username":
        current = settings.support_username
    await state.clear()
    await state.set_state(EditSetting.value)
    await state.update_data(setting_key=key)
    if callback.message is not None:
        shown = current or "—"
        await callback.message.answer(
            t(lang, "owner.ask_setting_text", current=escape(shown)),
            reply_markup=owner_cancel_kb(lang),
        )
    await callback.answer()


@router.message(EditSetting.value, F.text)
async def setting_text_save(
    message: Message,
    session: AsyncSession,
    state: FSMContext,
    lang,
) -> None:
    data = await state.get_data()
    key = data.get("setting_key", "")
    if key not in TEXT_SETTING_KEYS:
        await state.clear()
        await _show_panel(message, state, lang)
        return

    value = (message.text or "").strip()
    if key == "support_username":
        if not _SUPPORT_RE.match(value):
            await message.answer(t(lang, "owner.support_invalid"))
            return
    elif not (2 <= len(value) <= 2000):
        await message.answer(t(lang, "owner.setting_invalid_text"))
        return

    await settings_q.set_setting(session, key, value)
    await _audit(session, message, "owner_setting_update", key=key)
    await session.commit()
    await state.clear()
    await _render_section(
        message, session, lang, "settings", prefix=t(lang, "owner.setting_saved")
    )


# ------------------------------------------------------------------
#  Statistika / loglar / asosiy menyu (callback)
# ------------------------------------------------------------------
@router.callback_query(OwnerCB.filter(F.action == "main_menu"))
async def back_to_main_menu(
    callback: CallbackQuery,
    session: AsyncSession,
    user: User,
    state: FSMContext,
    lang,
) -> None:
    await state.clear()
    await send_welcome(callback, session, user, lang)


__all__ = ["router"]
