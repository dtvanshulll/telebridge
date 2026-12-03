"""Routing primitives for commands, buttons, inline queries, and middleware."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from telebridge.filters import FILTER_ATTR, HANDLER_ATTR, FilterSpec
from telebridge.utils import ParsedCommand, error_boundary

HandlerCallback = Callable[[Any], Awaitable[Any]]
MiddlewareCallback = Callable[[Any, Callable[[], Awaitable[Any]]], Awaitable[Any]]


@dataclass(slots=True)
class BaseHandler:
    """A registered callback plus routing metadata."""

    callback: HandlerCallback
    filters: list[FilterSpec] = field(default_factory=list)
    owner_only: bool = False
    cooldown: float = 0.0


@dataclass(slots=True)
class CommandHandler(BaseHandler):
    commands: tuple[str, ...] = ()

    def matches(self, parsed: ParsedCommand | None) -> bool:
        return parsed is not None and parsed.name in self.commands


@dataclass(slots=True)
class ButtonHandler(BaseHandler):
    patterns: tuple[str, ...] = ()

    def matches(self, callback_data: str | None) -> bool:
        return callback_data is not None and callback_data in self.patterns


@dataclass(slots=True)
class InlineHandler(BaseHandler):
    def matches(self, _: Any = None) -> bool:
        return True


@dataclass(slots=True)
class EditedHandler(BaseHandler):
    def matches(self, _: Any = None) -> bool:
        return True


@dataclass(slots=True)
class AlbumHandler(BaseHandler):
    def matches(self, _: Any = None) -> bool:
        return True


VALID_CHAT_ACTION_KINDS = ("join", "leave", "title", "pin")


@dataclass(slots=True)
class ChatActionHandler(BaseHandler):
    kinds: tuple[str, ...] = ()

    def matches(self, kind: str | None) -> bool:
        return kind is not None and kind in self.kinds


class Router:
    """Register and dispatch command handlers, button handlers, and inline handlers."""

    def __init__(self, logger: Any) -> None:
        self.logger = logger
        self.handlers: list[CommandHandler] = []
        self.button_handlers: list[ButtonHandler] = []
        self.inline_handlers: list[InlineHandler] = []
        self.edited_handlers: list[EditedHandler] = []
        self.album_handlers: list[AlbumHandler] = []
        self.chat_action_handlers: list[ChatActionHandler] = []
        self.middlewares: list[MiddlewareCallback] = []
        self._cooldowns: dict[tuple[int, Any, Any], float] = {}
        self._cooldown_lock = asyncio.Lock()

    def command(
        self,
        *items: str | FilterSpec,
        owner: bool = False,
        cooldown: float = 0.0,
    ) -> Callable[[HandlerCallback], HandlerCallback]:
        names, extra_filters = self._split_items(items)
        normalized = tuple(name.lower() for name in names if name)
        if not normalized:
            raise ValueError("At least one command name is required")
        if cooldown < 0:
            raise ValueError("Cooldown must be zero or greater")

        def decorator(func: HandlerCallback) -> HandlerCallback:
            handler = CommandHandler(
                commands=normalized,
                callback=error_boundary(self.logger)(func),
                filters=self._collect_filters(func, extra_filters),
                owner_only=owner,
                cooldown=cooldown,
            )
            self.handlers.append(handler)
            self._track_handler(func, handler)

            for name in normalized:
                self.logger.debug("Command registered: %s", name)
            return func

        return decorator

    def button(
        self,
        *items: str | FilterSpec,
        owner: bool = False,
        cooldown: float = 0.0,
    ) -> Callable[[HandlerCallback], HandlerCallback]:
        names, extra_filters = self._split_items(items)
        normalized = tuple(name for name in names if name)
        if not normalized:
            raise ValueError("At least one callback data value is required")
        if cooldown < 0:
            raise ValueError("Cooldown must be zero or greater")

        def decorator(func: HandlerCallback) -> HandlerCallback:
            handler = ButtonHandler(
                patterns=normalized,
                callback=error_boundary(self.logger)(func),
                filters=self._collect_filters(func, extra_filters),
                owner_only=owner,
                cooldown=cooldown,
            )
            self.button_handlers.append(handler)
            self._track_handler(func, handler)

            for name in normalized:
                self.logger.debug("Button handler registered: %s", name)
            return func

        return decorator

    def inline(
        self,
        *filters: FilterSpec,
        owner: bool = False,
    ) -> Callable[[HandlerCallback], HandlerCallback]:
        def decorator(func: HandlerCallback) -> HandlerCallback:
            handler = InlineHandler(
                callback=error_boundary(self.logger)(func),
                filters=self._collect_filters(func, list(filters)),
                owner_only=owner,
            )
            self.inline_handlers.append(handler)
            self._track_handler(func, handler)
            self.logger.debug("Inline handler registered: %s", func.__name__)
            return func

        return decorator

    def edited(
        self,
        *filters: FilterSpec,
        owner: bool = False,
    ) -> Callable[[HandlerCallback], HandlerCallback]:
        """Register a handler for edited messages (all matching handlers run)."""

        def decorator(func: HandlerCallback) -> HandlerCallback:
            handler = EditedHandler(
                callback=error_boundary(self.logger)(func),
                filters=self._collect_filters(func, list(filters)),
                owner_only=owner,
            )
            self.edited_handlers.append(handler)
            self._track_handler(func, handler)
            self.logger.debug("Edited message handler registered: %s", func.__name__)
            return func

        return decorator

    def album(
        self,
        *filters: FilterSpec,
        owner: bool = False,
    ) -> Callable[[HandlerCallback], HandlerCallback]:
        """Register a handler for media groups/albums (all matching handlers run)."""

        def decorator(func: HandlerCallback) -> HandlerCallback:
            handler = AlbumHandler(
                callback=error_boundary(self.logger)(func),
                filters=self._collect_filters(func, list(filters)),
                owner_only=owner,
            )
            self.album_handlers.append(handler)
            self._track_handler(func, handler)
            self.logger.debug("Album handler registered: %s", func.__name__)
            return func

        return decorator

    def chat_action(
        self,
        *kinds: str,
        owner: bool = False,
    ) -> Callable[[HandlerCallback], HandlerCallback]:
        """Register a handler for chat actions: join, leave, title, or pin."""

        normalized = tuple(kind.lower() for kind in kinds if kind)
        invalid = [kind for kind in normalized if kind not in VALID_CHAT_ACTION_KINDS]
        if invalid:
            raise ValueError(
                f"Unknown chat action kind(s): {', '.join(invalid)}. "
                f"Valid kinds: {', '.join(VALID_CHAT_ACTION_KINDS)}"
            )
        if not normalized:
            raise ValueError("At least one chat action kind is required")

        def decorator(func: HandlerCallback) -> HandlerCallback:
            handler = ChatActionHandler(
                kinds=normalized,
                callback=error_boundary(self.logger)(func),
                filters=self._collect_filters(func, []),
                owner_only=owner,
            )
            self.chat_action_handlers.append(handler)
            self._track_handler(func, handler)
            self.logger.debug("Chat action handler registered: %s -> %s", func.__name__, normalized)
            return func

        return decorator

    def middleware(self, func: MiddlewareCallback) -> MiddlewareCallback:
        self.middlewares.append(func)
        self.logger.debug("Middleware registered: %s", func.__name__)
        return func

    async def dispatch(self, ctx: Any) -> bool:
        """Backward-compatible message dispatch entry point."""

        return await self.dispatch_message(ctx)

    async def dispatch_message(self, ctx: Any) -> bool:
        for handler in self.handlers:
            if not handler.matches(getattr(ctx, "parsed_command", None)):
                continue
            if not await self._passes_filters(handler, ctx):
                continue
            if not await self._cooldown_ready(handler, ctx):
                continue
            await self._run_handler(handler.callback, ctx)
            return True
        parsed = getattr(ctx, "parsed_command", None)
        if parsed is not None:
            self.logger.debug("Unknown command: %s", parsed.name)
        return False

    async def dispatch_button(self, ctx: Any) -> bool:
        for handler in self.button_handlers:
            if not handler.matches(getattr(ctx, "callback_data", None)):
                continue
            if not await self._passes_filters(handler, ctx):
                continue
            if not await self._cooldown_ready(handler, ctx):
                continue
            await self._run_handler(handler.callback, ctx)
            return True
        return False

    async def dispatch_inline(self, ctx: Any) -> list[Any]:
        results: list[Any] = []
        for handler in self.inline_handlers:
            if not handler.matches(ctx):
                continue
            if not await self._passes_filters(handler, ctx):
                continue
            payload = await self._run_handler(handler.callback, ctx)
            if payload is None:
                continue
            if isinstance(payload, list):
                results.extend(payload)
            else:
                results.append(payload)
        return results

    async def dispatch_edited(self, ctx: Any) -> bool:
        """Run every edited-message handler whose filters pass."""

        handled = False
        for handler in self.edited_handlers:
            if not await self._passes_filters(handler, ctx):
                continue
            await self._run_handler(handler.callback, ctx)
            handled = True
        return handled

    async def dispatch_album(self, ctx: Any) -> bool:
        """Run every album handler whose filters pass."""

        handled = False
        for handler in self.album_handlers:
            if not await self._passes_filters(handler, ctx):
                continue
            await self._run_handler(handler.callback, ctx)
            handled = True
        return handled

    async def dispatch_chat_action(self, ctx: Any) -> bool:
        for handler in self.chat_action_handlers:
            if not handler.matches(getattr(ctx, "chat_action", None)):
                continue
            if not await self._passes_filters(handler, ctx):
                continue
            if not await self._cooldown_ready(handler, ctx):
                continue
            await self._run_handler(handler.callback, ctx)
            return True
        return False

    def _split_items(self, items: tuple[str | FilterSpec, ...]) -> tuple[list[str], list[FilterSpec]]:
        names: list[str] = []
        filters: list[FilterSpec] = []
        for item in items:
            if isinstance(item, FilterSpec):
                filters.append(item)
            else:
                names.append(item)
        return names, filters

    def _collect_filters(self, func: HandlerCallback, extra_filters: list[FilterSpec]) -> list[FilterSpec]:
        registered = list(getattr(func, FILTER_ATTR, []))
        return [*registered, *extra_filters]

    @staticmethod
    def _track_handler(func: HandlerCallback, handler: BaseHandler) -> None:
        tracked = list(getattr(func, HANDLER_ATTR, []))
        tracked.append(handler)
        setattr(func, HANDLER_ATTR, tracked)

    async def _cooldown_ready(self, handler: BaseHandler, ctx: Any) -> bool:
        """Enforce a per-handler, per-chat/user cooldown. True when ready to run."""

        if handler.cooldown <= 0:
            return True

        key = (id(handler), getattr(ctx, "chat_id", 0), getattr(ctx, "user_id", None))
        now = time.monotonic()
        async with self._cooldown_lock:
            last = self._cooldowns.get(key)
            if last is not None and now - last < handler.cooldown:
                self.logger.debug(
                    "Cooldown active for handler '%s' (%.1fs remaining)",
                    handler.callback.__name__,
                    handler.cooldown - (now - last),
                )
                return False
            self._cooldowns[key] = now
            return True

    async def _passes_filters(self, handler: BaseHandler, ctx: Any) -> bool:
        if handler.owner_only:
            owner_id = getattr(getattr(ctx.app, "config", None), "owner_id", None)
            if owner_id is None or ctx.user_id != owner_id:
                return False

        for spec in handler.filters:
            try:
                if not await spec.check(ctx):
                    return False
            except Exception as exc:
                self.logger.error("Filter error: %s", exc, exc_info=True)
                return False
        return True

    async def _run_handler(self, callback: HandlerCallback, ctx: Any) -> Any:
        async def invoke(index: int) -> Any:
            if index >= len(self.middlewares):
                return await callback(ctx)

            middleware = self.middlewares[index]

            async def next_handler() -> Any:
                return await invoke(index + 1)

            return await middleware(ctx, next_handler)

        try:
            return await invoke(0)
        except Exception as exc:
            self.logger.error("Handler error: %s", exc, exc_info=True)
            return None
