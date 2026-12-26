# 🎬 Telegram Movie Bot

A modular, production-oriented Telegram movie and series bot built with
**aiogram 3**, **async SQLAlchemy 2**, and **PostgreSQL/SQLite**. It is designed
to run 24/7 on Render, Railway, a VPS, or Docker.

## Features

- **Instant delivery** — uploads are copied to a private Telegram channel and
  only stable `file_id`s are stored. No media is downloaded to the server.
- **Search** — numeric Code/ID, partial/fuzzy title, genre, year, country,
  top-rated list, and random picks.
- **Movies and series** — seasons, paginated episodes, automatic episode
  numbering, Next Episode, and 480p/720p/1080p selection.
- **Personal library** — watchlist, watch history, and inline-mode sharing.
- **Two menu styles** — inline menus or a persistent reply keyboard, switchable
  from Settings.
- **Mandatory subscription** — multiple channels, groups, or partner bots, with
  automatic disabling after an expiry date or when the member count falls below
  a configured minimum.
- **Two-level RBAC**
  - **Admins** add/edit/delete movies and episodes, replace quality files, and
    publish formatted cards with posters to public channels.
  - **Owner** additionally manages sponsors, post channels, admins, VIP
    settings, analytics, logs, and rate-limited broadcasts.
- **Broadcast** — 30 msg/s cap, parallel workers, live progress, failure and
  blocked-user accounting.
- **Health endpoint** — `GET /health` for Render and UptimeRobot.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/macOS

pip install -r requirements.txt
copy .env.example .env          # Windows
# cp .env.example .env          # Linux/macOS

# Fill BOT_TOKEN and OWNER_ID in .env, then:
python main.py
```

Send `/id` to the bot to discover your Telegram user ID, put it into
`OWNER_ID`, and restart. The SQLite database and logs are created
automatically under `data/` and `logs/`.

> The new implementation uses `data/moviebot.db`. The previous bot's database
> (`data/movies.db`) is intentionally left untouched because its schema is
> incompatible. Point `DATABASE_URL` at a fresh database when upgrading.

For inline sharing in any chat, enable inline mode once in @BotFather with
`/setinline` and choose a placeholder such as `Search movies…`.

## Required configuration

| Variable | Purpose |
| --- | --- |
| `BOT_TOKEN` | Token from @BotFather |
| `OWNER_ID` | Your numeric Telegram user ID |
| `DATABASE_URL` | SQLite locally, PostgreSQL in production |
| `DB_CHANNEL_ID` | Private channel where the bot archives uploads |
| `ADMIN_IDS` | Optional comma-separated extra admins |
| `SUPPORT_USERNAME` | Support contact shown to users |
| `SPONSOR_VERIFY_SECRET` | Fallback secret for partner-bot verification |

Create a **private channel**, add the bot as an administrator with permission to
post, and put the channel ID into `DB_CHANNEL_ID` (for example
`-1001234567890`). Every poster and video is copied there; delivery later uses
the stored `file_id`. If `DB_CHANNEL_ID=0`, the bot falls back to the original
file IDs, which is acceptable only for development.

## Admin workflow

Open `/admin` or press **🛠 Admin panel**.

### Add a movie

1. Press **➕ Add movie**.
2. Send title, original title, year, country, genres, rating, description.
3. Choose movie or series.
4. Choose VIP-only or free.
5. Send a poster (or `/skip`).
6. For a movie, send 480p, 720p, and/or 1080p files (`/skip` is allowed, but at
   least one quality is required).
7. Confirm and save. The new `Movie.id` is the public numeric Code.

### Add series episodes

- Open a series → **➕ Add episode**, send the season number and optional title,
  then upload qualities. The episode number is assigned automatically.
- Automatically increment from a reply:

```text
Reply to a video/document with:
/addepisode <series_code> [season] [480|720|1080]
```

### Edit and publish

- Edit title, year, country, genres, rating, description, poster, VIP status, or
  visibility from the movie card.
- Replace or remove individual episode qualities.
- **📢 Post to channels** publishes the formatted card with the poster and a
  deep link to every active post channel.

## Mandatory subscription

Owner panel → **📢 Sponsors** → **➕ Add sponsor**.

- Send a channel/group ID, an `@username`, or forward a message from the target.
- For channels and groups, the bot must be an administrator so it can call
  `getChatMember`.
- Set an invite link (required for private channels without a username), an
  optional minimum member count, and an optional expiry date.
- For partner bots, forward a message from the bot (or send its numeric ID) and
  set a verification secret. The partner bot then calls:

```http
POST /sponsor/verify
Content-Type: application/json

