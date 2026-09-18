from __future__ import annotations

from typing import Protocol, Sequence


class ShortUrlResolverInterface(Protocol):
    def resolve(self, urls: Sequence[str]) -> dict[str, str]: ...
