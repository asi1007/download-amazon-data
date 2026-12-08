from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from gspread.utils import rowcol_to_a1

from py_src.usecases.rival_links import RivalLink, split_links
from sales_data.infrastructure.sheets.layout import ASIN_LENGTH

PRICE_SEPARATOR = "\n"


@dataclass(frozen=True)
class RivalRow:
    row: int
    links: list[RivalLink]
    current: str


@dataclass(frozen=True)
class SkippedRow:
    row: int
    asins_without_price: list[str] = field(default_factory=list)
    unresolved_urls: list[str] = field(default_factory=list)


def format_price(amount: float) -> str:
    return f"¥{round(amount):,}"


def select_rows(
    asin_values: Sequence[str], url_values: Sequence[str], price_values: Sequence[str]
) -> list[RivalRow]:
    rows = []
    for index in range(len(asin_values)):
        asin = _at(asin_values, index)
        if len(asin) != ASIN_LENGTH:
            continue
        links = [RivalLink.of(url) for url in split_links(_at(url_values, index))]
        if not links:
            continue
        rows.append(RivalRow(row=index + 1, links=links, current=_at(price_values, index)))
    return rows


def build_updates(
    rows: Sequence[RivalRow], prices: dict[str, float] | dict[str, int], price_column: int,
    formatter: Callable[[float], str] = format_price,
) -> tuple[list[dict], list[SkippedRow]]:
    updates = []
    skipped = []
    for row in rows:
        unresolved = [link.url for link in row.links if not link.asin]
        without_price = [link.asin for link in row.links if link.asin and link.asin not in prices]
        if unresolved or without_price:
            skipped.append(
                SkippedRow(
                    row=row.row,
                    asins_without_price=without_price,
                    unresolved_urls=unresolved,
                )
            )
            continue
        value = PRICE_SEPARATOR.join(formatter(prices[link.asin]) for link in row.links)
        if value == row.current:
            continue
        updates.append(
            {"range": rowcol_to_a1(row.row, price_column), "values": [[value]]}
        )
    return updates, skipped


def _at(values: Sequence[str], index: int) -> str:
    return str(values[index]).strip() if index < len(values) else ""


def urls_to_resolve(rows: Sequence[RivalRow]) -> list[str]:
    urls = [link.url for row in rows for link in row.links if link.needs_resolving]
    return list(dict.fromkeys(urls))


def apply_resolved(rows: Sequence[RivalRow], resolved: dict[str, str]) -> list[RivalRow]:
    return [
        RivalRow(
            row=row.row,
            links=[_with_resolved(link, resolved) for link in row.links],
            current=row.current,
        )
        for row in rows
    ]


def asins_to_price(rows: Sequence[RivalRow]) -> list[str]:
    asins = [link.asin for row in rows for link in row.links if link.asin]
    return list(dict.fromkeys(asins))


def _with_resolved(link: RivalLink, resolved: dict[str, str]) -> RivalLink:
    asin = resolved.get(link.url, "")
    if link.asin or not asin:
        return link
    return RivalLink(url=link.url, asin=asin, needs_resolving=False)
