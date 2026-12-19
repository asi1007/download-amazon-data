from unittest.mock import Mock

import pytest
from gspread import Worksheet

from py_src.domain.value_objects.inventory_summary import InventorySummary
from py_src.infrastructure.sheets.inventory_sheet import InventorySheet


def _summary(sku: str, condition: str) -> InventorySummary:
    return InventorySummary.from_api_payload({
        "asin": "B000000001",
        "sellerSku": sku,
        "condition": condition,
        "inventoryDetails": {"fulfillableQuantity": 10},
    }).with_price(1250)


def test_writes_amazon_condition_for_each_sku_alongside_the_existing_columns() -> None:
    worksheet = Mock(spec=Worksheet, row_count=10)
    summaries = [_summary("regular", "NewItem"), _summary("other", "UsedLikeNew")]

    InventorySheet(worksheet).write_inventory_data(summaries)

    worksheet.batch_update.assert_called_once()
    values = worksheet.batch_update.call_args.args[0][0]["values"]
    headers, new, used = values[:3]
    assert headers[-2:] == ["最終更新日時", "コンディション"]
    assert len(headers) == len(new) == len(used)
    assert new[:-2] == ["B000000001", "regular", 1250, 10, 0, 0, 0, 0, 0, 0, 0]
    assert new[-2] == used[-2] and new[-2]
    assert new[-1] == "NewItem"
    assert used[-1] == "UsedLikeNew"
    assert len(values) == worksheet.row_count
    assert all(row == [""] * len(headers) for row in values[3:])
    worksheet.batch_clear.assert_not_called()


@pytest.mark.parametrize("payload", [{}, {"condition": None}, {"condition": " "}])
def test_missing_condition_cannot_publish_misleading_inventory(payload: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="コンディション"):
        InventorySummary.from_api_payload({"sellerSku": "regular", **payload})
