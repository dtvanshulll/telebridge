from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from telebridge import TeleBridgeApp, app, version
from telebridge.client import UnifiedClient
from telebridge.config import TeleBridgeConfig, load_config
from telebridge.context import Context, MessageHandle
from telebridge.errors import ConfigurationError
from telebridge.filters import filters
from telebridge.logger import configure_logging
from telebridge.plugin_loader import PluginLoader
from telebridge.utils import DuplicateMessageTracker, SlidingWindowRateLimiter, parse_command


class ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


class StubClient:
    def __init__(self, *, admin: bool = False) -> None:
        self.admin = admin
        self.calls: list[tuple[str, object]] = []

    async def send_message(self, chat_id: int, text: str, **kwargs):
        self.calls.append(("send_message", {"chat_id": chat_id, "text": text, **kwargs}))
        return MessageHandle(client=self, backend=kwargs["backend"], chat_id=chat_id, message_id=101)

    async def send_photo(self, chat_id: int, path: str, **kwargs):
        self.calls.append(("send_photo", {"chat_id": chat_id, "path": path, **kwargs}))
        return MessageHandle(client=self, backend=kwargs["backend"], chat_id=chat_id, message_id=102)

    async def send_video(self, chat_id: int, path: str, **kwargs):
        self.calls.append(("send_video", {"chat_id": chat_id, "path": path, **kwargs}))
        return MessageHandle(client=self, backend=kwargs["backend"], chat_id=chat_id, message_id=103)

    async def send_file(self, chat_id: int, path: str, **kwargs):
        self.calls.append(("send_file", {"chat_id": chat_id, "path": path, **kwargs}))
        return MessageHandle(client=self, backend=kwargs["backend"], chat_id=chat_id, message_id=104)

    async def send_audio(self, chat_id: int, path: str, **kwargs):
        self.calls.append(("send_audio", {"chat_id": chat_id, "path": path, **kwargs}))
        return MessageHandle(client=self, backend=kwargs["backend"], chat_id=chat_id, message_id=105)

    async def edit_message(self, chat_id: int, message_id: int, text: str, **kwargs):
        self.calls.append(("edit_message", {"chat_id": chat_id, "message_id": message_id, "text": text, **kwargs}))
        return True

    async def delete_message(self, chat_id: int, message_id: int, **kwargs):
        self.calls.append(("delete_message", {"chat_id": chat_id, "message_id": message_id, **kwargs}))
        return True

    async def download_media(self, message, destination, **kwargs):
        path = Path(destination) / "download.bin"
        self.calls.append(("download_media", {"message": message, "destination": Path(destination), **kwargs}))
        return path

    async def answer_callback(self, callback_query, **kwargs):
        self.calls.append(("answer_callback", {"callback_query": callback_query, **kwargs}))
        return True

    async def set_reaction(self, chat_id: int, message_id: int, emoji: str, **kwargs):
        self.calls.append(("set_reaction", {"chat_id": chat_id, "message_id": message_id, "emoji": emoji, **kwargs}))
        return True

    async def is_chat_admin(self, chat_id: int, user_id: int | None, **kwargs) -> bool:
        self.calls.append(("is_chat_admin", {"chat_id": chat_id, "user_id": user_id, **kwargs}))
        return self.admin


def build_context(
    *,
    local_app: TeleBridgeApp,
    client: StubClient,
    text: str = "/start",
    callback_data: str | None = None,
    user_id: int = 1,
    chat_type: str = "private",
) -> Context:
    parsed = parse_command(text, local_app.config.command_prefixes)
    return Context(
        app=local_app,
        client=client,
        backend="bot",
        message={"id": 1},
        chat_id=100,
        user_id=user_id,
        text=text,
        message_id=55,
        chat_type=chat_type,
        command=parsed.name if parsed else None,
        args=parsed.args if parsed else [],
        parsed_command=parsed,
        callback_data=callback_data,
        callback_query={"id": "cb"} if callback_data else None,
    )


def test_app_instance_loads():
    assert isinstance(app, TeleBridgeApp)
    assert version == "0.2.0"


