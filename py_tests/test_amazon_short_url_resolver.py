"""短縮URL（amzn.asia）はリダイレクトを追わないと ASIN が分からない。

リダイレクトを追従させると商品ページ本体（1.6〜2.5MB）まで落ちてきて
1本あたり2秒かかる。Location ヘッダだけ見れば 0.15 秒で済む。

Amazon 側が弾くこともあるので、解けなかった URL は結果に入れず、
呼び出し側が「その行は書き換えない」と判断できるようにする。
"""
from unittest.mock import Mock

import requests

from py_src.infrastructure.api.amazon_short_url_resolver import AmazonShortUrlResolver

SHORT_URL = "https://amzn.asia/d/hupLtQf"
PRODUCT_URL = "https://www.amazon.co.jp/dp/B0F6JQN5N2?_encoding=UTF8&psc=1"


def _redirect(location: str, status_code: int = 301) -> Mock:
    response = Mock()
    response.status_code = status_code
    response.headers = {"Location": location}
    response.url = SHORT_URL
    return response


def _page(url: str, status_code: int = 200) -> Mock:
    response = Mock()
    response.status_code = status_code
    response.headers = {}
    response.url = url
    return response


def _resolver(session: Mock) -> AmazonShortUrlResolver:
    return AmazonShortUrlResolver(session=session, sleep=lambda _: None)


class TestAmazonShortUrlResolver:
    def test_LocationヘッダのURLからASINを取る(self) -> None:
        session = Mock()
        session.get.return_value = _redirect(PRODUCT_URL)

        assert _resolver(session).resolve([SHORT_URL]) == {SHORT_URL: "B0F6JQN5N2"}

    def test_リダイレクトを追従させない(self) -> None:
        # 追従させると商品ページ本体まで落ちてきて1本2秒かかる
        session = Mock()
        session.get.return_value = _redirect(PRODUCT_URL)

        _resolver(session).resolve([SHORT_URL])

        assert session.get.call_args.kwargs["allow_redirects"] is False

    def test_ASINを含まない転送先はもう1段たどる(self) -> None:
        session = Mock()
        session.get.side_effect = [
            _redirect("https://www.amazon.co.jp/gp/aw/d/"),
            _redirect(PRODUCT_URL),
        ]

        assert _resolver(session).resolve([SHORT_URL]) == {SHORT_URL: "B0F6JQN5N2"}

    def test_たどり続けずに諦める(self) -> None:
        session = Mock()
        session.get.return_value = _redirect("https://www.amazon.co.jp/s?k=case")

        assert _resolver(session).resolve([SHORT_URL]) == {}
        assert session.get.call_count <= 3

    def test_転送されず返ってきたらそのURLから取る(self) -> None:
        session = Mock()
        session.get.return_value = _page(PRODUCT_URL)

        assert _resolver(session).resolve([SHORT_URL]) == {SHORT_URL: "B0F6JQN5N2"}

    def test_同じURLは1度しか取りに行かない(self) -> None:
        session = Mock()
        session.get.return_value = _redirect(PRODUCT_URL)
        resolver = _resolver(session)

        resolver.resolve([SHORT_URL, SHORT_URL])

        assert session.get.call_count == 1

    def test_エラー応答は返さない(self) -> None:
        session = Mock()
        session.get.return_value = _page(PRODUCT_URL, status_code=503)

        assert _resolver(session).resolve([SHORT_URL]) == {}

    def test_通信に失敗しても他のURLの解決は続ける(self) -> None:
        session = Mock()
        other = "https://amzn.asia/d/cGYw5Yo"
        session.get.side_effect = [
            requests.exceptions.ConnectionError(),
            _redirect("https://www.amazon.co.jp/dp/B0F6JFXV3V"),
        ]

        assert _resolver(session).resolve([SHORT_URL, other]) == {other: "B0F6JFXV3V"}
