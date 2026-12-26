# AniZone — Telegram anime bot

Bitta faylli bot: `main.py` (aiogram 3 + Neon Postgres + ixtiyoriy AI).

## Imkoniyatlar

- 🔍 9 xil qidiruv: nom, kod, janr, top, yangi, eski, tasodifiy, rasm (trace.moe), barchasi
- 📺 Qismlar: video/hujjat, sahifalash, VIP qismlar
- 💎 VIP: tariflar, chek yuborish, owner tasdiqlashi, avtomatik muddat tugashi
- ✨ AI yordamchi: kunlik limit, xotira, uz/ru
- ⚙️ Sozlamalar: til, nik, menyu turi, AI xotirasi
- 📢 Majburiy obuna va post kanallari
- 🛡 Admin panel: anime yuklash/tahrirlash, qism qo'shish, post, avto post, broadcast
- 👑 Owner panel: narxlar, karta, adminlar, ban, VIP berish, loglar, statistika

## Admin: qism qo'shish (yangi)

1. **Admin Panel → 🏠 Anime → 💎 Qism Qo'shish**
2. Tur: 💎 VIP yoki 🆓 Oddiy
3. Anime kodini kiriting → **🔢 Ketma-ket** (yoki ✍️ qo'lda)
4. Videolarni birin-ketin yuboring

Har bir video ostida bot **reply** qiladi:

```
✅ 107-qism qo'shildi.

📥 Keyingi qismni yuboring — u 108-qism bo'ladi.
```

- Raqamlar atomar (DB qulfi) beriladi — takrorlanmaydi.
- Har bir foydalanuvchi update'lari ketma-ket bajariladi — tartib buzilmaydi.
- Reply'lar tartibli navbatda, flood (429) bo'lsa avtomatik qayta urinadi.
- Tugatish: **✅ Tugatish** tugmasi yoki `/done`.

## Lokal ishga tushirish

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env      # Windows
# cp .env.example .env      # Linux/Mac
# .env ni to'ldiring
python main.py
```

Talablar: Python 3.10+, Telegram bot tokeni, Neon Postgres `DATABASE_URL`.

## Deploy

### Railway

1. Reponi ulang yoki ZIPni yuklang.
2. `Procfile` ishlatiladi: `web: python main.py`.
3. Environment: `BOT_TOKEN`, `OWNER_ID`, `DATABASE_URL` (+ ixtiyoriy AI kalitlari).

### Render

`render.yaml` bor (Python runtime). Env'larni Render panelida kiriting.

> ⚠️ Render **free** web service harakatsizlikdan keyin uxlaydi — bot polling to'xtaydi.
> Doimiy ishlashi uchun Railway yoki Render paid plan tavsiya etiladi.

### Docker

```bash
docker build -t anizone-bot .
docker run -d --env-file .env -p 8080:8080 anizone-bot
```

## Muhim eslatmalar

- `/health` endpoint `PORT` da ishlaydi (deploy health-check uchun).
- Baza jadvallari birinchi ishga tushishda avtomatik yaratiladi.
- Kanal qo'shishdan oldin botni kanalga **admin** qiling.
- Maxfiy kanal uchun botga "taklif havolasi" huquqini bering.
- Qism videolari `file_id` sifatida saqlanadi (qayta yuklanmaydi).
