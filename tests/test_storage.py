from decimal import Decimal
from os import environ

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from prices.domain import Price, Ticker
from prices.storage import PriceRepository, database_engine


@pytest.mark.integration
def test_prices_in_postgres(monkeypatch):
    if "TEST_DATABASE_URL" not in environ:
        pytest.skip("Set TEST_DATABASE_URL to a disposable PostgreSQL database")
    monkeypatch.setenv("DATABASE_URL", environ["TEST_DATABASE_URL"])
    command.upgrade(Config("alembic.ini"), "head")
    engine = database_engine()
    try:
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE TABLE prices"))
        repository = PriceRepository(engine)
        early = Price(Ticker.BTC_USD, Decimal("123.000000000000123"), 60)
        late = Price(Ticker.BTC_USD, Decimal("124.50"), 120)
        other = Price(Ticker.ETH_USD, Decimal("20"), 120)
        assert repository.latest(Ticker.BTC_USD) is None
        repository.save([early, late, other])
        repository.save([Price(Ticker.BTC_USD, Decimal("999"), 120)])
        assert repository.history(Ticker.BTC_USD) == [late, early]
        assert repository.history(Ticker.BTC_USD, (60, 120)) == [early]
        assert repository.latest(Ticker.BTC_USD) == late
        assert repository.history(Ticker.ETH_USD) == [other]
    finally:
        engine.dispose()
