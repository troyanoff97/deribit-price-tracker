import asyncio
import logging
from os import environ
from time import time

from celery import Celery
from celery.beat import PersistentScheduler
from celery.schedules import crontab

from prices.deribit import DeribitClient
from prices.storage import PriceRepository, database_engine, database_url


class PriceScheduler(PersistentScheduler):
    @property
    def producer(self) -> None:
        # Let Celery acquire a fresh producer for each publish. A failed
        # PostgreSQL broker publish can leave Beat's cached producer disconnected.
        return None


def create_worker() -> Celery:
    app = Celery("deribit-prices", broker=f"sqla+{database_url()}")
    app.conf.update(
        timezone="UTC",
        broker_transport_options={"pool_pre_ping": True},
        broker_pool_limit=0,
        beat_scheduler=PriceScheduler,
        task_ignore_result=True,
        worker_enable_remote_control=False,
        beat_schedule={
            "collect-prices-every-minute": {
                "task": "prices.collect",
                "schedule": crontab(),
                "options": {"expires": 55},
            }
        },
    )
    client = DeribitClient(environ.get("DERIBIT_BASE_URL", "https://www.deribit.com"))
    engine = database_engine()
    repository = PriceRepository(engine)

    @app.task(name="prices.collect")
    def collect() -> None:
        timestamp = int(time()) // 60 * 60
        observations = asyncio.run(client.collect(timestamp))
        if not observations:
            raise RuntimeError("No index prices collected from Deribit")
        repository.save(observations)
        logging.getLogger(__name__).info(
            "Saved prices for %s at %s",
            ", ".join(price.ticker for price in observations),
            timestamp,
        )

    return app


if __name__ == "__main__":
    create_worker().worker_main(
        [
            "worker",
            "--beat",
            "--pool=solo",
            "--loglevel=INFO",
            "--schedule=/app/state/celerybeat-schedule",
        ]
    )
