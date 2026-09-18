from __future__ import annotations

from gspread import Worksheet
from gspread.utils import ValueRenderOption

from sales_data.infrastructure.sheets.layout import ASIN_COLUMN, HEADER_ROW, find_column
from sales_data.infrastructure.sheets.retry import retry_on_transient_error

RIVAL_URL_HEADER = "ライバルURL"
RIVAL_PRICE_HEADER = "ライバル価格"


class RivalPriceSheet:
    def __init__(self, worksheet: Worksheet) -> None:
        self._worksheet = worksheet

    @retry_on_transient_error
    def read_grid(self) -> tuple[list[str], list[str], list[str], int]:
        header = self._worksheet.row_values(
            HEADER_ROW, value_render_option=ValueRenderOption.unformatted
        )
        url_column = find_column(header, RIVAL_URL_HEADER)
        price_column = find_column(header, RIVAL_PRICE_HEADER)
        values = self._worksheet.get_all_values()
        return (
            [_at(row, ASIN_COLUMN) for row in values],
            [_at(row, url_column) for row in values],
            [_at(row, price_column) for row in values],
            price_column,
        )

    @retry_on_transient_error
    def apply_updates(self, updates: list[dict]) -> None:
        if not updates:
            return
        self._worksheet.batch_update(updates, value_input_option="RAW")


def _at(row: list[str], column: int) -> str:
    return row[column - 1].strip() if len(row) >= column else ""
