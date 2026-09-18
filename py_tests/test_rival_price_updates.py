"""売上/日 のライバル価格列に書く内容を組み立てる。

URL が複数ある行は改行区切りで並べ、URL の並び順を保つ。1つでも価格が
取れなかった行は書き換えない。位置がずれた値を混ぜるより、古い値を残して
ログに出すほうが後から直せる。
"""
from py_src.usecases.rival_links import RivalLink
from py_src.usecases.rival_price_updates import (
    RivalRow,
    apply_resolved,
    asins_to_price,
    build_updates,
    format_price,
    select_rows,
    urls_to_resolve,
)

PRICE_COLUMN = 9  # I列

ASIN_VALUES = ["ASIN", "", "", "", "B0AAAAAAAA", "", "B0BBBBBBBB"]
URL_VALUES = [
    "ライバル\nURL", "", "", "",
    "https://www.amazon.co.jp/dp/B0RIVAL001", "",
    "https://www.amazon.co.jp/dp/B0RIVAL002\nhttps://www.amazon.co.jp/dp/B0RIVAL003",
]
PRICE_VALUES = ["ライバル\n価格", "", "", "", "¥100", "", ""]


class TestFormatPrice:
    def test_円記号と桁区切りを付ける(self) -> None:
        assert format_price(1699) == "¥1,699"

    def test_小数は丸める(self) -> None:
        assert format_price(699.0) == "¥699"


class TestSelectRows:
    def test_URLがあるASIN行だけを拾う(self) -> None:
        rows = select_rows(ASIN_VALUES, URL_VALUES, PRICE_VALUES)

        assert [row.row for row in rows] == [5, 7]

    def test_リンクを改行で分けて順序どおりに持つ(self) -> None:
        rows = select_rows(ASIN_VALUES, URL_VALUES, PRICE_VALUES)

        assert [link.asin for link in rows[1].links] == ["B0RIVAL002", "B0RIVAL003"]

    def test_現在の値を持つ(self) -> None:
        rows = select_rows(ASIN_VALUES, URL_VALUES, PRICE_VALUES)

        assert rows[0].current == "¥100"
        assert rows[1].current == ""

    def test_URLが空のASIN行は拾わない(self) -> None:
        rows = select_rows(["ASIN", "B0AAAAAAAA"], ["ライバルURL", ""], ["ライバル価格", ""])

        assert rows == []

    def test_ASINが無い行は拾わない(self) -> None:
        # 広告行・ラベル行には A列が無いのに URL 列が埋まって見えることがある
        rows = select_rows(
            ["ASIN", "", "広告経由"],
            ["ライバルURL", "https://www.amazon.co.jp/dp/B0RIVAL001", ""],
            ["ライバル価格", "", ""],
        )

        assert rows == []

    def test_価格列が短い行でも落ちない(self) -> None:
        rows = select_rows(
            ["ASIN", "B0AAAAAAAA"], ["ライバルURL", "https://www.amazon.co.jp/dp/B0RIVAL001"], []
        )

        assert rows[0].current == ""


def _row(row: int, asins: list[str], current: str = "") -> RivalRow:
    return RivalRow(
        row=row,
        links=[RivalLink(url=f"https://www.amazon.co.jp/dp/{a}", asin=a, needs_resolving=False)
               for a in asins],
        current=current,
    )


