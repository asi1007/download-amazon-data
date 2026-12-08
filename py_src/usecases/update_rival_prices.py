from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Sequence

from py_src.domain.repositories.price_repository import BuyBoxPriceRepository
from py_src.domain.repositories.rival_price_sheet import RivalPriceSheetInterface
from py_src.domain.repositories.short_url_resolver import ShortUrlResolverInterface
from py_src.usecases.rival_price_updates import (
    RivalRow,
    SkippedRow,
    apply_resolved,
    asins_to_price,
    build_updates,
    select_rows,
    urls_to_resolve,
)


class EmptyRivalPricesError(RuntimeError):
    pass


@dataclass(frozen=True)
class RivalPriceResult:
    rows_checked: int
    cells_written: int
    skipped: list[SkippedRow]
    sales_cells_written: int = 0
    sales_skipped: list[SkippedRow] = field(default_factory=list)


class UpdateRivalPricesUseCase:
    def __init__(
        self,
        sheet: RivalPriceSheetInterface,
        resolver: ShortUrlResolverInterface,
        price_repository: BuyBoxPriceRepository,
        fetch_monthly_sales: Callable[[list[str]], dict[str, int]] | None = None,
    ) -> None:
        self._sheet = sheet
        self._resolver = resolver
        self._price_repository = price_repository
        self._fetch_monthly_sales = fetch_monthly_sales

    def execute(self, dry_run: bool = False) -> RivalPriceResult:
        if self._fetch_monthly_sales is not None:
            grid, sales_column = self._sheet.read_grid_with_sales()
        else:
            grid, sales_column = self._sheet.read_grid(), None
        asin_values, url_values, price_values, price_column = grid
        rows = select_rows(asin_values, url_values, price_values)
        if not rows:
            return RivalPriceResult(rows_checked=0, cells_written=0, skipped=[])

        rows = apply_resolved(rows, self._resolver.resolve(urls_to_resolve(rows)))
        prices = self._price_repository.get_buy_box_prices(asins_to_price(rows))
        if not prices:
            raise EmptyRivalPricesError(
                f"ライバル {len(rows)} 行の価格が1件も取れませんでした"
            )

        updates, skipped = build_updates(rows, prices, price_column)
        sales_updates, sales_skipped = self._sales_updates(rows, sales_column)
        if (updates or sales_updates) and not dry_run:
            self._sheet.apply_updates(updates + sales_updates)
        return RivalPriceResult(
            rows_checked=len(rows), cells_written=len(updates), skipped=skipped,
            sales_cells_written=len(sales_updates), sales_skipped=sales_skipped,
        )

    def _sales_updates(
        self, rows: Sequence[RivalRow], column: tuple[list[str], int] | None
    ) -> tuple[list[dict], list[SkippedRow]]:
        if self._fetch_monthly_sales is None or column is None:
            return [], []
        current, index = column
        sales = self._fetch_monthly_sales(asins_to_price(rows))
        sales_rows = [RivalRow(row.row, row.links, current[row.row - 1]) for row in rows]
        return build_updates(sales_rows, sales, index, formatter=str)
