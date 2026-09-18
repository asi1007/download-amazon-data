from __future__ import annotations

from dataclasses import dataclass

from py_src.domain.repositories.price_repository import BuyBoxPriceRepository
from py_src.domain.repositories.rival_price_sheet import RivalPriceSheetInterface
from py_src.domain.repositories.short_url_resolver import ShortUrlResolverInterface
from py_src.usecases.rival_price_updates import (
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


class UpdateRivalPricesUseCase:
    def __init__(
        self,
        sheet: RivalPriceSheetInterface,
        resolver: ShortUrlResolverInterface,
        price_repository: BuyBoxPriceRepository,
    ) -> None:
        self._sheet = sheet
        self._resolver = resolver
        self._price_repository = price_repository

    def execute(self, dry_run: bool = False) -> RivalPriceResult:
        asin_values, url_values, price_values, price_column = self._sheet.read_grid()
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
        if updates and not dry_run:
            self._sheet.apply_updates(updates)
        return RivalPriceResult(
            rows_checked=len(rows), cells_written=len(updates), skipped=skipped
        )