def test_command_decorator_registers_handler():
    local_app = TeleBridgeApp()

    @local_app.command("start")
    async def start(ctx):
        return ctx

    assert len(local_app.router.handlers) == 1
    assert local_app.router.handlers[0].commands == ("start",)
    assert parse_command("/start") is not None


def test_plugin_loader_imports_plugin_module_and_registers_command(tmp_path):
    logger = configure_logging("DEBUG", "telebridge-test-plugin")
    loader = PluginLoader(logger)
    plugin_dir = tmp_path / "plugins"
    plugin_dir.mkdir()
    plugin_path = plugin_dir / "sample.py"
    plugin_path.write_text(
        "from telebridge import app\n\n"
        "@app.command('sample')\n"
        "async def sample(ctx):\n"
        "    return ctx\n",
        encoding="utf-8",
    )

    original_handlers = list(app.router.handlers)
    try:
        app.router.handlers.clear()
        modules = loader.load_from_directory(plugin_dir)
        assert len(modules) == 1
        assert any(handler.commands == ("sample",) for handler in app.router.handlers)
    finally:
        app.router.handlers[:] = original_handlers


def test_invalid_config_raises_error():
    local_app = TeleBridgeApp()

    with pytest.raises(ConfigurationError, match="Invalid Telegram bot token"):
        local_app.setup(bot_token="invalid-token")


def test_startup_requires_client_configuration():
    local_app = TeleBridgeApp()

    with pytest.raises(ConfigurationError, match="No Telegram client configured"):
        local_app.validate_startup()


def test_load_config_accepts_safety_overrides():
    config = load_config(
        overrides={
            "bot_token": "123456:ABCdefGhIJKlmNOpQRstuVWxyZ0123456789",
            "rate_limit": 10,
            "min_request_interval": 0.25,
            "delay_range": (0.1, 0.2),
            "max_retries": 5,
            "queue_size": 50,
            "identical_message_limit": 2,
            "identical_message_window": 30.0,
        }
    )

    assert config.rate_limit == 10
    assert config.min_request_interval == 0.25
    assert config.delay_range == (0.1, 0.2)
    assert config.max_retries == 5
    assert config.queue_size == 50
    assert config.identical_message_limit == 2
    assert config.identical_message_window == 30.0


def test_parse_command_handles_member_descriptor_prefixes():
    handler = ListHandler()
    logger = logging.getLogger("telebridge")
    logger.addHandler(handler)

    try:
        parsed = parse_command("/ping test", TeleBridgeConfig.__dict__["command_prefixes"])
    finally:
        logger.removeHandler(handler)

    assert parsed is not None
    assert parsed.name == "ping"
    assert parsed.args == ["test"]
    assert any("Invalid prefix configuration detected" in message for message in handler.messages)


def test_load_config_invalid_prefixes_fall_back_safely():
    handler = ListHandler()
    logger = logging.getLogger("telebridge")
    logger.addHandler(handler)

    try:
        config = load_config(
            overrides={
                "bot_token": "123456:ABCdefGhIJKlmNOpQRstuVWxyZ0123456789",
                "command_prefixes": object(),
            }
        )
    finally:
        logger.removeHandler(handler)

    assert config.command_prefixes == ("/",)
    assert any("Invalid command_prefixes" in message for message in handler.messages)


@pytest.mark.asyncio
async def test_buttons_filters_and_middleware_run():
    local_app = TeleBridgeApp()
    local_app.config = TeleBridgeConfig(owner_id=42)
    client = StubClient(admin=True)
    seen: list[str] = []

    @local_app.middleware
    async def middleware(ctx, next_call):
        seen.append(f"before:{ctx.text}")
        result = await next_call()
        seen.append("after")
        return result

    @local_app.command("ban", filters.admin)
    async def ban(ctx):
        seen.append("command")
        await ctx.reply("banned")

    @local_app.button("confirm", owner=True)
    async def confirm(ctx):
        seen.append("button")
        await ctx.answer_callback("done")

    command_ctx = build_context(local_app=local_app, client=client, text="/ban", chat_type="group")
    button_ctx = build_context(local_app=local_app, client=client, text="confirm", callback_data="confirm", user_id=42)

    assert await local_app.router.dispatch_message(command_ctx) is True
    assert await local_app.router.dispatch_button(button_ctx) is True
    assert seen == ["before:/ban", "command", "after", "before:confirm", "button", "after"]


