"""Клиент Яндекс Маркет API: расчёт тарифов для офферов."""

import time

import requests

from app.constants import YANDEX_MARKETPLACE_TYPE
from app.modules.catalog.integrations.base import MarketplaceApiError

YANDEX_API_BASE_URL: str = "https://api.partner.market.yandex.ru"
YANDEX_TARIFFS_URL: str = "https://api.partner.market.yandex.ru/v2/tariffs/calculate"
YANDEX_PAGE_SIZE: int = 200
YANDEX_CATEGORY_CHUNK_SIZE: int = 100
YANDEX_STOCKS_CHUNK_SIZE: int = 500
YANDEX_STOCK_AVAILABLE: str = "AVAILABLE"
REQUEST_TIMEOUT: int = 10
MAX_ATTEMPTS: int = 3


class YandexMarketClient:
    """Отдельный клиент Яндекс Маркет API без регистрации в общем реестре."""

    def fetch_tariffs(
        self,
        offers: list[dict],
        campaign_id: int,
        api_key: str,
        frequency: str = "DAILY",
        payment_delay_weeks: int = 0,
        currency: str = "RUR",
    ) -> list[dict]:
        """Рассчитывает тарифы Яндекс; `offers`, `campaign_id`, `api_key`, `frequency`, `payment_delay_weeks`, `currency`; `list[dict]`."""
        if not offers:
            return []

        # В parameters передаётся campaignId; sellingProgram вместе с ним запрещён.
        payload: dict = {
            "parameters": {
                "campaignId": campaign_id,
                "frequency": frequency,
                "paymentDelayWeeks": payment_delay_weeks,
            },
            "offers": offers,
        }

        body = self._post(payload=payload, api_key=api_key, url=YANDEX_TARIFFS_URL)

        if body.get("status") != "OK":
            raise MarketplaceApiError(
                f"Яндекс Маркет вернул статус {body.get('status')!r}, ожидался 'OK'."
            )

        result = body.get("result") or {}
        if not isinstance(result, dict):
            raise MarketplaceApiError("Яндекс Маркет вернул неожидаемый формат `result`.")

        result_offers = result.get("offers")
        if not isinstance(result_offers, list):
            raise MarketplaceApiError("Яндекс Маркет вернул `offers` не в виде списка.")

        return result_offers

    def fetch_categories(
        self,
        offer_ids: list[str],
        business_id: int,
        api_key: str,
    ) -> list[dict]:
        """Получает категории Яндекс; `offer_ids`, `business_id`, `api_key`; `list[dict]`."""
        if not offer_ids:
            return []

        url = f"{YANDEX_API_BASE_URL}/v2/businesses/{business_id}/offer-mappings"
        body = self._post(payload={"offerIds": offer_ids}, api_key=api_key, url=url)

        if body.get("status") != "OK":
            raise MarketplaceApiError(
                f"Яндекс Маркет вернул статус {body.get('status')!r}, ожидался 'OK'."
            )

        result = body.get("result") or {}
        if not isinstance(result, dict):
            raise MarketplaceApiError("Яндекс Маркет вернул неожиданный формат `result`.")

        offer_mappings = result.get("offerMappings")
        if not isinstance(offer_mappings, list):
            raise MarketplaceApiError("Яндекс Маркет вернул `offerMappings` не в виде списка.")

        return offer_mappings

    def fetch_stocks(
        self,
        offer_ids: list[str],
        campaign_id: int,
        api_key: str,
    ) -> dict[str, int]:
        """Возвращает доступные остатки Яндекс; `offer_ids`, `campaign_id`, `api_key`; `dict[str, int]`."""
        if not offer_ids:
            return {}

        stocks_by_offer: dict[str, int] = {}
        url = f"{YANDEX_API_BASE_URL}/v2/campaigns/{campaign_id}/offers/stocks"
        for start in range(0, len(offer_ids), YANDEX_STOCKS_CHUNK_SIZE):
            chunk = offer_ids[start:start + YANDEX_STOCKS_CHUNK_SIZE]
            body = self._post(payload={"offerIds": chunk}, api_key=api_key, url=url)
            if body.get("status") != "OK":
                raise MarketplaceApiError(
                    f"Яндекс Маркет вернул статус {body.get('status')!r}, ожидался 'OK'."
                )

            result = body.get("result") or {}
            if not isinstance(result, dict):
                raise MarketplaceApiError("Яндекс Маркет вернул неожидаемый формат `result`.")
            warehouses = result.get("warehouses")
            if not isinstance(warehouses, list):
                raise MarketplaceApiError("Яндекс Маркет вернул `warehouses` не в виде списка.")

            for warehouse in warehouses:
                if not isinstance(warehouse, dict):
                    continue
                offers = warehouse.get("offers")
                if not isinstance(offers, list):
                    continue
                for offer in offers:
                    if not isinstance(offer, dict):
                        continue
                    offer_key = str(offer.get("offerId") or "").strip()
                    if not offer_key:
                        continue
                    stocks_by_offer.setdefault(offer_key, 0)
                    stocks = offer.get("stocks")
                    if not isinstance(stocks, list):
                        continue
                    for stock in stocks:
                        if not isinstance(stock, dict):
                            continue
                        if stock.get("type") != YANDEX_STOCK_AVAILABLE:
                            continue
                        count = stock.get("count")
                        if count is None or isinstance(count, bool):
                            continue
                        try:
                            amount = int(count)
                        except (TypeError, ValueError):
                            continue
                        if amount >= 0:
                            stocks_by_offer[offer_key] += amount

        return stocks_by_offer

    def _post(
        self,
        payload: dict,
        api_key: str,
        url: str = YANDEX_TARIFFS_URL,
    ) -> dict:
        """Выполняет POST Яндекс; `payload`, `api_key`, `url`; `dict`; `MarketplaceApiError`."""
        headers: dict[str, str] = {
            "Api-Key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        for attempt in range(MAX_ATTEMPTS):
            try:
                response = requests.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                )
            except requests.RequestException as error:
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise MarketplaceApiError(
                    f"Ошибка запроса к Яндекс Маркету: {error}"
                ) from error

            status_code = response.status_code

            # Временные ошибки повторяем; 4xx (кроме 420/429) — нет.
            if status_code == 420 or status_code == 429 or status_code >= 500:
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise MarketplaceApiError(
                    f"Яндекс Маркет не ответил после {MAX_ATTEMPTS} попыток "
                    f"(HTTP {status_code})."
                )

            if status_code >= 400:
                raise MarketplaceApiError(
                    f"Яндекс Маркет вернул ошибку HTTP {status_code}: "
                    f"{response.text[:200]}"
                )

            try:
                body = response.json()
            except ValueError as error:
                raise MarketplaceApiError(
                    "Яндекс Маркет вернул некорректный JSON."
                ) from error

            if not isinstance(body, dict):
                raise MarketplaceApiError(
                    "Яндекс Маркет вернул неожидаемый формат ответа."
                )

            if body.get("status") == "ERROR":
                raise MarketplaceApiError(
                    f"Яндекс Маркет вернул status=ERROR: {body}"
                )

            return body

        # Недостижимо: цикл завершается return или raise.
        raise MarketplaceApiError("Яндекс Маркет не ответил после нескольких попыток.")
