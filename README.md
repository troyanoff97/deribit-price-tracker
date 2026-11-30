# Deribit Price Tracker

Сервис раз в минуту сохраняет индексные цены BTC/USD и ETH/USD с Deribit в PostgreSQL. FastAPI отдаёт последнюю запись, полную историю и историю за выбранный день UTC.

## Быстрый запуск

Нужен Docker с Docker Compose. Для загрузки цен нужен исходящий HTTPS-доступ к `www.deribit.com`. API-ключи Deribit не требуются.

```bash
docker compose up --build -d
docker compose logs -f app
```

После первого успешного минутного опроса в логах появится `Saved prices for btc_usd, eth_usd`. Откройте [Swagger UI](http://localhost:8000/docs) или выполните запросы ниже. Для остановки используйте `docker compose down`. История хранится в постоянном томе PostgreSQL.

| Переменная | Назначение |
| --- | --- |
| `APP_PORT` | Локальный порт API, по умолчанию `8000` |
| `DERIBIT_BASE_URL` | Адрес Deribit, по умолчанию `https://www.deribit.com`. Можно указать совместимый тестовый сервер |
| `DATABASE_URL` | DSN внутри контейнера приложения. Compose задаёт DSN для локальной базы автоматически |

Compose предназначен для локальной проверки. API публикуется на loopback хоста, PostgreSQL доступен внутри сети Compose. Пароль в Compose относится к локальной базе.

## API

Во всех запросах обязателен `ticker`: `btc_usd` или `eth_usd`.

```bash
curl 'http://localhost:8000/prices?ticker=btc_usd'
curl 'http://localhost:8000/prices/latest?ticker=eth_usd'
curl "http://localhost:8000/prices/by-date?ticker=btc_usd&date=$(date -u +%F)"
```

Одна запись выглядит так:

```json
{"ticker":"btc_usd","price":"67123.45","timestamp":1735689600}
```

- `/prices` возвращает всю историю, начиная с новых наблюдений.
- `/prices/latest` возвращает один объект или `404`, если записей для тикера пока нет.
- `/prices/by-date` возвращает список за указанный календарный день UTC. Полночь выбранного дня включена, полночь следующего дня исключена.
- Списки без данных возвращаются как `[]`. Недопустимые или отсутствующие параметры дают `422`.

## Демо в Swagger UI

Оба снимка показывают один сценарий: запрос `GET /prices/latest` с `ticker=btc_usd` и ответ `200 OK` из локального сервиса, который собрал цены с официального Deribit testnet.

![Swagger UI на десктопе. Запрос последней цены BTC/USD и ответ 200 с ценой и временем наблюдения.](docs/images/swagger-desktop.png)

<details>
<summary>Тот же запрос на мобильном экране</summary>

![Swagger UI на мобильном экране. Запрос последней цены BTC/USD и ответ 200.](docs/images/swagger-mobile.png)

</details>

Чтобы повторить демо с отдельной базой и портом:

```bash
DERIBIT_BASE_URL=https://test.deribit.com APP_PORT=8010 docker compose -p deribit-testnet up --build -d
curl 'http://localhost:8010/prices/latest?ticker=btc_usd'
```

После первого успешного опроса откройте [Swagger UI демо](http://localhost:8010/docs). Остановить демо можно командой `docker compose -p deribit-testnet down`.

## Design decisions

- **Границы компонентов.** `DeribitClient` отвечает за HTTP и разбор ответа. `PriceRepository` выполняет запросы к PostgreSQL. Задача Celery связывает эти два компонента, а FastAPI использует репозиторий только для чтения. Обе точки входа создаются через фабрики. FastAPI открывает и закрывает пул через lifespan.
- **Цена.** Из публичного метода Deribit сохраняется `result.index_price`. JSON разбирается в `Decimal`, PostgreSQL хранит цену как `NUMERIC`, API отдаёт десятичную строку. Так цена сохраняется без округления двоичным `float`.
- **Время и идемпотентность.** Поле `timestamp` — начало минуты UTC по часам приложения в момент начала опроса, в секундах Unix. Составной первичный ключ `(ticker, timestamp)` позволяет повторить запись в той же минуте через `ON CONFLICT DO NOTHING`. Этот индекс также обслуживает фильтр по тикеру и времени.
- **Сбои.** Два HTTP-запроса выполняются параллельно с отдельными таймаутами. При частичном сбое успешная цена сохраняется, ошибка пишется в лог с тикером. При полном сбое задача завершается ошибкой. Следующий запуск наступает по расписанию. Во время недоступности биржи в истории возможны пропуски.
- **Два контейнера.** PostgreSQL хранит историю и очередь Celery через SQLAlchemy-транспорт Kombu. Контейнер приложения запускает FastAPI и один Celery worker со встроенным Beat. Такая схема рассчитана на один экземпляр приложения с двумя запросами в минуту. Для нескольких воркеров нужен отдельный Beat и брокер, рассчитанный на такую топологию.
- **История.** Эндпоинт полной истории возвращает все записи согласно заданию. При длительной эксплуатации объём ответа будет расти.

## Проверки

Для запуска тестов нужен Python 3.12+.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
ruff check .
ruff format --check .
pytest -q
```

Для интеграционного теста задайте `TEST_DATABASE_URL` в виде `postgresql+psycopg://user:password@localhost:5432/prices_test` и повторите `pytest -q`. Используйте отдельную тестовую базу: тест применяет миграцию и очищает таблицу `prices`. GitHub Actions запускает все тесты с временным PostgreSQL.

Диагностика запуска: `docker compose ps` показывает состояние двух контейнеров, `docker compose logs app` — миграцию, запуски Celery и ошибки Deribit.

Beat открывает новое соединение с брокером при каждой публикации, чтобы после восстановления PostgreSQL следующий опрос мог пройти без перезапуска приложения. Пропущенные во время сбоя минуты остаются пропусками в истории.
