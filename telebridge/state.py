"""Per-chat/user in-memory state storage (FSM-lite)."""

from __future__ import annotations

from typing import Any

StateKey = tuple[str, int, int | None]


class StateStore:
    """In-memory state dicts scoped per backend, chat, and user.

    State is intentionally ephemeral: it lives for the lifetime of the
    process and is meant for lightweight conversation flows, not durable
    storage. Persist to a database yourself when you need durability.
    """

    def __init__(self) -> None:
        self._data: dict[StateKey, dict[str, Any]] = {}

    def get(self, key: StateKey) -> dict[str, Any]:
        """Return the state dict for a key, creating an empty one if needed."""

        return self._data.setdefault(key, {})

    def clear(self, key: StateKey) -> dict[str, Any] | None:
        """Drop the state dict for a key and return it (or None if absent)."""

        return self._data.pop(key, None)

    def clear_all(self) -> None:
        """Drop every stored state."""

        self._data.clear()


__all__ = ["StateStore", "StateKey"]
