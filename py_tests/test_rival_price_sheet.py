"""売上/日 のライバルURL列・ライバル価格列を読み書きする。

列はヘッダー名で引く。見出しは改行入り（'ライバル\\nURL'）なので、
layout.find_column の正規化に任せる。
"""
from unittest.mock import Mock

import pytest

from py_src.infrastructure.sheets.rival_price_sheet import RivalPriceSheet

HEADER = [
    "ASIN", "発注数", "発注量目安", "発注量目安2", "発注金額", "画像", "商品名",
    "ライバル\nURL", "ライバル\n価格", "ライバルセール",
]
GRID = [
    HEADER,
    ["B0AAAAAAAA", "", "", "", "", "", "商品名", "https://a/dp/B0RIVAL001", "¥699", "無し"],
    ["", "", "", "", "", "", "営業利益"],
]


def _worksheet() -> Mock:
    worksheet = Mock()
    worksheet.row_values.return_value = HEADER
    worksheet.get_all_values.return_value = GRID
    return worksheet


class TestRivalPriceSheet:
    def test_ASIN列とライバルURL列と価格列を返す(self) -> None:
        asins, urls, prices, price_column = RivalPriceSheet(_worksheet()).read_grid()

        assert asins == ["ASIN", "B0AAAAAAAA", ""]
        assert urls == ["ライバル\nURL", "https://a/dp/B0RIVAL001", ""]
        assert prices == ["ライバル\n価格", "¥699", ""]
        assert price_column == 9

    def test_列が足りない行でも落ちない(self) -> None:
        worksheet = _worksheet()
        worksheet.get_all_values.return_value = [HEADER, ["B0AAAAAAAA"]]

        asins, urls, prices, _ = RivalPriceSheet(worksheet).read_grid()

        assert (asins, urls, prices) == (["ASIN", "B0AAAAAAAA"], ["ライバル\nURL", ""], ["ライバル\n価格", ""])

    def test_ライバルURL列が無ければ落とす(self) -> None:
        worksheet = _worksheet()
        worksheet.row_values.return_value = ["ASIN", "商品名"]

        with pytest.raises(ValueError):
            RivalPriceSheet(worksheet).read_grid()

    def test_書き込みは一括で行う(self) -> None:
        worksheet = _worksheet()
        updates = [{"range": "I6", "values": [["¥699"]]}]

        RivalPriceSheet(worksheet).apply_updates(updates)

        # "¥699" は文字列として入っている列なので RAW で書く。USER_ENTERED だと
        # 1件のときだけ通貨数値になり、複数件（改行区切り）と型が食い違う
        worksheet.batch_update.assert_called_once_with(updates, value_input_option="RAW")

    def test_書くものが無ければAPIを呼ばない(self) -> None:
        worksheet = _worksheet()

        RivalPriceSheet(worksheet).apply_updates([])

        worksheet.batch_update.assert_not_called()