class TestBuildUpdates:
    def test_1つのURLの価格を書く(self) -> None:
        updates, skipped = build_updates(
            [_row(5, ["B0RIVAL001"])], {"B0RIVAL001": 699.0}, PRICE_COLUMN
        )

        assert updates == [{"range": "I5", "values": [["¥699"]]}]
        assert skipped == []

    def test_複数URLは改行で区切って並び順を保つ(self) -> None:
        updates, _ = build_updates(
            [_row(7, ["B0RIVAL002", "B0RIVAL003"])],
            {"B0RIVAL003": 749.0, "B0RIVAL002": 699.0},
            PRICE_COLUMN,
        )

        assert updates == [{"range": "I7", "values": [["¥699\n¥749"]]}]

    def test_価格が1つでも欠けた行は書き換えずに残す(self) -> None:
        updates, skipped = build_updates(
            [_row(7, ["B0RIVAL002", "B0RIVAL003"], current="¥600\n¥700")],
            {"B0RIVAL002": 699.0},
            PRICE_COLUMN,
        )

        assert updates == []
        assert [s.row for s in skipped] == [7]
        assert skipped[0].asins_without_price == ["B0RIVAL003"]

    def test_ASINが取れなかったリンクがある行も書き換えない(self) -> None:
        row = RivalRow(
            row=9,
            links=[RivalLink(url="https://amzn.asia/d/xxx", asin="", needs_resolving=True)],
            current="¥500",
        )

        updates, skipped = build_updates([row], {}, PRICE_COLUMN)

        assert updates == []
        assert skipped[0].unresolved_urls == ["https://amzn.asia/d/xxx"]

    def test_値が変わらない行は書かない(self) -> None:
        updates, skipped = build_updates(
            [_row(5, ["B0RIVAL001"], current="¥699")], {"B0RIVAL001": 699.0}, PRICE_COLUMN
        )

        assert updates == []
        assert skipped == []

    def test_書式が違うだけの既存値は書き直す(self) -> None:
        # 手入力の "699" は "¥699" に揃える
        updates, _ = build_updates(
            [_row(5, ["B0RIVAL001"], current="699")], {"B0RIVAL001": 699.0}, PRICE_COLUMN
        )

        assert updates == [{"range": "I5", "values": [["¥699"]]}]


class TestApplyResolved:
    def test_解決したASINをリンクに入れる(self) -> None:
        row = RivalRow(
            row=5,
            links=[RivalLink(url="https://amzn.asia/d/xxx", asin="", needs_resolving=True)],
            current="",
        )

        applied = apply_resolved([row], {"https://amzn.asia/d/xxx": "B0RIVAL001"})

        assert applied[0].links[0].asin == "B0RIVAL001"
        assert applied[0].links[0].needs_resolving is False

    def test_解決できなかったリンクはそのまま残す(self) -> None:
        row = RivalRow(
            row=5,
            links=[RivalLink(url="https://amzn.asia/d/xxx", asin="", needs_resolving=True)],
            current="",
        )

        applied = apply_resolved([row], {})

        assert applied[0].links[0].asin == ""

    def test_解決済みのリンクは触らない(self) -> None:
        row = _row(5, ["B0RIVAL001"])

        applied = apply_resolved([row], {})

        assert applied[0].links[0].asin == "B0RIVAL001"


class TestUnresolvedUrls:
    def test_解決が要るURLだけを集める(self) -> None:
        rows = [
            RivalRow(
                row=5,
                links=[
                    RivalLink(url="https://amzn.asia/d/xxx", asin="", needs_resolving=True),
                    RivalLink(url="https://www.amazon.co.jp/dp/B0RIVAL001",
                              asin="B0RIVAL001", needs_resolving=False),
                ],
                current="",
            ),
            RivalRow(
                row=7,
                links=[RivalLink(url="https://amzn.asia/d/xxx", asin="", needs_resolving=True)],
                current="",
            ),
        ]

        assert urls_to_resolve(rows) == ["https://amzn.asia/d/xxx"]


class TestAsinsToPrice:
    def test_重複を除いて並び順を保つ(self) -> None:
        rows = [_row(5, ["B0RIVAL001", "B0RIVAL002"]), _row(7, ["B0RIVAL002"])]

        assert asins_to_price(rows) == ["B0RIVAL001", "B0RIVAL002"]

    def test_ASINが取れていないリンクは除く(self) -> None:
        rows = [
            RivalRow(
                row=5,
                links=[RivalLink(url="https://amzn.asia/d/xxx", asin="", needs_resolving=True)],
                current="",
            )
        ]

        assert asins_to_price(rows) == []
