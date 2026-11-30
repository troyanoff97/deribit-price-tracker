import asyncio
import json
import logging
from decimal import Decimal

from aiohttp import ClientError, ClientSession, ClientTimeout

from prices.domain import Price, Ticker


class DeribitResponseError(ValueError):
    pass


class DeribitClient:
    def __init__(self, base_url: str):
        self.url = base_url.rstrip("/") + "/api/v2/public/get_index_price"

    async def collect(self, timestamp: int) -> list[Price]:
        logger = logging.getLogger(__name__)
        async with ClientSession(timeout=ClientTimeout(total=10)) as session:
            observations = await asyncio.gather(
                *(self._fetch(session, ticker, timestamp) for ticker in Ticker),
                return_exceptions=True,
            )
        prices = []
        for ticker, observation in zip(Ticker, observations, strict=True):
            if isinstance(observation, (ClientError, TimeoutError, ValueError)):
                logger.warning("Deribit request failed for %s: %r", ticker, observation)
            elif isinstance(observation, BaseException):
                raise observation
            else:
                prices.append(observation)
        return prices

    async def _fetch(
        self, session: ClientSession, ticker: Ticker, timestamp: int
    ) -> Price:
        async with session.get(
            self.url, params={"index_name": ticker.value}
        ) as response:
            response.raise_for_status()
            payload = await response.json(loads=self._load_json)
        return Price(ticker, self._parse_price(payload), timestamp)

    @staticmethod
    def _load_json(body: str) -> object:
        return json.loads(body, parse_float=Decimal)

    @staticmethod
    def _parse_price(payload: object) -> Decimal:
        if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
            raise DeribitResponseError("Invalid JSON-RPC response")
        if "error" in payload:
            error = payload["error"]
            code = error.get("code") if isinstance(error, dict) else None
            raise DeribitResponseError(f"JSON-RPC error (code {code})")
        result = payload.get("result")
        raw_price = result.get("index_price") if isinstance(result, dict) else None
        if type(raw_price) not in (int, Decimal):
            raise DeribitResponseError("Missing or invalid index_price")
        price = Decimal(raw_price)
        if not price.is_finite() or price <= 0:
            raise DeribitResponseError("Index price must be finite and positive")
        return price
