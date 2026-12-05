import os

# Must be set before the app is imported: every test runs on an in-memory database.
os.environ["DATABASE_URL"] = "sqlite://"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.providers.base import ProviderError, SearchResult, SecurityInfo  # noqa: E402
from app.providers.yfinance_data import get_provider  # noqa: E402

KNOWN = {
    "AAPL": SecurityInfo(
        "AAPL",
        "Apple Inc.",
        "NasdaqGS",
        "United States",
        "USD",
        1,
        "America/New_York",
        "Technology",
    ),
    "TEVA": SecurityInfo(
        "TEVA", "Teva Pharmaceutical", "NYSE", "Israel", "USD", 1, "America/New_York", "Healthcare"
    ),
    "TEVA.TA": SecurityInfo(
        "TEVA.TA",
        "Teva Pharmaceutical",
        "Tel Aviv",
        "Israel",
        "ILS",
        100,
        "Asia/Jerusalem",
        "Healthcare",
    ),
    "HSBA.L": SecurityInfo(
        "HSBA.L",
        "HSBC Holdings",
        "LSE",
        "United Kingdom",
        "GBP",
        100,
        "Europe/London",
        "Financial Services",
    ),
}
ISINS = {"US0378331005": ["AAPL"], "IL0006290147": ["TEVA", "TEVA.TA"]}


class FakeProvider:
    """Offline stand-in for Yahoo: knows a handful of listings."""

    def __init__(self):
        self.down = False
        self.info_calls = 0

    def search(self, query, limit=8):
        if self.down:
            raise ProviderError("down")
        q = query.strip().upper()
        symbols = ISINS.get(q) or [s for s, i in KNOWN.items() if q in s or q in i.name.upper()]
        return [
            SearchResult(
                s, KNOWN[s].name, KNOWN[s].exchange, KNOWN[s].country, KNOWN[s].currency, "Equity"
            )
            for s in symbols[:limit]
        ]

    def security_info(self, symbol):
        if self.down:
            raise ProviderError("down")
        self.info_calls += 1
        return KNOWN.get(symbol.strip().upper())


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def session():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def provider():
    fake = FakeProvider()
    app.dependency_overrides[get_provider] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(provider):
    with TestClient(app) as c:
        yield c
