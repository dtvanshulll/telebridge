<div align="center">

<img src="https://raw.githubusercontent.com/dtvanshulll/telebridge/main/.github/assets/banner.svg" alt="TeleBridge: one framework for Telegram bots and userbots" width="100%">

**Build Telegram bots and userbots in one app — one runtime, one command system.**

[![CI](https://github.com/dtvanshulll/telebridge/actions/workflows/ci.yml/badge.svg)](https://github.com/dtvanshulll/telebridge/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/telebridge)](https://pypi.org/project/telebridge/)
[![Python](https://img.shields.io/pypi/pyversions/telebridge)](https://pypi.org/project/telebridge/)
[![License](https://img.shields.io/pypi/l/telebridge)](LICENSE)

</div>

---

TeleBridge is a Python framework that runs a **Telegram bot** (via [aiogram](https://docs.aiogram.dev/)) and a **userbot** — your own user account (via [Telethon](https://docs.telethon.dev/)) — side by side, behind a single API.

Normally you would pick one library, learn its API, and write glue code if you need both. TeleBridge gives you one set of decorators, one `Context` object, and one request queue that handles rate limits and retries for both backends.

> **Status: beta (v0.2.0).** The core API works and is tested, but the design can still change before 1.0. Use it for personal tools and experiments; expect some API churn.

## Quick start

```bash
pip install "telebridge[all]"
```

> Only using a bot? Install `telebridge[bot]`. Only a userbot? `telebridge[userbot]`.
> Python 3.10 or newer is required.

```python
from telebridge import app

app.setup(
    bot_token="123456:ABC...",   # from @BotFather
    api_id=12345,                # from my.telegram.org
    api_hash="your_api_hash",
)

@app.command("ping")
async def ping(ctx):
    await ctx.reply("pong")

app.run()
```

That's a working bot. The same `@app.command` decorator also works on your user account if you log in — no separate codebase, no separate runtime.

Prefer not to write credentials in code? Put them in a `.env` file instead:

```env
TELEBRIDGE_BOT_TOKEN=123456:ABC...
TELEBRIDGE_API_ID=12345
TELEBRIDGE_API_HASH=your_api_hash
```

```python
from telebridge import app

app.setup()  # reads .env automatically

@app.command("ping")
async def ping(ctx):
    await ctx.reply("pong")

app.run()
```

## Why TeleBridge

| | Raw aiogram + telethon | TeleBridge |
|---|---|---|
| Bot commands, buttons, inline queries | aiogram routers/handlers | `@app.command`, `@app.button`, `@app.inline` |
| Userbot message handling | Telethon events, different API | Same decorators, same `ctx` |
| Sending a message with buttons | Different markup objects per library | One `buttons=[[("Label", "data")]]` format |
| Rate limits and FloodWait | Handle it yourself | Built-in queue: rate limiting, duplicate cooldown, auto-retry |
| Two runtimes to keep alive | Two asyncio loops to babysit | One `app.run()` |

**What TeleBridge deliberately does not do:**

- It does not replace aiogram or Telethon — it wraps them. If you need raw library objects, they are on `ctx.event` and `ctx.message`.
- It is not a bot-hosting platform. You run the code yourself.
- It does not help with spam, mass-DMing, or anything that violates [Telegram's ToS](https://telegram.org/tos). Userbot automation is for your own account and your own admin work.

If you only ever need a plain bot and you like aiogram's router style, use aiogram directly — it's excellent. TeleBridge earns its keep when you need **both** kinds of accounts working together (for example: a bot for users, a userbot for admin tasks in channels).

## Features

- Unified bot + userbot API — same handlers, same `Context`
- Decorator-based commands, buttons, inline queries, and edited-message handlers
- Declarative filters: `filters.private`, `filters.group`, `filters.admin`, `filters.regex(...)`
- Middleware chain around every handler
- Message reactions (`ctx.react("👍")`)
- Album/media-group handlers (`@app.album`)
- Chat-action events: joins, leaves, title changes, pins (`@app.chat_action("join")`)
- Formatting with `parse_mode` (HTML / Markdown) on send and edit
- Per-user cooldowns (`@app.command("ping", cooldown=5)`)
- Per-chat/user state storage (`ctx.state`)
- Plugin loader — drop `.py` files in a `plugins/` folder
- Background scheduler (`@app.task(interval=60)`)
- Safe request queue — rate limiting, duplicate-message cooldown, FloodWait retry
- Automatic userbot login on first run
- CLI: `telebridge login` generates your session string

## Cookbook

**Buttons and callbacks** — same shape on both backends:

```python
@app.command("menu")
async def menu(ctx):
    await ctx.reply("Pick one:", buttons=[[("Confirm", "confirm")]])

@app.button("confirm")
async def confirm(ctx):
    await ctx.answer_callback("Done!")
    await ctx.edit("Confirmed ✅")
```

**Edited messages:**

```python
@app.edited()
async def on_edit(ctx):
    print(f"{ctx.user_id} edited: {ctx.text}")
```

**Albums and media groups** — all photos of one album arrive as one event:

```python
@app.album()
async def on_album(ctx):
    for message in ctx.messages:
        await ctx.client.download_media(message, "downloads", backend=ctx.backend)
```

**Chat actions** — joins, leaves, title changes, and pins:

```python
@app.chat_action("join", "leave")
async def on_member_change(ctx):
    await ctx.reply(f"Welcome, <@{ctx.user_id}>!")

@app.chat_action("title")
async def on_title(ctx):
    print(f"Chat renamed to: {ctx.text}")
```

**Filters and owner-only commands:**

```python
@app.command("purge", filters.group, owner=True)
async def purge(ctx):
    ...
```

**Cooldowns** — enforced per chat and user, so one spammy user can't lock the command for everyone:

```python
@app.command("ping", cooldown=5.0)
async def ping(ctx):
    await ctx.reply("pong")
```

**Conversation state** — a dict scoped to the current chat and user:

```python
@app.command("signup")
async def signup(ctx):
    ctx.state["step"] = "awaiting_email"
    await ctx.reply("What is your email?")
```

**Background tasks:**

```python
@app.task(interval=60.0)
async def heartbeat():
    print("still alive")
```

**Reactions and formatting:**

```python
@app.command("like")
async def like(ctx):
    await ctx.react("👍")
    await ctx.reply("<b>Done</b>", parse_mode="HTML")
```

**Plugins** — put this in `plugins/greet.py` and it loads automatically on start:

```python
from telebridge import app

@app.command("greet")
async def greet(ctx):
    await ctx.reply("Hello!")
```

**Userbot login** — generate a session string once from the terminal:

```bash
telebridge login
```

It asks for your API ID/hash and phone, handles the login code and two-step verification, and prints a `TELEBRIDGE_SESSION_STRING=...` line ready for your `.env`.

## Configuration

Every setting works as an `app.setup(...)` keyword, a `.env` variable, or a plain environment variable.

| Environment variable | Default | What it does |
|---|---|---|
| `TELEBRIDGE_BOT_TOKEN` | — | Bot token from @BotFather |
| `TELEBRIDGE_API_ID` / `TELEBRIDGE_API_HASH` | — | API credentials from [my.telegram.org](https://my.telegram.org) |
| `TELEBRIDGE_SESSION_STRING` | — | Userbot session from `telebridge login` |
| `TELEBRIDGE_SESSION_NAME` | `telebridge` | Session file name (when not using a session string) |
| `TELEBRIDGE_OWNER_ID` | — | Your Telegram user ID; enables `owner=True` commands |
| `TELEBRIDGE_COMMAND_PREFIXES` | `/` , `.` , `!` | Comma-separated command prefixes |
| `TELEBRIDGE_PLUGINS_DIR` | `plugins` | Where plugins load from |
| `TELEBRIDGE_RATE_LIMIT` | `20` | Max outbound requests per minute |
| `TELEBRIDGE_MIN_REQUEST_INTERVAL` | `1.0` | Minimum seconds between requests |
| `TELEBRIDGE_DELAY_RANGE` | `0.5,2.0` | Random extra delay added to each request (seconds) |
| `TELEBRIDGE_MAX_RETRIES` | `3` | Retries on network errors and FloodWait |
| `TELEBRIDGE_QUEUE_SIZE` | `100` | Outbound request queue capacity |
| `TELEBRIDGE_IDENTICAL_MESSAGE_LIMIT` | `3` | Identical messages per window before a cooldown kicks in |
| `TELEBRIDGE_IDENTICAL_MESSAGE_WINDOW` | `60.0` | That window, in seconds |
| `TELEBRIDGE_LOG_LEVEL` | `INFO` | Log verbosity |

## Architecture

```
Developer code
      │
      ▼
  TeleBridge App
      │
 ┌───────────────┐
 │ Command Router│
 └───────────────┘
      │
 ┌───────────────┐
 │ Middleware    │
 └───────────────┘
      │
 ┌───────────────┐
 │ Request Queue │
 └───────────────┘
      │
 ┌───────────────┬───────────────┐
 │ Bot (aiogram) │ User (telethon)
 └───────────────┴───────────────┘
```

## Project status

- **v0.2.0 (current):** unified bot + userbot API, commands/buttons/inline/edited/album/chat-action handlers, filters, middleware, plugins, scheduler, cooldowns, state storage, reactions, `parse_mode`, request queue, CLI login
- **Planned:** webhook support for the bot backend
- Known limit: bot-backend chat actions use service messages, so they need no special bot permissions but are less rich than `chat_member` updates

See [CHANGELOG.md](CHANGELOG.md) for the full history. Bug reports and pull requests are welcome — fork the repo, make a branch, and open a PR.

## License

MIT — see [LICENSE](LICENSE).

## Links

- [PyPI: telebridge](https://pypi.org/project/telebridge/)
- [Issue tracker](https://github.com/dtvanshulll/telebridge/issues)
- [Changelog](CHANGELOG.md)

## Author

Anshul Dubey · [GitHub](https://github.com/dtvanshulll) · [Telegram](https://t.me/dtvanshul)