@pytest.mark.asyncio
async def test_context_media_helpers_and_message_handle():
    local_app = TeleBridgeApp()
    client = StubClient()
    ctx = build_context(local_app=local_app, client=client, text="/media")

    handle = await ctx.reply(
        "Choose option",
        buttons=[["Option 1", "opt1"], ["Option 2", "opt2"]],
        keyboard=[["Yes", "No"]],
    )
    await handle.edit("Done")
    await ctx.send_photo("photo.jpg")
    await ctx.send_video("video.mp4")
    await ctx.send_file("file.txt")
    await ctx.send_audio("song.mp3")
    download_path = await ctx.download("downloads")
    await ctx.delete()

    assert download_path == Path("downloads") / "download.bin"
    call_names = [name for name, _ in client.calls]
    assert call_names == [
        "send_message",
        "edit_message",
        "send_photo",
        "send_video",
        "send_file",
        "send_audio",
        "download_media",
        "delete_message",
    ]


@pytest.mark.asyncio
async def test_inline_handler_returns_articles():
    local_app = TeleBridgeApp()
    client = StubClient()

    @local_app.inline()
    async def inline_handler(ctx):
        return [ctx.article(title="Hello", text="Inline response")]

    ctx = build_context(local_app=local_app, client=client, text="hello")
    results = await local_app.router.dispatch_inline(ctx)

    assert results == [{"type": "article", "title": "Hello", "text": "Inline response", "description": None}]


@pytest.mark.asyncio
async def test_handler_exception_does_not_crash_router():
    local_app = TeleBridgeApp()
    client = StubClient()
    seen: list[str] = []

    @local_app.command("boom")
    async def boom(ctx):
        raise RuntimeError("boom")

    @local_app.command("ok")
    async def ok(ctx):
        seen.append("ok")

    assert await local_app.router.dispatch_message(build_context(local_app=local_app, client=client, text="/boom")) is True
    assert await local_app.router.dispatch_message(build_context(local_app=local_app, client=client, text="/ok")) is True
    assert seen == ["ok"]


@pytest.mark.asyncio
async def test_unknown_commands_and_empty_messages_do_not_crash():
    local_app = TeleBridgeApp()
    client = StubClient()

    @local_app.command("known")
    async def known(ctx):
        return None

    assert await local_app.router.dispatch_message(build_context(local_app=local_app, client=client, text="/missing")) is False
    assert await local_app.router.dispatch_message(build_context(local_app=local_app, client=client, text="")) is False


@pytest.mark.asyncio
async def test_client_update_handlers_are_protected():
    logger = configure_logging("DEBUG", "telebridge-test-client")
    runtime_app = SimpleNamespace(config=TeleBridgeConfig())
    client = UnifiedClient(runtime_app, runtime_app.config, logger)

    class ExplodingRouter:
        async def dispatch_message(self, ctx):
            raise RuntimeError("dispatch failed")

        async def dispatch_button(self, ctx):
            raise RuntimeError("dispatch failed")

        async def dispatch_inline(self, ctx):
            raise RuntimeError("dispatch failed")

    client._router = ExplodingRouter()

    await client._on_bot_message(
        SimpleNamespace(
            text="/ping",
            caption=None,
            chat=SimpleNamespace(id=100, type="private"),
            from_user=SimpleNamespace(id=200),
            message_id=1,
        )
    )
    await client._on_bot_callback(SimpleNamespace(message=None, data="confirm", from_user=SimpleNamespace(id=200)))
    await client._on_user_message(object())
    await client._on_user_callback(object())


@pytest.mark.asyncio
async def test_duplicate_message_tracker_and_window_limiter():
    tracker = DuplicateMessageTracker(limit=2, period=60.0)
    limiter = SlidingWindowRateLimiter(max_calls=1, period=0.01)

    # ``limit`` identical payloads are free; the next repeat gets a cooldown.
    assert await tracker.extra_delay("hello") == 0.0
    assert await tracker.extra_delay("hello") == 0.0
    assert await tracker.extra_delay("hello") > 0.0
    assert await limiter.wait_for_slot() == 0.0
    assert await limiter.wait_for_slot() > 0.0


