from __future__ import annotations

from typing import Protocol


class RivalPriceSheetInterface(Protocol):
    def read_grid(self) -> tuple[list[str], list[str], list[str], int]: ...

    def apply_updates(self, updates: list[dict]) -> None: ...
