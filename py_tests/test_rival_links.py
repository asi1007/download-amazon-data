"""ライバルURL セルから ASIN を取り出す。

1つのセルに複数の URL が改行で入る。短縮URL（amzn.asia）は
リダイレクトを追わないと ASIN が分からないので、ここでは判別だけする。
"""
from py_src.usecases.rival_links import (
    RivalLink,
    asin_in_url,
    is_short_url,
    split_links,
)


class TestSplitLinks:
    def test_改行で区切って1本ずつにする(self) -> None:
        cell = "https://amzn.asia/d/aaa\nhttps://amzn.asia/d/bbb"

        assert split_links(cell) == ["https://amzn.asia/d/aaa", "https://amzn.asia/d/bbb"]

    def test_空行と前後の空白を落とす(self) -> None:
        cell = "  https://amzn.asia/d/aaa  \n\n\nhttps://amzn.asia/d/bbb\n"

        assert split_links(cell) == ["https://amzn.asia/d/aaa", "https://amzn.asia/d/bbb"]

    def test_空セルは空のリスト(self) -> None:
        assert split_links("") == []
        assert split_links("   \n  ") == []


class TestAsinInUrl:
    def test_dp形式から取る(self) -> None:
        assert asin_in_url("https://www.amazon.co.jp/dp/B0H4G3FZWZ") == "B0H4G3FZWZ"

    def test_商品名入りのdp形式から取る(self) -> None:
        url = "https://www.amazon.co.jp/%E9%80%8F%E6%98%8E/dp/B091CZF4C1/ref=sr_1_1?dib=xxx&th=1"

        assert asin_in_url(url) == "B091CZF4C1"

    def test_gp_product形式から取る(self) -> None:
        assert asin_in_url("https://www.amazon.co.jp/gp/product/B016TB4XC4") == "B016TB4XC4"

    def test_ASINが直に書かれた行も受ける(self) -> None:
        assert asin_in_url("B0FRXLMVSH") == "B0FRXLMVSH"

    def test_短縮URLからは取れない(self) -> None:
        assert asin_in_url("https://amzn.asia/d/hupLtQf") == ""

    def test_ASINを含まないURLからは取れない(self) -> None:
        assert asin_in_url("https://www.amazon.co.jp/s?k=%E3%82%B1%E3%83%BC%E3%82%B9") == ""

    def test_ASINに見える語を誤って拾わない(self) -> None:
        # クエリ文字列の10文字英数字は ASIN ではない
        assert asin_in_url("https://www.amazon.co.jp/s?crid=2Z4AUKC0DE") == ""


class TestIsShortUrl:
    def test_amzn_asiaは短縮URL(self) -> None:
        assert is_short_url("https://amzn.asia/d/hupLtQf") is True

    def test_amzn_toも短縮URL(self) -> None:
        assert is_short_url("https://amzn.to/3xyzabc") is True

    def test_通常のURLは短縮URLではない(self) -> None:
        assert is_short_url("https://www.amazon.co.jp/dp/B0H4G3FZWZ") is False


class TestRivalLink:
    def test_ASINが分かるリンクは解決済み(self) -> None:
        link = RivalLink.of("https://www.amazon.co.jp/dp/B0H4G3FZWZ")

        assert link.asin == "B0H4G3FZWZ"
        assert link.needs_resolving is False

    def test_短縮URLは解決が要る(self) -> None:
        link = RivalLink.of("https://amzn.asia/d/hupLtQf")

        assert link.asin == ""
        assert link.needs_resolving is True

    def test_ASINを含まないURLは解決しても無駄なので対象外(self) -> None:
        link = RivalLink.of("https://www.amazon.co.jp/s?k=case")

        assert link.asin == ""
        assert link.needs_resolving is False
