"""売上/日 のライバル価格列を、ライバルURL の現在のカート価格で埋める。"""
from unittest.mock import Mock

import pytest

from py_src.usecases.update_rival_prices import (
    EmptyRivalPricesError,
    UpdateRivalPricesUseCase,
)

PRICE_COLUMN = 9
ASIN_VALUES = ["ASIN", "", "", "", "B0AAAAAAAA", "", "B0BBBBBBBB"]
URL_VALUES = [
    "ライバル\nURL", "", "", "",
    "https://www.amazon.co.jp/dp/B0RIVAL001", "",
    "https://amzn.asia/d/xxx",
]
PRICE_VALUES = ["ライバル\n価格", "", "", "", "", "", ""]


def _sheet() -> Mock:
    sheet = Mock()
    sheet.read_grid.return_value = (ASIN_VALUES, URL_VALUES, PRICE_VALUES, PRICE_COLUMN)
    return sheet


def _resolver(resolved: dict[str, str] | None = None) -> Mock:
    resolver = Mock()
    resolver.resolve.return_value = resolved or {}
    return resolver


def _prices(prices: dict[str, float]) -> Mock:
    repository = Mock()
    repository.get_buy_box_prices.return_value = prices
    return repository


class TestUpdateRivalPrices:
    def test_取れた価格を書き込む(self) -> None:
        sheet = _sheet()
        usecase = UpdateRivalPricesUseCase(
            sheet=sheet,
            resolver=_resolver({"https://amzn.asia/d/xxx": "B0RIVAL002"}),
            price_repository=_prices({"B0RIVAL001": 699.0, "B0RIVAL002": 749.0}),
        )

        result = usecase.execute()

        assert result.cells_written == 2
        sheet.apply_updates.assert_called_once_with(
            [
                {"range": "I5", "values": [["¥699"]]},
                {"range": "I7", "values": [["¥749"]]},
            ]
        )

    def test_短縮URLを解決してから価格を引く(self) -> None:
        repository = _prices({"B0RIVAL001": 699.0, "B0RIVAL002": 749.0})
        UpdateRivalPricesUseCase(
            sheet=_sheet(),
            resolver=_resolver({"https://amzn.asia/d/xxx": "B0RIVAL002"}),
            price_repository=repository,
        ).execute()

        repository.get_buy_box_prices.assert_called_once_with(["B0RIVAL001", "B0RIVAL002"])

    def test_価格が取れなかった行はスキップとして返す(self) -> None:
        result = UpdateRivalPricesUseCase(
            sheet=_sheet(),
            resolver=_resolver({"https://amzn.asia/d/xxx": "B0RIVAL002"}),
            price_repository=_prices({"B0RIVAL001": 699.0}),
        ).execute()

        assert result.cells_written == 1
        assert [s.row for s in result.skipped] == [7]

    def test_解決できなかった短縮URLもスキップとして返す(self) -> None:
        result = UpdateRivalPricesUseCase(
            sheet=_sheet(), resolver=_resolver(), price_repository=_prices({"B0RIVAL001": 699.0})
        ).execute()

        assert result.skipped[0].unresolved_urls == ["https://amzn.asia/d/xxx"]

    def test_ライバルURLが1件も無ければ何もしない(self) -> None:
        sheet = Mock()
        sheet.read_grid.return_value = (["ASIN", "B0AAAAAAAA"], ["ライバルURL", ""], [], 9)
        repository = _prices({})

        result = UpdateRivalPricesUseCase(
            sheet=sheet, resolver=_resolver(), price_repository=repository
        ).execute()

        assert result.rows_checked == 0
        repository.get_buy_box_prices.assert_not_called()
        sheet.apply_updates.assert_not_called()

    def test_1件も価格が取れなければ例外にしてシートに触らない(self) -> None:
        # 認可切れや API 障害を「全行スキップ」として静かに終わらせない。
        # 終了コードが 0 だと launchd の失敗通知が鳴らず、古い価格が残り続ける
        sheet = _sheet()

        with pytest.raises(EmptyRivalPricesError):
            UpdateRivalPricesUseCase(
                sheet=sheet,
                resolver=_resolver({"https://amzn.asia/d/xxx": "B0RIVAL002"}),
                price_repository=_prices({}),
            ).execute()

        sheet.apply_updates.assert_not_called()

    def test_書き換える行が無くても価格が取れていれば正常終了(self) -> None:
        sheet = Mock()
        sheet.read_grid.return_value = (
            ASIN_VALUES, URL_VALUES, ["ライバル\n価格", "", "", "", "¥699", "", "¥749"], PRICE_COLUMN
        )

        result = UpdateRivalPricesUseCase(
            sheet=sheet,
            resolver=_resolver({"https://amzn.asia/d/xxx": "B0RIVAL002"}),
            price_repository=_prices({"B0RIVAL001": 699.0, "B0RIVAL002": 749.0}),
        ).execute()

        assert result.cells_written == 0
        sheet.apply_updates.assert_not_called()

    def test_dry_runなら書き込まずに結果だけ返す(self) -> None:
        sheet = _sheet()

        result = UpdateRivalPricesUseCase(
            sheet=sheet,
            resolver=_resolver({"https://amzn.asia/d/xxx": "B0RIVAL002"}),
            price_repository=_prices({"B0RIVAL001": 699.0, "B0RIVAL002": 749.0}),
        ).execute(dry_run=True)

        assert result.cells_written == 2
        sheet.apply_updates.assert_not_called()


def test_weekly_update_writes_sales_in_url_order_and_preserves_missing_rows() -> None:
    sheet = _sheet()
    urls = URL_VALUES.copy()
    urls[4] += "\nhttps://www.amazon.co.jp/dp/B0RIVAL003"
    sheet.read_grid_with_sales.return_value = (
        (ASIN_VALUES, urls, PRICE_VALUES, PRICE_COLUMN), ([""] * 7, 10)
    )
    sales = Mock(return_value={"B0RIVAL003": 100, "B0RIVAL001": 50})

    result = UpdateRivalPricesUseCase(
        sheet=sheet,
        resolver=_resolver({"https://amzn.asia/d/xxx": "B0RIVAL002"}),
        price_repository=_prices({"B0RIVAL001": 699, "B0RIVAL003": 799, "B0RIVAL002": 749}),
        fetch_monthly_sales=sales,
    ).execute()

    sales.assert_called_once_with(["B0RIVAL001", "B0RIVAL003", "B0RIVAL002"])
    assert result.sales_cells_written == 1
    assert [row.row for row in result.sales_skipped] == [7]
    assert sheet.apply_updates.call_args.args[0][-1] == {
        "range": "J5", "values": [["50\n100"]],
    }
