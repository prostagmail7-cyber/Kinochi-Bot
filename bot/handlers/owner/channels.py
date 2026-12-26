"""Owner sponsor-channel and public post-channel management."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.database.models import PostChannel, SponsorChannel, SponsorKind
from bot.database.queries import sponsors as sponsors_q
from bot.filters.access import IsOwner
from bot.handlers.common import safe_edit_text
from bot.keyboards.owner import post_channels_keyboard, sponsor_list_keyboard
from bot.states.owner import AddPostChannel, AddSponsor

logger = logging.getLogger(__name__)
router = Router(name="owner-channels")
router.message.filter(IsOwner())
router.callback_query.filter(IsOwner())


def _cancel_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="owner:cancel")]]
    )


def _skip(text: str | None) -> bool:
    return (text or "").strip().lower() in {"/skip", "skip", "-", "none"}


def _sponsor_text(sponsors: list[SponsorChannel]) -> str:
    if not sponsors:
        return "<b>📢 Homiy kanallar</b>\n\nHomiylar sozlanmagan."
    lines = ["<b>📢 Homiy kanallar</b>", ""]
    for sponsor in sponsors:
        expiry = sponsor.expires_at.strftime("%Y-%m-%d") if sponsor.expires_at else 'muddatsiz'
        lines.append(
            f"<b>{escape(sponsor.title or str(sponsor.chat_id))}</b> · {sponsor.kind.value}\n"
            f"   <code>{sponsor.chat_id}</code> · "
            f"{'🟢 faol' if sponsor.is_active else '🔴 faol emas'} · "
            f"{sponsor.current_members:,} ta a’zo\n"
            f"   Eng kam: {sponsor.min_members or '—'} · Muddati: {expiry}"
        )
    return "\n".join(lines)


def _posts_text(channels: list[PostChannel]) -> str:
    if not channels:
        return "<b>📣 Post kanallari</b>\n\nPost kanallari sozlanmagan."
    lines = ["<b>📣 Post kanallari</b>", ""]
    for channel in channels:
        lines.append(
            f"{'🟢' if channel.is_active else '🔴'} "
            f"<b>{escape(channel.title or str(channel.chat_id))}</b> "
            f"· <code>{channel.chat_id}</code>"
        )
    return "\n".join(lines)


async def _render_sponsors(callback: CallbackQuery, session: AsyncSession) -> None:
    sponsors = await sponsors_q.list_all(session)
    await safe_edit_text(callback, _sponsor_text(sponsors), sponsor_list_keyboard(sponsors))


async def _send_sponsors(message: Message, session: AsyncSession) -> None:
    sponsors = await sponsors_q.list_all(session)
    await message.answer(_sponsor_text(sponsors), reply_markup=sponsor_list_keyboard(sponsors))


async def _render_posts(callback: CallbackQuery, session: AsyncSession) -> None:
    channels = await sponsors_q.list_post_channels(session, active_only=False)
    await safe_edit_text(callback, _posts_text(channels), post_channels_keyboard(channels))


async def _send_posts(message: Message, session: AsyncSession) -> None:
    channels = await sponsors_q.list_post_channels(session, active_only=False)
    await message.answer(_posts_text(channels), reply_markup=post_channels_keyboard(channels))


async def _resolve_target(message: Message) -> dict | str:
    bot = message.bot
    chat = None

    if message.forward_from_chat is not None:
        try:
            chat = await bot.get_chat(message.forward_from_chat.id)
        except Exception:  # noqa: BLE001
            chat = message.forward_from_chat
    elif message.forward_from is not None and message.forward_from.is_bot:
        username = message.forward_from.username
        return {
            "chat_id": message.forward_from.id,
            "title": message.forward_from.first_name or username or str(message.forward_from.id),
            "username": username,
            "kind": SponsorKind.BOT.value,
            "chat_type": "private",
            "default_link": f"https://t.me/{username}" if username else None,
            "members": 0,
        }
    elif message.text:
        raw = message.text.strip()
        try:
            chat = await bot.get_chat(int(raw) if raw.lstrip("-").isdigit() else raw)
        except Exception as error:  # noqa: BLE001
            return f"Chatni aniqlab bo‘lmadi: {error}"

    if chat is None:
        return "Chat ID sini yoki @username ni yuboring yoxud kanal/botdan xabar uzating."

    chat_type = getattr(chat.type, "value", chat.type)
    if chat_type == "private":
        if not chat.username:
            return "Homiy bot ochiq @username ga ega bo‘lishi kerak."
        return {
            "chat_id": chat.id,
            "title": chat.first_name or chat.username,
            "username": chat.username,
            "kind": SponsorKind.BOT.value,
            "chat_type": chat_type,
            "default_link": f"https://t.me/{chat.username}",
            "members": 0,
        }
    if chat_type == "channel":
        kind = SponsorKind.CHANNEL.value
    elif chat_type in {"group", "supergroup"}:
        kind = SponsorKind.GROUP.value
    else:
        return "Bu chat turi qo‘llab-quvvatlanmaydi. Kanal, guruh yoki botdan foydalaning."

    try:
        member = await bot.get_chat_member(chat.id, bot.id)
        status = getattr(member.status, "value", member.status)
        if status not in {"administrator", "creator"}:
            return "Bot shu kanal yoki guruhda admin bo‘lishi kerak."
    except Exception as error:  # noqa: BLE001
        return f"Botning adminlik huquqlarini tekshirib bo‘lmadi: {error}"

    members = 0
    try:
        members = await bot.get_chat_member_count(chat.id)
    except Exception:  # noqa: BLE001
        pass

    return {
        "chat_id": chat.id,
        "title": chat.title or chat.username or str(chat.id),
        "username": chat.username,
        "kind": kind,
        "chat_type": chat_type,
        "default_link": f"https://t.me/{chat.username}" if chat.username else None,
        "members": members,
    }


def _parse_expiry(raw: str) -> datetime | None:
    if _skip(raw):
        return None
    if raw.isdigit():
        days = int(raw)
        return datetime.now(timezone.utc) + timedelta(days=min(days, 3650)) if days > 0 else None
    return datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=timezone.utc) + timedelta(days=1)


@router.callback_query(F.data == "owner:sponsors")
async def sponsors_panel(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    await _render_sponsors(callback, session)


@router.callback_query(F.data == "owner:sp:add")
async def add_sponsor_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddSponsor.chat)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>➕ Homiy qo‘shish</b>\n\n"
        "Kanal/guruh ID sini yoki @username ni yuboring yoxud xabar uzating: "
        "kanal/guruhdan.\n\n"
        "Hamkor <b>bot</b> uchun o‘sha botdan xabar uzating yoki "
        "uning raqamli ID sini yuboring. Bot kanal va guruhlarda admin bo‘lishi kerak.",
        _cancel_markup(),
    )


@router.message(AddSponsor.chat)
async def sponsor_chat(message: Message, state: FSMContext) -> None:
    resolved = await _resolve_target(message)
    if isinstance(resolved, str):
        await message.answer(resolved)
        return
    await state.update_data(**resolved)
    await state.set_state(AddSponsor.title)
    await message.answer(
        f"<b>Homiy nomi</b>\n\nAniqlandi: <b>{escape(resolved['title'])}</b>\n"
        "Ko‘rsatiladigan nomni yuboring yoki /skip buyrug‘ini kiriting.",
        reply_markup=_cancel_markup(),
    )


@router.message(AddSponsor.title, F.text)
async def sponsor_title(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    title = data.get("title") if _skip(message.text) else (message.text or "").strip()[:255]
    if not title:
        await message.answer("Nomni yuboring.")
        return
    await state.update_data(title=title)
    await state.set_state(AddSponsor.link)
    hint = data.get("default_link") or "yopiq kanallar uchun majburiy"
    await message.answer(
        f"<b>Taklif havolasi</b>\n\nt.me taklif havolasini yuboring yoki /skip bilan ushbu qiymatdan foydalaning: "
        f"<code>{escape(hint)}</code>.",
        reply_markup=_cancel_markup(),
    )


@router.message(AddSponsor.link, F.text)
async def sponsor_link(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    link = data.get("default_link") if _skip(message.text) else (message.text or "").strip()
    if not link:
        await message.answer(
            "Yopiq chatning ochiq havolasi yo‘q. Taklif havolasini yuboring."
        )
        return
    if not link.startswith(("https://", "http://", "tg://")):
        await message.answer("To‘g‘ri https://t.me/... havolasini yuboring yoki /skip buyrug‘ini kiriting.")
        return
    await state.update_data(invite_link=link)
    await state.set_state(AddSponsor.min_members)
    await message.answer(
        "<b>A’zolar soniga qarab o‘chirish</b>\n\n"
        "Obunachilarning eng kam sonini yuboring (0 = o‘chirilgan).\n"
        "A’zolar soni shu qiymatdan kamayganda homiy avtomatik o‘chiriladi."
    )


@router.message(AddSponsor.min_members, F.text)
async def sponsor_min_members(message: Message, state: FSMContext) -> None:
    try:
        min_members = int((message.text or "").strip())
        if min_members < 0:
            raise ValueError
    except ValueError:
        await message.answer("Manfiy bo‘lmagan butun son yuboring (o‘chirish uchun 0).")
        return
    await state.update_data(min_members=min_members)
    await state.set_state(AddSponsor.expiry)
    await message.answer(
        "<b>Amal qilish muddati</b>\n\nBugundan boshlab kunlar sonini (masalan, 30), sana "
        "<code>YYYY-MM-DD</code> yoki muddatsiz qilish uchun /skip buyrug‘ini kiriting."
    )


@router.message(AddSponsor.expiry, F.text)
async def sponsor_expiry(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    try:
        expires_at = _parse_expiry((message.text or "").strip())
    except ValueError:
        await message.answer("Kunlar sonini yoki YYYY-MM-DD shaklidagi sanani yuboring yoxud /skip buyrug‘ini kiriting.")
        return
    await state.update_data(expires_at=expires_at.isoformat() if expires_at else None)
    data = await state.get_data()
    if data.get("kind") == SponsorKind.BOT.value:
        await state.set_state(AddSponsor.verification)
        await message.answer(
            "<b>Hamkor botni tasdiqlash</b>\n\n"
            "Umumiy maxfiy kalit yuboring yoki /auto orqali yarating.\n"
            "Hamkor bot so‘rov yuboradi: <code>POST /sponsor/verify</code> bilan: "
            "<code>{sponsor_id, user_id, secret}</code>."
        )
        return
    await _finalize_sponsor(message, state, session, None)


@router.message(AddSponsor.verification, F.text)
async def sponsor_verification(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    raw = (message.text or "").strip()
    if not raw:
        await message.answer("Maxfiy kalit yuboring yoki /auto buyrug‘ini kiriting.")
        return
    secret = secrets.token_urlsafe(24) if raw.lower() == "/auto" else raw[:128]
    await _finalize_sponsor(message, state, session, secret)


async def _finalize_sponsor(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    secret: str | None,
) -> None:
    data = await state.get_data()
    existing = await sponsors_q.get_by_chat_id(session, int(data["chat_id"]))
    if existing is not None:
        await state.clear()
        await message.answer("Bu chat allaqachon homiy sifatida sozlangan.")
        await _send_sponsors(message, session)
        return

    expires_at = None
    if data.get("expires_at"):
        expires_at = datetime.fromisoformat(data["expires_at"]).astimezone(timezone.utc)

    sponsor = await sponsors_q.add(
        session,
        chat_id=int(data["chat_id"]),
        title=data.get("title") or "",
        kind=SponsorKind(data.get("kind") or "channel"),
        username=data.get("username"),
        invite_link=data.get("invite_link"),
        min_members=int(data.get("min_members") or 0),
        expires_at=expires_at,
        verification_secret=secret,
        added_by=message.from_user.id,
        current_members=int(data.get("members") or 0),
    )
    await state.clear()
    extra = ""
    if sponsor.kind == SponsorKind.BOT and secret:
        extra = (
            f"\n\n🔑 Tasdiqlash kaliti:\n<code>{escape(secret)}</code>\n"
            f"Homiy ID si: <code>{sponsor.id}</code>"
        )
    await message.answer(f"✅ Homiy qo‘shildi: <b>{escape(sponsor.title)}</b>{extra}")
    await _send_sponsors(message, session)


@router.callback_query(F.data.startswith("owner:sp:toggle:"))
async def toggle_sponsor(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        sponsor_id = int(callback.data.split(":")[3])
    except (ValueError, IndexError):
        await callback.answer("Homiy noto‘g‘ri.", show_alert=True)
        return
    sponsor = await sponsors_q.get(session, sponsor_id)
    if sponsor is None:
        await callback.answer("Homiy topilmadi.", show_alert=True)
        return
    active = await sponsors_q.toggle(session, sponsor)
    await callback.answer("🟢 Homiy yoqildi." if active else "🔴 Homiy o‘chirildi.")
    await _render_sponsors(callback, session)


@router.callback_query(F.data.startswith("owner:sp:del:"))
async def delete_sponsor_confirm(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        sponsor_id = int(callback.data.split(":")[3])
    except (ValueError, IndexError):
        await callback.answer("Homiy noto‘g‘ri.", show_alert=True)
        return
    sponsor = await sponsors_q.get(session, sponsor_id)
    if sponsor is None:
        await callback.answer("Homiy topilmadi.", show_alert=True)
        return
    await callback.answer()
    await safe_edit_text(
        callback,
        f"<b>🗑 O‘chirish sponsor?</b>\n\n{escape(sponsor.title or str(sponsor.chat_id))}",
        InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ O‘chirish", callback_data=f"owner:sp:delok:{sponsor.id}"
                    )
                ],
                [InlineKeyboardButton(text="⬅️ Bekor qilish", callback_data="owner:sponsors")],
            ]
        ),
    )


@router.callback_query(F.data.startswith("owner:sp:delok:"))
async def delete_sponsor(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        sponsor_id = int(callback.data.split(":")[3])
    except (ValueError, IndexError):
        await callback.answer("Homiy noto‘g‘ri.", show_alert=True)
        return
    sponsor = await sponsors_q.get(session, sponsor_id)
    if sponsor is None:
        await callback.answer("Allaqachon o‘chirilgan.", show_alert=True)
        return
    await sponsors_q.delete(session, sponsor)
    await callback.answer("Homiy o‘chirildi.")
    await _render_sponsors(callback, session)


@router.callback_query(F.data == "owner:posts")
async def posts_panel(callback: CallbackQuery, session: AsyncSession) -> None:
    await callback.answer()
    await _render_posts(callback, session)


@router.callback_query(F.data == "owner:post:add")
async def add_post_channel_entry(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(AddPostChannel.chat)
    await callback.answer()
    await safe_edit_text(
        callback,
        "<b>➕ Post kanali qo‘shish</b>\n\n"
        "Kanal ID sini yoki @username ni yuboring yoxud kanaldan xabar uzating. "
        "Bot post joylash huquqiga ega admin bo‘lishi kerak.",
        _cancel_markup(),
    )


@router.message(AddPostChannel.chat)
async def add_post_channel(
    message: Message, state: FSMContext, session: AsyncSession
) -> None:
    resolved = await _resolve_target(message)
    if isinstance(resolved, str):
        await message.answer(resolved)
        return
    if resolved["kind"] == SponsorKind.BOT.value:
        await message.answer("Post joylash uchun bot emas, Telegram kanali kerak.")
        return
    if await sponsors_q.get_post_by_chat_id(session, int(resolved["chat_id"])):
        await message.answer("Bu kanal allaqachon sozlangan.")
        return
    title = resolved["title"]
    await sponsors_q.add_post_channel(
        session,
        chat_id=int(resolved["chat_id"]),
        title=title,
        username=resolved.get("username"),
        added_by=message.from_user.id,
    )
    await state.clear()
    await message.answer(f"✅ Post kanali qo‘shildi. <b>{escape(title)}</b>")
    await _send_posts(message, session)


@router.callback_query(F.data.startswith("owner:post:toggle:"))
async def toggle_post_channel(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        channel_id = int(callback.data.split(":")[3])
    except (ValueError, IndexError):
        await callback.answer("Kanal noto‘g‘ri.", show_alert=True)
        return
    channel = await session.get(PostChannel, channel_id)
    if channel is None:
        await callback.answer("Kanal topilmadi.", show_alert=True)
        return
    active = await sponsors_q.toggle_post_channel(session, channel)
    await callback.answer("🟢 Yoqildi." if active else "🔴 O‘chirildi.")
    await _render_posts(callback, session)


@router.callback_query(F.data.startswith("owner:post:del:"))
async def delete_post_channel(callback: CallbackQuery, session: AsyncSession) -> None:
    try:
        channel_id = int(callback.data.split(":")[3])
    except (ValueError, IndexError):
        await callback.answer("Kanal noto‘g‘ri.", show_alert=True)
        return
    channel = await session.get(PostChannel, channel_id)
    if channel is None:
        await callback.answer("Allaqachon o‘chirilgan.", show_alert=True)
        return
    await sponsors_q.delete_post_channel(session, channel)
    await callback.answer("O‘chirildi.")
    await _render_posts(callback, session)
