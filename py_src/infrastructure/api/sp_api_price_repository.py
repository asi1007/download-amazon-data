from __future__ import annotations
import time

from py_src.infrastructure.api.sp_api_authenticator import SpApiAuthenticator, SP_API_BASE

MARKETPLACE_JP = "A1VC38T7YXB528"
# ASIN が存在しない・その市場に無いときの応答。価格が取れないだけなので次へ進む。
# 認可切れ（401/403）やレート超過はここに含めない — 静かに古い値を残さないため
NO_SUCH_ITEM_STATUS = (400, 404)
# itemOffers の batch は 1 リクエストに 20 件まで。実測で 0.1 req/sec（10秒に1回）で、
# 詰めて投げると 429 のリトライ待ちになりかえって遅くなる
OFFERS_BATCH_SIZE = 20
OFFERS_BATCH_INTERVAL_SECONDS = 10


class SpApiBatchItemError(RuntimeError):
    pass


class SpApiPriceRepository:
    def __init__(self, authenticator: SpApiAuthenticator) -> None:
        self._auth = authenticator

    def get_buy_box_prices(self, asins: list[str]) -> dict[str, float]:
        prices: dict[str, float] = {}
        unique = list(dict.fromkeys(asins))
        for start in range(0, len(unique), OFFERS_BATCH_SIZE):
            if start > 0:
                time.sleep(OFFERS_BATCH_INTERVAL_SECONDS)
            batch = unique[start:start + OFFERS_BATCH_SIZE]
            response = self._auth.request(
                "POST",
                f"{SP_API_BASE}/batches/products/pricing/v0/itemOffers",
                json={"requests": [_offers_request(asin) for asin in batch]},
            )
            prices.update(self._parse_batch(response.json().get("responses", [])))
        return prices

    def _parse_batch(self, responses: list[dict]) -> dict[str, float]:
        prices: dict[str, float] = {}
        for item in responses:
            # ASIN は payload ではなくリクエストの写しから引く。個別レスポンスが
            # 失敗すると payload が空になり、並び順に頼ると価格が別の商品へずれる
            asin = item.get("request", {}).get("Asin", "")
            status = item.get("status", {}).get("statusCode")
            if status in NO_SUCH_ITEM_STATUS:
                continue
            if status != 200:
                raise SpApiBatchItemError(f"{asin} の価格取得が {status} で返りました")
            amount = self._parse_offer_price(item.get("body", {}).get("payload", {}))
            if amount is not None:
                prices[asin] = amount
        return prices

    @staticmethod
    def _parse_offer_price(payload: dict) -> float | None:
        summary = payload.get("Summary", {})
        # カートが付いていない商品は最安値で代える。表示価格に合わせるので
        # ListingPrice を使う（LandedPrice はポイント分を引いた額）
        offers = summary.get("BuyBoxPrices") or summary.get("LowestPrices") or []
        if not offers:
            return None
        amount = float(offers[0].get("ListingPrice", {}).get("Amount", 0))
        return amount if amount > 0 else None

    def get_competitive_prices(self, asins: list[str]) -> dict[str, float]:
        prices: dict[str, float] = {}
        for i in range(0, len(asins), 20):
            if i > 0:
                time.sleep(3)
            batch = asins[i:i + 20]
            url = (
                f"{SP_API_BASE}/products/pricing/v0/price"
                f"?MarketplaceId={MARKETPLACE_JP}"
                f"&ItemType=Asin"
                f"&Asins={','.join(batch)}"
            )
            response = self._auth.request("GET", url)
            batch_prices = self._parse_prices(response.json().get("payload", []))
            prices.update(batch_prices)
        return prices

    @staticmethod
    def _parse_prices(payload: list[dict]) -> dict[str, float]:
        prices: dict[str, float] = {}
        for item in payload:
            if item.get("status") != "Success":
                continue
            asin = item.get("ASIN", "")
            offers = item.get("Product", {}).get("Offers", [])
            if offers:
                listing_price = offers[0].get("BuyingPrice", {}).get("ListingPrice", {})
                amount = float(listing_price.get("Amount", 0))
                if amount > 0:
                    prices[asin] = amount
        return prices


def _offers_request(asin: str) -> dict:
    return {
        "uri": f"/products/pricing/v0/items/{asin}/offers",
        "method": "GET",
        "MarketplaceId": MARKETPLACE_JP,
        "ItemCondition": "New",
    }
