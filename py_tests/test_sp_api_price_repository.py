from unittest.mock import Mock, patch

import pytest
import requests
from py_src.infrastructure.api.sp_api_authenticator import SpApiAuthenticator
from py_src.infrastructure.api.sp_api_price_repository import (
    SpApiBatchItemError,
    SpApiPriceRepository,
)


def _make_response(json_data: dict, status_code: int = 200) -> Mock:
    resp = Mock()
    resp.json.return_value = json_data
    resp.status_code = status_code
    resp.raise_for_status = Mock()
    return resp


def _create_auth(mock_session: Mock) -> SpApiAuthenticator:
    mock_session.post.return_value = _make_response({"access_token": "token"})
    return SpApiAuthenticator(
        client_id="id", client_secret="secret", refresh_token="refresh", session=mock_session,
    )


class TestSpApiPriceRepository:
    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_get_competitive_prices(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        auth = _create_auth(mock_session)
        auth.authenticate()
        mock_session.request.return_value = _make_response({
            "payload": [{
                "ASIN": "B00EXAMPLE", "status": "Success",
                "Product": {"Offers": [{"BuyingPrice": {"ListingPrice": {"Amount": 3000.0}}}]},
            }],
        })
        repo = SpApiPriceRepository(authenticator=auth)
        prices = repo.get_competitive_prices(["B00EXAMPLE"])
        assert prices == {"B00EXAMPLE": 3000.0}

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_skips_failed_asin(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        auth = _create_auth(mock_session)
        auth.authenticate()
        mock_session.request.return_value = _make_response({
            "payload": [{"ASIN": "B00EXAMPLE", "status": "ClientError"}],
        })
        repo = SpApiPriceRepository(authenticator=auth)
        prices = repo.get_competitive_prices(["B00EXAMPLE"])
        assert prices == {}

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_batches_over_20_asins(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        auth = _create_auth(mock_session)
        auth.authenticate()
        asins = [f"B00EXAMPL{i:02d}" for i in range(25)]
        batch1 = [{"ASIN": a, "status": "Success", "Product": {"Offers": [{"BuyingPrice": {"ListingPrice": {"Amount": 1000.0}}}]}} for a in asins[:20]]
        batch2 = [{"ASIN": a, "status": "Success", "Product": {"Offers": [{"BuyingPrice": {"ListingPrice": {"Amount": 2000.0}}}]}} for a in asins[20:]]
        mock_session.request.side_effect = [
            _make_response({"payload": batch1}),
            _make_response({"payload": batch2}),
        ]
        repo = SpApiPriceRepository(authenticator=auth)
        prices = repo.get_competitive_prices(asins)
        assert len(prices) == 25


# ライバル（他社出品）の価格は competitivePrice では空で返ることが多く、
# 実データ25件で確認したところ offers なら全件でカート価格が取れた。
# 1 ASIN ずつだと 76 件で 150 秒かかるため、20 件ずつの batch API を使う
def _offers_response(prices: dict[str, float | None]) -> Mock:
    return _make_response({
        "responses": [
            {
                "status": {"statusCode": 200 if amount is not None else 400},
                "request": {"Asin": asin},
                "body": {
                    "payload": {
                        "ASIN": asin,
                        "Summary": {"BuyBoxPrices": [{"ListingPrice": {"Amount": amount}}]},
                    }
                } if amount is not None else {},
            }
            for asin, amount in prices.items()
        ],
    })


def _repository(mock_session: Mock) -> SpApiPriceRepository:
    auth = _create_auth(mock_session)
    auth.authenticate()
    return SpApiPriceRepository(authenticator=auth)


class TestBuyBoxPrices:
    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_カート価格を返す(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        mock_session.request.return_value = _make_response({
            "responses": [{
                "status": {"statusCode": 200},
                "request": {"Asin": "B00EXAMPLE"},
                "body": {"payload": {"Summary": {"BuyBoxPrices": [
                    {"ListingPrice": {"Amount": 420.0}, "LandedPrice": {"Amount": 416.0}},
                ]}}},
            }],
        })

        # 表示価格に合わせる。LandedPrice はポイント分を引いた額で表示と食い違う
        assert _repository(mock_session).get_buy_box_prices(["B00EXAMPLE"]) == {
            "B00EXAMPLE": 420.0
        }

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_1リクエストに20件まで載せる(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        asins = [f"B00EXAMPL{i:02d}" for i in range(25)]
        mock_session.request.side_effect = [
            _offers_response({a: 100.0 for a in asins[:20]}),
            _offers_response({a: 200.0 for a in asins[20:]}),
        ]

        prices = _repository(mock_session).get_buy_box_prices(asins)

        assert len(prices) == 25
        assert mock_session.request.call_count == 2
        first_body = mock_session.request.call_args_list[0].kwargs["json"]
        assert len(first_body["requests"]) == 20
        assert first_body["requests"][0]["uri"] == "/products/pricing/v0/items/B00EXAMPL00/offers"

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_ASINはリクエストの写しから引く(self, mock_sleep: Mock) -> None:
        # 個別レスポンスが失敗すると payload が空になり ASIN が入らない。
        # 並び順に頼ると、1件失敗しただけで以降の価格が別の商品にずれる
        mock_session = Mock()
        mock_session.request.return_value = _offers_response(
            {"B00MISSING": None, "B00EXAMPLE": 500.0}
        )

        assert _repository(mock_session).get_buy_box_prices(["B00MISSING", "B00EXAMPLE"]) == {
            "B00EXAMPLE": 500.0
        }

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_カートが無ければ最安値を使う(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        mock_session.request.return_value = _make_response({
            "responses": [{
                "status": {"statusCode": 200},
                "request": {"Asin": "B00EXAMPLE"},
                "body": {"payload": {"Summary": {
                    "LowestPrices": [{"ListingPrice": {"Amount": 380.0}}]
                }}},
            }],
        })

        assert _repository(mock_session).get_buy_box_prices(["B00EXAMPLE"]) == {
            "B00EXAMPLE": 380.0
        }

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_出品が無いASINは返さない(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        mock_session.request.return_value = _make_response({
            "responses": [{
                "status": {"statusCode": 200},
                "request": {"Asin": "B00EXAMPLE"},
                "body": {"payload": {"Summary": {"TotalOfferCount": 0}}},
            }],
        })

        assert _repository(mock_session).get_buy_box_prices(["B00EXAMPLE"]) == {}

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_スロットリングされた個別レスポンスは握りつぶさない(self, mock_sleep: Mock) -> None:
        # 429 を「価格が取れなかった ASIN」として飛ばすと、待てば取れたはずの
        # 商品が黙って古い値のまま残る
        mock_session = Mock()
        mock_session.request.return_value = _make_response({
            "responses": [{
                "status": {"statusCode": 429},
                "request": {"Asin": "B00EXAMPLE"},
                "body": {},
            }],
        })

        with pytest.raises(SpApiBatchItemError):
            _repository(mock_session).get_buy_box_prices(["B00EXAMPLE"])

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_認可エラーは握りつぶさない(self, mock_sleep: Mock) -> None:
        mock_session = Mock()
        forbidden = _make_response({}, status_code=403)
        forbidden.raise_for_status.side_effect = requests.exceptions.HTTPError(
            response=forbidden
        )
        mock_session.request.return_value = forbidden

        with pytest.raises(requests.exceptions.HTTPError):
            _repository(mock_session).get_buy_box_prices(["B00EXAMPLE"])

    @patch("py_src.infrastructure.api.sp_api_price_repository.time.sleep")
    def test_バッチの間は待つ(self, mock_sleep: Mock) -> None:
        # 実測で 0.1 req/sec（10秒に1回）。詰めて投げると 429 のリトライ待ちで
        # かえって遅くなる
        mock_session = Mock()
        asins = [f"B00EXAMPL{i:02d}" for i in range(21)]
        mock_session.request.side_effect = [
            _offers_response({a: 100.0 for a in asins[:20]}),
            _offers_response({a: 200.0 for a in asins[20:]}),
        ]

        _repository(mock_session).get_buy_box_prices(asins)

        # time.sleep は authenticator も呼ぶ（毎リクエスト2秒）ので、
        # バッチ間の待ちが混ざっていることを見る
        assert any(call.args[0] >= 10 for call in mock_sleep.call_args_list)
