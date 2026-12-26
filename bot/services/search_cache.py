"""Per-user short-lived search context for paginated inline callbacks."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(slots=True)
class SearchState:
    mode: str
    title: str
    query: str = ""
    genre_id: int | None = None
    year: int | None = None
    country: str | None = None
    countries: list[str] = field(default_factory=list)
    expires_at: float = field(default=0.0)


class SearchCache:
    def __init__(self, ttl: int = 1800) -> None:
        self._ttl = ttl
        self._items: dict[int, SearchState] = {}

    def put(self, user_id: int, state: SearchState) -> None:
        state.expires_at = time.monotonic() + self._ttl
        self._items[user_id] = state

    def get(self, user_id: int) -> SearchState | None:
        state = self._items.get(user_id)
        if state is None:
            return None
        if state.expires_at <= time.monotonic():
            self._items.pop(user_id, None)
            return None
        return state

    def clear(self, user_id: int) -> None:
        self._items.pop(user_id, None)


search_cache = SearchCache()