{"sponsor_id": 1, "user_id": 123456789, "secret": "...", "hours": 24}
```

Positive subscription results are cached. If Telegram reports that the bot lost
administrator rights, checks fail open for users; the scheduler disables broken
or expired sponsors and notifies the owner.

## Owner workflow

Open `/owner` or press **👑 Owner panel**.

- **Analytics** — users, VIP, growth, catalogue size, views, watchlist, and top
  titles.
- **Sponsors and post channels** — add, enable/disable, or delete.
- **Admins** — grant or revoke delegated admin access.
- **VIP settings** — toggle the VIP system, set price/contact text, grant or
  extend VIP by user ID and days, revoke access.
- **Broadcast** — send any single message (text, photo, video, etc.) to all
  active users. The bot copies it at a maximum of 30 messages/second and edits a
  live progress message every 2.5 seconds. Users who blocked the bot are marked
  and skipped in future broadcasts.
- **Logs** — download the rotating log file.
- **System** — DB channel status, sponsor/post-channel counts, database type,
  and web port.

## Deploy on Render

1. Push the repository to GitHub.
2. In Render, choose **New → Blueprint** and select the repository. Render reads
   `render.yaml`, creates the web service and a PostgreSQL instance, and wires
   `DATABASE_URL` automatically.
3. Fill the prompted secrets:
   - `BOT_TOKEN`
   - `OWNER_ID`
   - `DB_CHANNEL_ID` (private media channel ID)
   - `SUPPORT_USERNAME`, `VIP_PRICE`, `VIP_CONTACT` (optional)
4. Deploy. The health check path is `/health`.
5. Add `https://<your-service>.onrender.com/health` to UptimeRobot for external
   monitoring.

The Blueprint uses **starter** plans for both the web service and PostgreSQL.
Render's free web services sleep when idle, and free PostgreSQL databases expire
after 30 days; either would break 24/7 delivery. Switch the plans to `free` only
for short-lived trials.

If you prefer to create the database manually, set `DATABASE_URL` to its
connection string instead of using `fromDatabase`. `postgres://` and
`postgresql://` URLs are normalized automatically.

The service intentionally uses long polling, so no webhook URL or public port
configuration is needed. Render's `PORT` variable is used automatically by the
health server.

### Docker

```bash
docker compose up -d --build
docker compose logs -f bot
```

The compose file starts PostgreSQL and the bot with a production-like database
URL. Override `POSTGRES_PASSWORD` in the shell or `.env` before deploying.

## Production notes

- Use **PostgreSQL** on Render. SQLite storage on an ephemeral filesystem is lost
  on redeploy.
- Run **one bot instance**. Telegram allows only one long-polling consumer per
  token, and the in-memory FSM/search caches are process-local.
- FSM state uses `MemoryStorage`; an active admin form is lost after a restart.
  Completed database writes are unaffected.
- Keep `BROADCAST_RATE` at or below 30.
- Back up the PostgreSQL database regularly.
- Restrict the bot token and `.env`; never commit real secrets.

## Project structure

```text
main.py                 # entry point: DB, web server, scheduler, polling
bot/
  config.py             # pydantic-settings configuration
  loader.py             # Bot/Dispatcher factories and middleware order
  database/             # models, engine, seed, focused query modules
  handlers/             # start, search, movies, series, library, settings,
                        # subscription, inline, admin/, owner/
  keyboards/            # main, movie, admin, owner, subscription
  middlewares/          # errors, throttling, DB session, user, subscription
  services/             # media cache, posting, subscription, broadcast, scheduler
  states/               # FSM definitions
  utils/                # formatting and pagination
  web/server.py         # /health and /sponsor/verify
Dockerfile
render.yaml
docker-compose.yml
requirements.txt
.env.example
```

## Commands

```text
/start      Main menu
/search     Search by title or code
/top        Top-rated titles
/random     Random title
/saved      Watchlist
/history    Watch history
/channels   Required channels
/settings   Menu style and VIP information
/id         Your Telegram ID
/help       Help
/cancel     Cancel the current form

/admin      Admin panel
/owner      Owner panel (owner only)
/addepisode Reply to media: /addepisode <code> [season] [quality]
```

## License

Use and modify freely for your own Telegram project.
