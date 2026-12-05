"""Клиент Wildberries API для комиссий и остатков WB."""

import time
from typing import Any

import requests

from app.modules.catalog.integrations.base import MarketplaceApiError

WB_MARKETPLACE_TYPE: str = "WB"
WB_MARKETPLACE_TYPES: tuple[str, str] = ("WB", "ВБ")
WB_COMMON_API_BASE_URL: str = "https://common-api.wildberries.ru"
WB_MARKETPLACE_API_BASE_URL: str = "https://marketplace-api.wildberries.ru"
WB_TARIFFS_COMMISSION_URL: str = f"{WB_COMMON_API_BASE_URL}/api/v1/tariffs/commission"
WB_STOCKS_CHUNK_SIZE: int = 1000
REQUEST_TIMEOUT: int = 10
MAX_ATTEMPTS: int = 3


class WildberriesMarketClient:
    """Отдельный клиент Wildberries API без регистрации в общем реестре."""

    def fetch_commission(self, api_key: str, locale: str = "ru") -> list[dict]:
        """Возвращает комиссии `report`; `api_key`, `locale`; `list[dict]`; `MarketplaceApiError`."""
        body = self._request("GET", WB_TARIFFS_COMMISSION_URL, api_key=api_key, params={"locale": locale or "ru"})
        report = body.get("report")
        if not isinstance(report, list):
            raise MarketplaceApiError("Wildberries вернул `report` не в виде списка.")
        return [item for item in report if isinstance(item, dict)]

    def fetch_stocks(self, chrt_ids: list[int], warehouse_id: int, api_key: str) -> dict[int, int]:
        """Возвращает остатки WB; `chrt_ids`, `warehouse_id`, `api_key`; `dict[int, int]`; `MarketplaceApiError`."""
        if not chrt_ids:
            return {}

        stocks_by_chrt_id: dict[int, int] = {}
        url = f"{WB_MARKETPLACE_API_BASE_URL}/api/v3/stocks/{warehouse_id}"
        for start in range(0, len(chrt_ids), WB_STOCKS_CHUNK_SIZE):
            chunk = chrt_ids[start:start + WB_STOCKS_CHUNK_SIZE]
            body = self._request("POST", url, api_key=api_key, payload={"chrtIds": chunk})
            stocks = body.get("stocks")
            if not isinstance(stocks, list):
                raise MarketplaceApiError("Wildberries вернул `stocks` не в виде списка.")

            for stock in stocks:
                if not isinstance(stock, dict):
                    continue
                chrt_id = _as_int(stock.get("chrtId"))
                if chrt_id is None:
                    continue
                amount = _as_int(stock.get("amount"))
                stocks_by_chrt_id[chrt_id] = amount if amount is not None and amount >= 0 else 0

        return stocks_by_chrt_id

    def _request(
        self,
        method: str,
        url: str,
        api_key: str,
        params: dict[str, Any] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict:
        """Выполняет запрос WB; `method`, `url`, `api_key`, `params`, `payload`; `dict`; `MarketplaceApiError`."""
        headers = {
            "Authorization": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        for attempt in range(MAX_ATTEMPTS):
            try:
                response = requests.request(
                    method,
                    url,
                    params=params,
                    json=payload,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                )
            except requests.RequestException as error:
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise MarketplaceApiError(f"Ошибка запроса к Wildberries: {error}") from error

            status_code = response.status_code
            if status_code == 429 or status_code >= 500:
                if attempt < MAX_ATTEMPTS - 1:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise MarketplaceApiError(f"Wildberries не ответил после {MAX_ATTEMPTS} попыток (HTTP {status_code}).")

            if status_code >= 400:
                raise MarketplaceApiError(f"Wildberries вернул ошибку HTTP {status_code}: {response.text[:200]}")

            try:
                body = response.json()
            except ValueError as error:
                raise MarketplaceApiError("Wildberries вернул некорректный JSON.") from error

            if not isinstance(body, dict):
                raise MarketplaceApiError("Wildberries вернул неожидаемый формат ответа.")
            return body

        raise MarketplaceApiError("Wildberries не ответил после нескольких попыток.")


def _as_int(value: object) -> int | None:
    """Приводит значение к `int`; `value: object`; возвращает `int | None`."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