@pytest.mark.asyncio
async def test_edited_handler_dispatch_runs_all_matching_handlers():
    local_app = TeleBridgeApp()
    seen: list[str] = []

    @local_app.edited()
    async def on_edit_one(ctx):
        seen.append("one")

    @local_app.edited(filters.private)
    async def on_edit_two(ctx):
        seen.append("two")

    @local_app.edited(filters.group)
    async def on_edit_group(ctx):
        seen.append("group")

    client = StubClient()
    ctx = build_context(local_app=local_app, client=client, text="edited body")

    handled = await local_app.router.dispatch_edited(ctx)
    assert handled is True
    assert seen == ["one", "two"]

    group_ctx = build_context(local_app=local_app, client=client, chat_type="supergroup")
    seen.clear()
    await local_app.router.dispatch_edited(group_ctx)
    assert seen == ["one", "group"]


@pytest.mark.asyncio
async def test_client_edited_update_handlers_dispatch():
    logger = configure_logging("DEBUG", "telebridge-test-edited")
    runtime_app = SimpleNamespace(config=TeleBridgeConfig())
    client = UnifiedClient(runtime_app, runtime_app.config, logger)

    dispatched: list[object] = []

    class RecordingRouter:
        async def dispatch_edited(self, ctx):
            dispatched.append(ctx)

    client._router = RecordingRouter()

    await client._on_bot_edited(
        SimpleNamespace(
            text="updated text",
            caption=None,
            chat=SimpleNamespace(id=100, type="private"),
            from_user=SimpleNamespace(id=200),
            message_id=7,
        )
    )
    await client._on_user_edited(
        SimpleNamespace(raw_text="updated text", chat_id=100, message=SimpleNamespace(id=7, sender_id=200))
    )

    assert len(dispatched) == 2
    assert dispatched[0].backend == "bot"
    assert dispatched[0].message_id == 7
    assert dispatched[1].backend == "userbot"


@pytest.mark.asyncio
async def test_context_react_calls_client_set_reaction():
    local_app = TeleBridgeApp()
    client = StubClient()
    ctx = build_context(local_app=local_app, client=client)

    await ctx.react("👍")

    kind, payload = client.calls[-1]
    assert kind == "set_reaction"
    assert payload["chat_id"] == 100
    assert payload["message_id"] == 55
    assert payload["emoji"] == "👍"
    assert payload["backend"] == "bot"


@pytest.mark.asyncio
async def test_reply_and_edit_forward_parse_mode():
    local_app = TeleBridgeApp()
    client = StubClient()
    ctx = build_context(local_app=local_app, client=client)

    await ctx.reply("<b>hello</b>", parse_mode="HTML")
    kind, payload = client.calls[-1]
    assert kind == "send_message"
    assert payload["parse_mode"] == "HTML"

    await ctx.edit("<i>updated</i>", parse_mode="HTML")
    kind, payload = client.calls[-1]
    assert kind == "edit_message"
    assert payload["parse_mode"] == "HTML"


@pytest.mark.asyncio
async def test_command_cooldown_blocks_repeat_within_window():
    local_app = TeleBridgeApp()
    calls: list[int] = []

    @local_app.command("ping", cooldown=60.0)
    async def ping(ctx):
        calls.append(1)

    client = StubClient()

    first = build_context(local_app=local_app, client=client, text="/ping", user_id=1)
    assert await local_app.router.dispatch_message(first) is True
    assert len(calls) == 1

    # Same user within the cooldown window: handler is skipped.
    repeat = build_context(local_app=local_app, client=client, text="/ping", user_id=1)
    assert await local_app.router.dispatch_message(repeat) is False
    assert len(calls) == 1

    # A different user is not affected by the first user's cooldown.
    other = build_context(local_app=local_app, client=client, text="/ping", user_id=2)
    assert await local_app.router.dispatch_message(other) is True
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_button_cooldown_blocks_repeat_within_window():
    local_app = TeleBridgeApp()
    calls: list[int] = []

    @local_app.button("confirm", cooldown=60.0)
    async def confirm(ctx):
        calls.append(1)

    client = StubClient()
    first = build_context(local_app=local_app, client=client, callback_data="confirm")
    assert await local_app.router.dispatch_button(first) is True

    repeat = build_context(local_app=local_app, client=client, callback_data="confirm")
    assert await local_app.router.dispatch_button(repeat) is False
    assert len(calls) == 1


