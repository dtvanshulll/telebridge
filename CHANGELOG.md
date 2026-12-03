# Changelog

## 0.2.0

### Added
- `@app.album` handler: Telethon `events.Album` natively; aiogram media groups are buffered by `media_group_id` and dispatched as one event (`album_grouping_delay` config, default 0.75s)
- `@app.chat_action("join" | "leave" | "title" | "pin")`: Telethon `events.ChatAction` and aiogram service messages, unified into one event kind
- `ctx.messages` carries all album messages; `ctx.chat_action` carries the action kind
- `telebridge` CLI with `login` (interactive session-string generation) and `version` commands
- Optional dependency extras: `telebridge[bot]`, `telebridge[userbot]`, `telebridge[all]`
- Per-user cooldowns: `@app.command("ping", cooldown=5.0)` and `@app.button(..., cooldown=...)`
- Per-chat/user in-memory state storage: `ctx.state` backed by `telebridge.state.StateStore`
- `@app.edited` decorator and edited-message dispatch for both bot and userbot backends
- `ctx.react(emoji)` / `client.set_reaction(...)` using Bot API 7.0 `setMessageReaction` and Telethon `SendReactionRequest`
- `parse_mode` support on `ctx.reply`, `ctx.edit`, `MessageHandle.edit`, `client.send_message`, and `client.edit_message`
- `await app.set_commands([...])` to register the bot's command menu

### Fixed
- Corrected repository URLs in `pyproject.toml` (they pointed to the wrong GitHub account)
- `DuplicateMessageTracker` off-by-one: `limit` identical payloads are now allowed before the cooldown starts
- Distinct log warnings for minute rate limit, request interval, and duplicate cooldown (previously all logged as "Rate limit reached")

### Changed
- Package version is now read dynamically from `telebridge.version` (single source of truth)
- Request queue logging moved from INFO to DEBUG to reduce production log noise
- `app.run()` catches `KeyboardInterrupt` and logs a clean shutdown message
- `serve()` installs SIGINT/SIGTERM handlers where the platform supports them (Docker/Kubernetes friendly)
- Added `requirements.txt` for git-clone installs and fixed the README install instructions
- Core dependencies are now optional: install `telebridge[bot]`, `telebridge[userbot]`, or `telebridge[all]`; startup validation reports the exact extra to install when one is missing
- Added ruff + mypy configuration and a GitHub Actions CI workflow (lint, type check, tests on Python 3.10-3.12, build check)

## 0.1.0

- Initial public release of `telebridge`
- Unified bot and userbot automation API
- Command routing, middleware, plugins, and scheduler
- Safe outbound request queue with retry and rate limiting
- Packaging, examples, tests, and release validation for PyPI
