from __future__ import annotations

import re
from dataclasses import dataclass

# ASIN は B0 で始まる10桁。クエリ文字列にも10桁の英数字は現れるので、
# パスの /dp/ /gp/product/ の直後だけを見る
ASIN_IN_PATH = re.compile(r"/(?:dp|gp/product|gp/aw/d)/(B0[A-Z0-9]{8})")
BARE_ASIN = re.compile(r"^(B0[A-Z0-9]{8})$")
SHORT_HOSTS = ("amzn.asia", "amzn.to")


def split_links(cell: str) -> list[str]:
    return [line.strip() for line in cell.splitlines() if line.strip()]


def asin_in_url(url: str) -> str:
    bare = BARE_ASIN.match(url.strip())
    if bare:
        return bare.group(1)
    found = ASIN_IN_PATH.search(url)
    return found.group(1) if found else ""


def is_short_url(url: str) -> bool:
    return any(host in url for host in SHORT_HOSTS)


@dataclass(frozen=True)
class RivalLink:
    url: str
    asin: str
    needs_resolving: bool

    @classmethod
    def of(cls, url: str) -> RivalLink:
        asin = asin_in_url(url)
        return cls(url=url, asin=asin, needs_resolving=not asin and is_short_url(url))
