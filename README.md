# Stock Portfolio & Dividend Tracker

![CI](https://github.com/igal10502/Stock-portfolio-tracker/actions/workflows/ci.yml/badge.svg)

A personal web app that tracks every stock you own on exchanges worldwide (New York,
Tel Aviv, London, Frankfurt, Tokyo and more): what you paid and, from the next phases,
what it is worth now in its own currency and in NIS (₪), plus the dividends it pays.
It runs on your laptop and uses only free data (Yahoo Finance via `yfinance`, and the
Bank of Israel for purchase-day exchange rates).

## Status: Phase 1 of 4 (Foundations)

| Phase | Contents | State |
|---|---|---|
| 1 · Foundations | Tables, purchase form with accounts, stock search, broker CSV import, holdings list, Docker, CI | **done** |
| 2 · Live prices | Batched quotes while each exchange is open, live rates to NIS, Bank of Israel purchase-day rates, NIS totals, nightly snapshot | next |
| 3 · Dividends | Dividend data, total and period returns, net-of-tax income, dividend calendar | |
| 4 · Backups + hardening | Nightly backups, CSV export, sales (FIFO), stock detail page, splits | |

What works now:

- **Stock search** across exchanges: type a name, ticker or ISIN, then pick the listing
  (e.g. Teva on Tel Aviv vs. NYSE). The Yahoo suffix (`TEVA.TA`) and currency are filled in.
- **Add, edit and delete purchases.** Each purchase is a lot in an account (IBI, Interactive
  Brokers…), and buying the same stock twice makes two lots.
- **Broker CSV import** into a chosen account, matched by ISIN or symbol. A preview lets
  you fix unmatched symbols, and rows that look already imported are left unticked.
- **Holdings** per stock: shares, average cost and cost basis (fees included), filterable
  by account. Costs are totalled per currency, since different currencies are never added.

## Run it

With Python 3.12:

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. The database is created at `data/portfolio.db` on first run.

Or with Docker: `docker compose up --build`. The database is kept in `./data`.

Settings go in `.env` (copy `.env.example`). Nothing in v1 needs an API key.

## Tests and lint

```bash
pytest -q
ruff check . && ruff format --check .
```

GitHub Actions runs both on every push. The tests never call Yahoo: they use an
offline fake provider (`tests/conftest.py`).

## Layout

```
app/
  main.py              FastAPI app; creates tables on startup
  db.py                engine, session, exact-decimal column type
  models.py            securities, lots, sales
  calculations.py      all money math (Decimal, unit-tested)
  portfolio.py         lots -> holdings
  exchanges.py         Yahoo suffixes, agorot/pence quote units
  securities.py        find-or-create a security from the provider
  parsing.py           lenient number/date parsing
  providers/           data-source interface + yfinance implementation
  importers/           broker CSV parsing and matching
  routes/              dashboard, purchases, import
  templates/, static/  Jinja2 + HTMX pages
tests/
```

## Notes

- **Money is never a float.** Prices, shares and fees are stored as exact decimal text
  and computed with `Decimal`.
- **Prices are stored in the stock's currency**, in main units: enter Tel Aviv prices in
  shekels (not agorot) and London prices in pounds (not pence). Yahoo quotes those
  markets in minor units, and `securities.quote_unit` (100) records that for when live
  prices arrive.
- **CSV columns** are recognised by name. To support another broker's export, add its
  header names to `COLUMN_ALIASES` in `app/importers/broker_csv.py`. Dates are read
  day-first (DD/MM/YYYY) or ISO. US month-first dates are rejected as ambiguous.
- **Upgrade path:** the app talks to data sources only through `app/providers/base.py`,
  so a paid provider (EODHD, Twelve Data) is one new class.