def test_negative_cooldown_rejected():
    local_app = TeleBridgeApp()
    with pytest.raises(ValueError, match="Cooldown"):
        @local_app.command("x", cooldown=-1.0)
        async def x(ctx):
            return ctx


@pytest.mark.asyncio
async def test_context_state_is_scoped_per_backend_chat_and_user():
    local_app = TeleBridgeApp()
    client = StubClient()
    ctx_one = build_context(local_app=local_app, client=client, user_id=1)
    ctx_two = build_context(local_app=local_app, client=client, user_id=2)

    ctx_one.state["step"] = "awaiting_email"
    assert ctx_one.state == {"step": "awaiting_email"}
    assert ctx_two.state == {}

    # Same key returns the same dict.
    assert ctx_one.state is local_app.state.get(("bot", 100, 1))

    cleared = local_app.state.clear(("bot", 100, 1))
    assert cleared == {"step": "awaiting_email"}
    assert ctx_one.state == {}


@pytest.mark.asyncio
async def test_bot_album_messages_are_grouped_and_dispatched():
    logger = configure_logging("DEBUG", "telebridge-test-album")
    runtime_app = SimpleNamespace(config=TeleBridgeConfig(album_grouping_delay=0.01))
    client = UnifiedClient(runtime_app, runtime_app.config, logger)

    dispatched: list[object] = []

    class RecordingRouter:
        async def dispatch_album(self, ctx):
            dispatched.append(ctx)

    client._router = RecordingRouter()

    def album_message(message_id, caption=None):
        return SimpleNamespace(
            message_id=message_id,
            caption=caption,
            text=None,
            chat=SimpleNamespace(id=100, type="supergroup"),
            from_user=SimpleNamespace(id=200),
            media_group_id="group-1",
        )

    await client._on_bot_message(album_message(1, caption="look"))
    await client._on_bot_message(album_message(2))

    # The debounce timer fires asynchronously; give it a moment.
    await asyncio.sleep(0.05)

    assert len(dispatched) == 1
    ctx = dispatched[0]
    assert ctx.backend == "bot"
    assert len(ctx.messages) == 2
    assert ctx.message_id == 1
    assert ctx.text == "look"


@pytest.mark.asyncio
async def test_userbot_album_event_dispatches_all_messages():
    logger = configure_logging("DEBUG", "telebridge-test-album-user")
    runtime_app = SimpleNamespace(config=TeleBridgeConfig())
    client = UnifiedClient(runtime_app, runtime_app.config, logger)

    dispatched: list[object] = []

    class RecordingRouter:
        async def dispatch_album(self, ctx):
            dispatched.append(ctx)

    client._router = RecordingRouter()

    event = SimpleNamespace(
        messages=[SimpleNamespace(id=1, raw_text="album caption", sender_id=7)],
        chat_id=100,
    )
    async def get_chat():
        return SimpleNamespace(id=100, title="Chat", broadcast=False, megagroup=True)

    event.get_chat = get_chat

    await client._on_user_album(event)

    assert len(dispatched) == 1
    ctx = dispatched[0]
    assert ctx.backend == "userbot"
    assert len(ctx.messages) == 1
    assert ctx.text == "album caption"
    assert ctx.chat_type == "supergroup"


