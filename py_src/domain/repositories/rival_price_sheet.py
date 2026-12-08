from __future__ import annotations

from typing import Protocol


PriceGrid = tuple[list[str], list[str], list[str], int]
SalesColumn = tuple[list[str], int]


class RivalPriceSheetInterface(Protocol):
    def read_grid(self) -> PriceGrid: ...

    def read_grid_with_sales(self) -> tuple[PriceGrid, SalesColumn]: ...

    def apply_updates(self, updates: list[dict]) -> None: ...
