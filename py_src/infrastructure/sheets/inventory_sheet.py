from __future__ import annotations
from datetime import datetime, timezone, timedelta
from gspread import Worksheet
from py_src.domain.value_objects.inventory_summary import InventorySummary

JST = timezone(timedelta(hours=9))

HEADERS = [
    "ASIN",
    "SKU",
    "販売価格",
    "販売可能\n(fulfillableQuantity)",
    "納品準備中\n(inboundWorkingQuantity)",
    "納品中\n(inboundShippedQuantity)",
    "受領中\n(inboundReceivingQuantity)",
    "予約済合計\n(totalReservedQuantity)",
    "注文確保\n(pendingCustomerOrderQuantity)",
    "転送中\n(pendingTransshipmentQuantity)",
    "処理中\n(fcProcessingQuantity)",
    "最終更新日時",
    "コンディション",
]
COLUMN_COUNT = len(HEADERS)


class InventorySheet:
    def __init__(self, worksheet: Worksheet) -> None:
        self._worksheet = worksheet

    def write_inventory_data(self, summaries: list[InventorySummary]) -> None:
        timestamp = datetime.now(JST).strftime("%Y/%m/%d %H:%M:%S")
        rows = [HEADERS, *(s.to_row(timestamp) for s in summaries)]
        # 旧明細の消去と新明細を一度に反映し、集計中に全商品が一時的にゼロになるのを防ぐ。
        rows.extend([""] * COLUMN_COUNT for _ in range(self._worksheet.row_count - len(rows)))
        self._worksheet.batch_update([{"range": "A1", "values": rows}], raw=True)
