# 🚀 Deploy qo'llanmasi

Bu hujjat botni production muhitga chiqarishning to'liq yo'lini ko'rsatadi:
Railway, Render, VPS (systemd + Nginx) va Docker. To'lov webhooklari (Click /
Payme) ham shu qo'llanmada.

> **Muhim:** bot polling rejimida ishlaydi, lekin Click/Payme callbacklari va
> `/health` uchun kichik HTTP server ham kerak. Shuning uchun
> `PAYMENTS_WEBHOOK_ENABLED=true` qoldiring — hatto Click/Payme hali
> ulanmagan bo'lsa ham. Deploy platformalari `PORT` env orqali portni beradi;
> bot uni avtomatik oladi (`PAYMENTS_WEBHOOK_PORT` dan ustun).

## 📋 Talablar

- GitHub repo (kod)
- Telegram bot tokeni — [@BotFather](https://t.me/BotFather)
- `OWNER_ID` — o'zingizning Telegram ID (`/id` orqali)
- PostgreSQL (production uchun tavsiya etiladi) yoki SQLite (kichik yuklama)
- Domen (Click/Payme va HTTPS uchun; Railway/Render o'zi beradi)

## 🔐 Muhit o'zgaruvchilari

To'liq ro'yxat `.env.example` da. Eng muhimlari:

| O'zgaruvchi | Majburiy | Izoh |
|---|---|---|
| `BOT_TOKEN` | ✅ | BotFather tokeni |
| `OWNER_ID` | ✅ | Owner Telegram ID |
| `ADMIN_IDS` | ➖ | Qo'shimcha adminlar, vergul bilan |
| `DATABASE_URL` | ✅ | `sqlite+aiosqlite:///./data/movies.db` yoki `postgresql+asyncpg://...` |
| `PAYMENTS_WEBHOOK_ENABLED` | ✅ | `true` — `/health` va to'lov callbacklari uchun |
| `PAYMENTS_WEBHOOK_BASE_URL` | ➖ | `https://<domen>` (Click/Payme uchun) |
| `CLICK_ENABLED` / `PAYME_ENABLED` | ➖ | Provayderni yoqish |
| `CLICK_*` / `PAYME_*` | ➖ | Kabinet kalitlari (faqat serverda!) |
| `LOG_LEVEL` | ➖ | `INFO` (default), `DEBUG` |
| `PORT` | ➖ | Railway/Render o'zi beradi; lokalda shart emas |

> `postgres://` yoki `postgresql://` bilan boshlanadigan URL ni
> **`postgresql+asyncpg://`** ga almashtiring, aks holda SQLAlchemy async
> drayverni topmaydi.

## 🚂 Variant A — Railway (Docker)

1. Kodni GitHub ga push qiling.
2. [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo**.
   Railway `Dockerfile` va `railway.json` ni o'zi topadi.
3. **New → Database → PostgreSQL** qo'shing.
4. PostgreSQL servisidan `DATABASE_URL` ni oling va scheme ni
   `postgresql+asyncpg://` ga o'zgartirib, bot servisiga env qilib qo'shing.
5. Bot servisi → **Variables**:
   ```
   BOT_TOKEN=...
   OWNER_ID=...
   ADMIN_IDS=...
   DATABASE_URL=postgresql+asyncpg://...
   PAYMENTS_WEBHOOK_ENABLED=true
   LOG_LEVEL=INFO
   ```
6. **Settings → Networking → Generate Domain** — `https://<nom>.up.railway.app`.
7. `PAYMENTS_WEBHOOK_BASE_URL=https://<nom>.up.railway.app` qo'shing va redeploy qiling.
8. Health check: `https://<nom>.up.railway.app/health` →
   `{"status":"ok",...}` bo'lishi kerak.

Railway `PORT` ni o'zi beradi; qo'lda yozmang.

## 🎨 Variant B — Render (Docker)

1. [render.com](https://render.com) → **New → Blueprint** yoki **Web Service**.
2. Repo ni ulang; `render.yaml` bo'lsa Blueprint avtomatik sozlaydi.
   Qo'lda bo'lsa: **Runtime: Docker**, health check path `/health`.
3. **New → PostgreSQL** yarating. Internal connection string ni oling:
   `postgresql://user:pass@host:5432/db` → `postgresql+asyncpg://...`.
4. Servisga env larni kiriting (yuqoridagi jadval).
5. Deploy tugagach domenni oling: `https://<nom>.onrender.com`.
6. `PAYMENTS_WEBHOOK_BASE_URL` ni shu domen qilib yangilang.

> Render bepul reja uzoq inactivitydan keyin servisni uxlatadi — bot polling
> to'xtaydi. Bot uchun **Starter** yoki undan yuqori reja ishlating.

## 🖥 Variant C — VPS (Ubuntu + systemd + Nginx)

### 1. Paketlar va foydalanuvchi

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv postgresql nginx \
    certbot python3-certbot-nginx git
sudo useradd -m -s /bin/bash kino
```

### 2. PostgreSQL

```bash
sudo -u postgres psql -c "CREATE USER kino WITH PASSWORD 'KUCHLI_PAROL';"
sudo -u postgres psql -c "CREATE DATABASE kino OWNER kino;"
```

### 3. Kod va virtual muhit

```bash
sudo -u kino git clone https://github.com/<user>/<repo>.git /home/kino/kino-bot
cd /home/kino/kino-bot
sudo -u kino python3.12 -m venv .venv
sudo -u kino .venv/bin/pip install -r requirements-postgres.txt
sudo -u kino cp .env.example .env
sudo -u kino nano .env
```

`.env` da kamida:

```env
BOT_TOKEN=...
OWNER_ID=...
DATABASE_URL=postgresql+asyncpg://kino:KUCHLI_PAROL@127.0.0.1:5432/kino
PAYMENTS_WEBHOOK_ENABLED=true
PAYMENTS_WEBHOOK_HOST=127.0.0.1
PAYMENTS_WEBHOOK_PORT=8080
PAYMENTS_WEBHOOK_BASE_URL=https://bot.example.com
```

### 4. systemd

`/etc/systemd/system/kino-bot.service`:

```ini
[Unit]
Description=Kino Telegram bot
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=kino
WorkingDirectory=/home/kino/kino-bot
EnvironmentFile=/home/kino/kino-bot/.env
Environment=PYTHONUNBUFFERED=1
ExecStart=/home/kino/kino-bot/.venv/bin/python run.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now kino-bot
sudo systemctl status kino-bot
sudo journalctl -u kino-bot -f
```

### 5. Nginx + HTTPS

`/etc/nginx/sites-available/kino-bot`:

```nginx
server {
    listen 80;
    server_name bot.example.com;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/kino-bot /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d bot.example.com
```

Tekshirish:

```bash
curl https://bot.example.com/health
```

### 6. Yangilash

```bash
cd /home/kino/kino-bot
sudo -u kino git pull
sudo -u kino .venv/bin/pip install -r requirements-postgres.txt
sudo systemctl restart kino-bot
```

## 🐳 Variant D — Docker / Docker Compose

Bitta konteyner:

```bash
docker build -t kino-bot .
docker run -d --name kino-bot --env-file .env -p 8080:8080 kino-bot
docker logs -f kino-bot
```

Bot + PostgreSQL (lokal production-like):

```bash
cp .env.example .env     # BOT_TOKEN va OWNER_ID ni to'ldiring
docker compose up -d --build
docker compose logs -f bot
```

`docker-compose.yml` `DATABASE_URL` ni avtomatik PostgreSQL ga o'zgartiradi.
Ma'lumotlar `pgdata` volume da saqlanadi.

## 🗄 SQLite → PostgreSQL ko'chirish

Botni to'xtating, so'ng avval **dry-run** qiling:

```bash
python scripts/migrate_sqlite_to_postgres.py \
  --source "sqlite+aiosqlite:///./data/movies.db" \
  --target "postgresql+asyncpg://user:pass@host:5432/kino" \
  --dry-run
```

Hammasi to'g'ri bo'lsa, `--truncate` bilan ko'chiring:

```bash
python scripts/migrate_sqlite_to_postgres.py \
  --source "sqlite+aiosqlite:///./data/movies.db" \
  --target "postgresql+asyncpg://user:pass@host:5432/kino" \
  --truncate
```

So'ng `.env` dagi `DATABASE_URL` ni PostgreSQL ga almashtirib, botni qayta
ishga tushiring. Skript jadvallarni FK tartibida ko'chiradi va SERIAL
ketma-ketliklarni tiklaydi.

> Media fayllar Telegram serverida (`file_id`) saqlanadi — ular ko'chirilmaydi,
> faqat baza ko'chadi.

## 💳 Click / Payme ni ulash

Deploy domeni tayyor bo'lgach:

| Provayder | URL |
|---|---|
| Click `Prepare` | `https://<domen>/click/prepare` |
| Click `Complete` | `https://<domen>/click/complete` |
| Payme (Merchant API) | `https://<domen>/payme` |
| Health | `https://<domen>/health` |

`.env`:

```env
CLICK_ENABLED=true
CLICK_SERVICE_ID=...
CLICK_MERCHANT_ID=...
CLICK_MERCHANT_USER_ID=...
CLICK_SECRET_KEY=...

PAYME_ENABLED=true
PAYME_MERCHANT_ID=...
PAYME_KEY=...
```

Kalitlarni Click/Payme kabinetlariga kiriting. `CLICK_SECRET_KEY` va `PAYME_KEY`
faqat serverda saqlanadi.

## 💾 Backup

**SQLite:**

```bash
sqlite3 data/movies.db ".backup 'backups/movies-$(date +%F).db'"
```

**PostgreSQL:**

```bash
pg_dump "$DATABASE_URL" -Fc -f "backups/kino-$(date +%F).dump"
# Tiklash:
pg_restore --clean --if-exists -d "$DATABASE_URL" backups/kino-YYYY-MM-DD.dump
```

Backupni kunlik cron/systemd timer orqali qiling va xavfsiz joyda saqlang
(`backups/` git ga qo'shilmaydi).

## ✅ Production checklist

- [ ] `BOT_TOKEN` va `OWNER_ID` to'g'ri
- [ ] `.env` repo ga qo'shilmagan (`.gitignore` tekshirilgan)
- [ ] `DATABASE_URL` `postgresql+asyncpg://` bilan
- [ ] `PAYMENTS_WEBHOOK_ENABLED=true`, `/health` 200 qaytaradi
- [ ] `PAYMENTS_WEBHOOK_BASE_URL` HTTPS domen
- [ ] Click/Payme kabinetlarida URL lar yangilangan
- [ ] Owner panel → kanallar qo'shilgan, bot admin
- [ ] Owner panel → narxlar va promolar tekshirilgan
- [ ] Backup cron ishlaydi
- [ ] Loglar `journalctl` / platforma logs da ko'rinadi
- [ ] Faqat bitta bot instansiyasi ishlaydi (409 Conflict yo'q)

## 🛠 Tez-tez uchraydigan xatolar

| Xato | Sabab / yechim |
|---|---|
| `TelegramConflictError: terminated by other getUpdates` | Bir vaqtda 2 ta bot instansiyasi ishlayapti — bittasini to'xtating |
| `/health` 404 yoki timeout | `PAYMENTS_WEBHOOK_ENABLED=false` yoki noto'g'ri `PORT` |
| `ModuleNotFoundError: asyncpg` | `pip install -r requirements-postgres.txt` |
| `password authentication failed` | URL dagi parolni URL-encode qiling (`@` → `%40` va h.k.) |
| `SSL required` (tashqi Postgres) | URL oxiriga `?ssl=require` qo'shing |
| Click/Payme callback kelmayapti | Kabinet URL va `PAYMENTS_WEBHOOK_BASE_URL` ni tekshiring |
| Render'da bot uxlab qoladi | Bepul reja o'rniga Starter ishlating |

## 🔄 Keyingi qadamlar (kelajak)

- **Alembic** — sxema o'zgarishlarini migratsiya qilish uchun
- **Sentry** — xatolarni kuzatish
- **Prometheus / UptimeRobot** — `/health` monitoring
- **Redis** — bir nechta instansiya va FSM storage uchun
