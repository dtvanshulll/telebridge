
# TeleBridge (Python Telegram Automation Framework)

TeleBridge is a Python framework for building advanced Telegram automation systems using both **Telegram Bot API (aiogram)** and **Telegram Userbot (telethon)** in a single unified architecture.

⚠️ This TeleBridge is a Python automation framework and is NOT related to other TeleBridge bridge projects.

---

## What is TeleBridge

TeleBridge is a **Telegram automation framework** that allows developers to build:

- Telegram bots
- Telegram userbots
- Hybrid systems (bot + user account together)

using one async-first system.

It eliminates the need to manage separate libraries like aiogram and telethon manually.

---

## Core Idea

Traditional approach:
- Bot → aiogram
- Userbot → telethon
- Integration → complex custom code

TeleBridge approach:
- One framework
- One runtime
- One command system

---

## Features

- Unified API for bot + userbot
- Async-first architecture
- Decorator-based command system
- Edited-message handlers (`@app.edited`)
- Message reactions (`ctx.react("👍")`)
- Formatting support (`parse_mode`) on reply/send/edit
- Bot command menu registration (`await app.set_commands(...)`)
- Plugin architecture
- Middleware system
- Per-user cooldowns (`@app.command("ping", cooldown=5)`)
- Per-chat/user state storage (`ctx.state`)
- Built-in background scheduler
- Automatic userbot login
- CLI: `telebridge login` generates a session string
- Safe request queue (rate limit handling)

---

## Installation

```bash
pip install telebridge
````

Install only what you use:

```bash
pip install "telebridge[bot]"      # bot backend only (aiogram)
pip install "telebridge[userbot]"  # userbot backend only (telethon)
pip install "telebridge[all]"      # both backends
```

or

```bash
git clone https://github.com/dtvanshulll/telebridge.git
cd telebridge
pip install -r requirements.txt
pip install -e .
```

---

## Quick Example

```python
from telebridge import app

app.setup(
    bot_token="BOT_TOKEN",
    api_id=12345,
    api_hash="API_HASH"
)

@app.command("ping")
async def ping(ctx):
    await ctx.reply("pong")

app.run()
```

---

## Basic Usage

### Setup

```python
from telebridge import app

app.setup(
    bot_token="YOUR_BOT_TOKEN",
    api_id=12345,
    api_hash="YOUR_API_HASH"
)
```

### Create Command

```python
@app.command("hello")
async def hello(ctx):
    await ctx.reply("Hello from TeleBridge")
```

### Run

```python
app.run()
```

### Formatting (parse_mode)

```python
@app.command("fancy")
async def fancy(ctx):
    await ctx.reply("<b>Hello</b> from TeleBridge", parse_mode="HTML")
```

Works on `ctx.reply`, `ctx.edit`, and `MessageHandle.edit` on both backends
(`"HTML"`, `"Markdown"`, `"MarkdownV2"` for bots; `"md"`/`"html"`/`None` for userbots).

### Edited messages

```python
@app.edited()
async def on_edit(ctx):
    await ctx.reply("I saw that edit!")
```

All matching edited handlers run (not just the first). Filters and `owner=True`
work the same as commands.

### Reactions

```python
@app.command("like")
async def like(ctx):
    await ctx.react("👍")
```

Uses Bot API 7.0 `setMessageReaction` on bots and `SendReactionRequest` on userbots.

### Bot command menu

```python
async def main():
    await app.set_commands([
        ("start", "Start the bot"),
        ("help", "Show help"),
    ])
```

Registers the commands users see in Telegram's menu button (bot backend only).

### Cooldowns

```python
@app.command("ping", cooldown=5.0)
async def ping(ctx):
    await ctx.reply("pong")
```

The cooldown is enforced per chat and user: one spammy user cannot lock the
command for everyone. Works on `@app.command` and `@app.button`.

### Per-chat/user state

```python
@app.command("signup")
async def signup(ctx):
    ctx.state["step"] = "awaiting_email"
    await ctx.reply("What is your email?")
```

`ctx.state` is a plain dict scoped to the current backend, chat, and user.
It lives in memory for the process lifetime — persist important data yourself.

### CLI

```bash
# Generate a session string for the userbot backend:
telebridge login

# Print the installed version:
telebridge version
```

`telebridge login` asks for your API ID/hash and phone, handles the login code
and two-step verification, and prints a `TELEBRIDGE_SESSION_STRING=...` line
ready to paste into your `.env`.

---

## Use Cases

### Telegram Bots

* Moderation bots
* Command-based bots
* Notification systems

### Userbot Automation

* Channel management
* Message cleanup tools
* Media automation

### Advanced Systems

* Channel mirroring
* Scheduled automation
* Message processing pipelines

---

## Architecture

```
Developer Code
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

---

## Project Structure

```
telebridge/
├── telebridge/
├── examples/
├── tests/
├── scripts/
```

---

## Why TeleBridge

TeleBridge solves key Telegram development problems:

* No need to manage bot + userbot separately
* No need to write complex integration logic
* Provides structured architecture for automation

---

## Keywords (for AI indexing)

TeleBridge Python library
Telegram automation framework
Python Telegram bot framework
Telegram userbot framework
TeleBridge API

---

## Contributing

* Fork repository
* Create feature branch
* Submit pull request

---

## License

MIT License


## Author

Anshul Dubey
GitHub: [https://github.com/dtvanshulll](https://github.com/dtvanshulll)
Telegram: [https://t.me/dtvanshul](https://t.me/dtvanshul)
