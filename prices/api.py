from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from re import fullmatch
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, BeforeValidator

from prices.domain import Ticker
from prices.storage import PriceRepository, database_engine


class PriceResponse(BaseModel):
    ticker: Ticker
    price: Decimal
    timestamp: int


def validate_date_format(value: str) -> str:
    if fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError("Use a calendar date in YYYY-MM-DD format")
    return value


def get_repository(request: Request) -> PriceRepository:
    return request.app.state.repository


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = database_engine()
        app.state.repository = PriceRepository(engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Deribit Price Tracker", lifespan=lifespan)

    @app.get("/prices", response_model=list[PriceResponse])
    def history(
        ticker: Annotated[Ticker, Query()],
        repository: Annotated[PriceRepository, Depends(get_repository)],
    ):
        return repository.history(ticker)

    @app.get("/prices/latest", response_model=PriceResponse)
    def latest(
        ticker: Annotated[Ticker, Query()],
        repository: Annotated[PriceRepository, Depends(get_repository)],
    ):
        price = repository.latest(ticker)
        if price is None:
            raise HTTPException(
                status_code=404, detail="No prices stored for this ticker"
            )
        return price

    @app.get("/prices/by-date", response_model=list[PriceResponse])
    def by_date(
        ticker: Annotated[Ticker, Query()],
        date: Annotated[
            date,
            BeforeValidator(validate_date_format),
            Query(description="Calendar date in UTC (YYYY-MM-DD)"),
        ],
        repository: Annotated[PriceRepository, Depends(get_repository)],
    ):
        start = int(datetime(date.year, date.month, date.day, tzinfo=UTC).timestamp())
        return repository.history(ticker, (start, start + 86_400))

    return app
