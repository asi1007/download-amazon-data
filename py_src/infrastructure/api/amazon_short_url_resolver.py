from __future__ import annotations

import time
from typing import Callable, Sequence

import requests

from py_src.usecases.rival_links import asin_in_url

# 既定の User-Agent だと amzn.asia が 503 を返す
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT_SECONDS: tuple[float, float] = (10.0, 30.0)
INTERVAL_SECONDS = 0.5
# 転送先に ASIN が無いときだけ次をたどる。Location のループで止まらなくならないよう上限を置く
MAX_HOPS = 3


class AmazonShortUrlResolver:
    def __init__(
        self,
        session: requests.Session | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._session = session or requests.Session()
        self._sleep = sleep
        self._resolved: dict[str, str] = {}

    def resolve(self, urls: Sequence[str]) -> dict[str, str]:
        for url in dict.fromkeys(urls):
            if url in self._resolved:
                continue
            asin = self._fetch_asin(url)
            if asin:
                self._resolved[url] = asin
        return {url: self._resolved[url] for url in urls if url in self._resolved}

    def _fetch_asin(self, url: str) -> str:
        current = url
        for _ in range(MAX_HOPS):
            self._sleep(INTERVAL_SECONDS)
            response = self._get(current)
            if response is None:
                return ""
            # 転送を追わない。追うと商品ページ本体（1.6〜2.5MB）まで落ちてきて
            # 1本あたり2秒かかる。Location だけなら 0.15 秒で済む
            location = response.headers.get("Location", "")
            if not location:
                return asin_in_url(response.url)
            asin = asin_in_url(location)
            if asin:
                return asin
            current = location
        return ""

    def _get(self, url: str) -> requests.Response | None:
        try:
            response = self._session.get(
                url,
                headers={"User-Agent": BROWSER_USER_AGENT},
                allow_redirects=False,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except requests.exceptions.RequestException:
            return None
        return None if response.status_code >= 400 else response
