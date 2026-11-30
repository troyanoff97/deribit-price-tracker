from os import environ

from sqlalchemy import (
    BigInteger,
    Column,
    MetaData,
    Numeric,
    String,
    Table,
    create_engine,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine, RowMapping
from sqlalchemy.sql import Select, select

from prices.domain import Price, Ticker


metadata = MetaData()
prices = Table(
    "prices",
    metadata,
    Column("ticker", String(7), primary_key=True),
    Column("timestamp", BigInteger, primary_key=True),
    Column("price", Numeric, nullable=False),
)


def database_url() -> str:
    return environ["DATABASE_URL"]


def database_engine() -> Engine:
    return create_engine(database_url(), pool_pre_ping=True)


class PriceRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def save(self, observations: list[Price]) -> None:
        if not observations:
            return
        rows = [
            {
                "ticker": item.ticker.value,
                "price": item.price,
                "timestamp": item.timestamp,
            }
            for item in observations
        ]
        statement = insert(prices).on_conflict_do_nothing(
            index_elements=[prices.c.ticker, prices.c.timestamp]
        )
        with self.engine.begin() as connection:
            connection.execute(statement, rows)

    def history(
        self, ticker: Ticker, bounds: tuple[int, int] | None = None
    ) -> list[Price]:
        query = self._by_ticker(ticker)
        if bounds is not None:
            start, end = bounds
            query = query.where(prices.c.timestamp >= start, prices.c.timestamp < end)
        with self.engine.connect() as connection:
            return [
                self._observation(row) for row in connection.execute(query).mappings()
            ]

    def latest(self, ticker: Ticker) -> Price | None:
        with self.engine.connect() as connection:
            row = (
                connection.execute(self._by_ticker(ticker).limit(1)).mappings().first()
            )
            return self._observation(row) if row is not None else None

    @staticmethod
    def _observation(row: RowMapping) -> Price:
        return Price(Ticker(row["ticker"]), row["price"], row["timestamp"])

    @staticmethod
    def _by_ticker(ticker: Ticker) -> Select:
        return (
            select(prices)
            .where(prices.c.ticker == ticker.value)
            .order_by(prices.c.timestamp.desc())
        )
