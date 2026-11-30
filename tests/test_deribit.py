import asyncio
from decimal import Decimal
from types import SimpleNamespace

from aiohttp import ClientResponseError
import pytest

from prices.deribit import DeribitClient, DeribitResponseError
from prices.domain import Price, Ticker


def test_keeps_price_exact():
    payload = DeribitClient._load_json(
        '{"jsonrpc":"2.0","result":{"index_price":123.1234567890123456789}}'
    )
    assert DeribitClient._parse_price(payload) == Decimal("123.1234567890123456789")


@pytest.mark.parametrize("value", [True, None, "123", -1, 0, Decimal("Infinity")])
def test_rejects_invalid_prices(value):
    with pytest.raises(DeribitResponseError):
        DeribitClient._parse_price({"jsonrpc": "2.0", "result": {"index_price": value}})


def test_rejects_json_rpc_error():
    with pytest.raises(DeribitResponseError, match="10001"):
        DeribitClient._parse_price({"jsonrpc": "2.0", "error": {"code": 10001}})


@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError(),
        DeribitResponseError("Invalid price"),
        ClientResponseError(SimpleNamespace(real_url="https://example.invalid"), ()),
    ],
)
def test_collect_keeps_other_ticker_on_failure(monkeypatch, failure):
    async def fetch(self, session, ticker, timestamp):
        if ticker == Ticker.BTC_USD:
            raise failure
        return Price(ticker, Decimal("2000.08"), timestamp)

    monkeypatch.setattr(DeribitClient, "_fetch", fetch)
    prices = asyncio.run(DeribitClient("https://example.invalid").collect(120))
    assert prices == [Price(Ticker.ETH_USD, Decimal("2000.08"), 120)]