@pytest.mark.asyncio
async def test_bot_service_messages_dispatch_chat_actions():
    logger = configure_logging("DEBUG", "telebridge-test-actions")
    runtime_app = SimpleNamespace(config=TeleBridgeConfig())
    client = UnifiedClient(runtime_app, runtime_app.config, logger)

    dispatched: list[tuple[str, int | None]] = []

    class RecordingRouter:
        async def dispatch_chat_action(self, ctx):
            dispatched.append((ctx.chat_action, ctx.user_id))

    client._router = RecordingRouter()

    join_message = SimpleNamespace(
        new_chat_members=[SimpleNamespace(id=11), SimpleNamespace(id=12)],
        left_chat_member=None,
        new_chat_title=None,
        pinned_message=None,
        text=None,
        caption=None,
        chat=SimpleNamespace(id=100, type="supergroup"),
        from_user=SimpleNamespace(id=1),
        message_id=5,
    )
    await client._on_bot_message(join_message)
    assert dispatched == [("join", 11), ("join", 12)]

    leave_message = SimpleNamespace(
        new_chat_members=None,
        left_chat_member=SimpleNamespace(id=11),
        new_chat_title=None,
        pinned_message=None,
        text=None,
        caption=None,
        chat=SimpleNamespace(id=100, type="supergroup"),
        from_user=SimpleNamespace(id=1),
        message_id=6,
    )
    await client._on_bot_message(leave_message)
    assert dispatched[-1] == ("leave", 11)

    title_message = SimpleNamespace(
        new_chat_members=None,
        left_chat_member=None,
        new_chat_title="New name",
        pinned_message=None,
        text=None,
        caption=None,
        chat=SimpleNamespace(id=100, type="supergroup"),
        from_user=SimpleNamespace(id=1),
        message_id=7,
    )
    await client._on_bot_message(title_message)
    assert dispatched[-1] == ("title", 1)

    pin_message = SimpleNamespace(
        new_chat_members=None,
        left_chat_member=None,
        new_chat_title=None,
        pinned_message=SimpleNamespace(text="pinned body"),
        text=None,
        caption=None,
        chat=SimpleNamespace(id=100, type="supergroup"),
        from_user=SimpleNamespace(id=1),
        message_id=8,
    )
    await client._on_bot_message(pin_message)
    assert dispatched[-1] == ("pin", 1)


@pytest.mark.asyncio
async def test_userbot_chat_action_event_maps_kinds():
    logger = configure_logging("DEBUG", "telebridge-test-actions-user")
    runtime_app = SimpleNamespace(config=TeleBridgeConfig())
    client = UnifiedClient(runtime_app, runtime_app.config, logger)

    dispatched: list[tuple[str, int | None]] = []

    class RecordingRouter:
        async def dispatch_chat_action(self, ctx):
            dispatched.append((ctx.chat_action, ctx.user_id))

    client._router = RecordingRouter()

    join_event = SimpleNamespace(user_joined=True, user_left=False, user_kicked=False,
                                 user_added=False, new_title=None, new_pin=False, user_ids=[31, 32])
    async def join_get_chat():
        return SimpleNamespace(id=100, title="Chat", broadcast=False, megagroup=True)

    join_event.get_chat = join_get_chat
    await client._on_user_chat_action(join_event)
    assert dispatched == [("join", 31), ("join", 32)]

    title_event = SimpleNamespace(user_joined=False, user_left=False, user_kicked=False,
                                  user_added=False, new_title="Fresh title", new_pin=False, user_ids=[])
    async def title_get_chat():
        return SimpleNamespace(id=100, title="Fresh title", broadcast=False, megagroup=True)

    title_event.get_chat = title_get_chat
    await client._on_user_chat_action(title_event)
    assert dispatched[-1] == ("title", None)


@pytest.mark.asyncio
async def test_chat_action_router_matches_kinds():
    local_app = TeleBridgeApp()
    seen: list[str] = []

    @local_app.chat_action("join")
    async def on_join(ctx):
        seen.append("join")

    @local_app.chat_action("leave", "title")
    async def on_exit(ctx):
        seen.append("exit")

    with pytest.raises(ValueError, match="Unknown chat action"):
        @local_app.chat_action("dance")
        async def bad(ctx):
            return ctx

    client = StubClient()

    def action_ctx(kind):
        ctx = build_context(local_app=local_app, client=client)
        ctx.chat_action = kind
        return ctx

    assert await local_app.router.dispatch_chat_action(action_ctx("join")) is True
    assert await local_app.router.dispatch_chat_action(action_ctx("leave")) is True
    assert await local_app.router.dispatch_chat_action(action_ctx("pin")) is False
    assert seen == ["join", "exit"]
