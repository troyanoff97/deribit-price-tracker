from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from prices.api import create_app, get_repository
from prices.domain import Price, Ticker
from prices.storage import PriceRepository


@pytest.fixture
def api():
    repository = Mock(spec=PriceRepository)
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repository
    return TestClient(app), repository


@pytest.mark.parametrize("ticker", list(Ticker))
def test_history(api, ticker):
    client, repository = api
    repository.history.return_value = [Price(ticker, Decimal("123.456789012345"), 60)]
    response = client.get("/prices", params={"ticker": ticker.value})
    assert response.status_code == 200
    assert response.json() == [
        {"ticker": ticker.value, "price": "123.456789012345", "timestamp": 60}
    ]
    repository.history.assert_called_once_with(ticker)


def test_latest(api):
    client, repository = api
    repository.latest.return_value = Price(Ticker.ETH_USD, Decimal("321.99"), 120)
    response = client.get("/prices/latest", params={"ticker": "eth_usd"})
    assert response.status_code == 200
    assert response.json() == {"ticker": "eth_usd", "price": "321.99", "timestamp": 120}
    repository.latest.assert_called_once_with(Ticker.ETH_USD)


def test_by_date_uses_half_open_utc_day(api):
    client, repository = api
    repository.history.return_value = []
    response = client.get(
        "/prices/by-date", params={"ticker": "btc_usd", "date": "2024-02-29"}
    )
    assert response.status_code == 200
    assert response.json() == []
    start = int(datetime(2024, 2, 29, tzinfo=UTC).timestamp())
    end = int(datetime(2024, 3, 1, tzinfo=UTC).timestamp())
    repository.history.assert_called_once_with(Ticker.BTC_USD, (start, end))


def test_empty_history_and_latest(api):
    client, repository = api
    repository.history.return_value = []
    repository.latest.return_value = None
    assert client.get("/prices?ticker=btc_usd").json() == []
    assert client.get("/prices/latest?ticker=btc_usd").status_code == 404


@pytest.mark.parametrize("path", ["/prices", "/prices/latest", "/prices/by-date"])
@pytest.mark.parametrize("ticker", [None, "doge_usd"])
def test_ticker_validation(api, path, ticker):
    client, repository = api
    params = {"date": "2024-02-29"} if path.endswith("/by-date") else {}
    if ticker is not None:
        params["ticker"] = ticker
    assert client.get(path, params=params).status_code == 422
    assert not repository.mock_calls


@pytest.mark.parametrize("date", [None, "2023-02-29", "2024-02-29T00:00:00"])
def test_date_validation(api, date):
    client, repository = api
    params = {"ticker": "btc_usd"}
    if date is not None:
        params["date"] = date
    assert client.get("/prices/by-date", params=params).status_code == 422
    assert not repository.mock_calls
