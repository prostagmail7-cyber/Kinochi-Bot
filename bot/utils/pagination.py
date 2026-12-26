"""Small pagination helpers used by keyboards and lists."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil


@dataclass(slots=True)
class Page:
    items: list
    total: int
    page: int
    per_page: int

    @property
    def pages(self) -> int:
        return max(1, ceil(self.total / self.per_page)) if self.total else 1

    @property
    def has_prev(self) -> bool:
        return self.page > 0

    @property
    def has_next(self) -> bool:
        return self.page + 1 < self.pages

    @property
    def start_number(self) -> int:
        return self.page * self.per_page + 1 if self.total else 0

    @property
    def end_number(self) -> int:
        return min((self.page + 1) * self.per_page, self.total)


def page_info(page: int, per_page: int, total: int) -> tuple[int, int]:
    pages = max(1, ceil(total / per_page)) if total else 1
    safe_page = max(0, min(page, pages - 1))
    return safe_page, pages
