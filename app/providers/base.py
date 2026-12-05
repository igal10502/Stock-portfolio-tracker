"""Provider interfaces. The app talks only to these, so a paid data source can
replace yfinance by adding one class (see README, "Upgrade path").

Phase 1 needs security search and lookup; price, dividend and FX providers are
added in the phases that use them.
"""

from dataclasses import dataclass
from typing import Protocol


class ProviderError(Exception):
    """The data source failed (network down, throttled, changed format)."""


@dataclass(frozen=True)
class SearchResult:
    symbol: str
    name: str
    exchange: str
    country: str
    currency: str  # best guess from the suffix; confirmed when the security is saved
    quote_type: str


@dataclass(frozen=True)
class SecurityInfo:
    symbol: str
    name: str
    exchange: str
    country: str
    currency: str  # ISO, e.g. ILS (never ILA)
    quote_unit: int
    timezone: str
    sector: str | None = None
    isin: str | None = None


class SecurityProvider(Protocol):
    def search(self, query: str, limit: int = 8) -> list[SearchResult]:
        """Listings matching a company name, ticker or ISIN, across exchanges."""
        ...

    def security_info(self, symbol: str) -> SecurityInfo | None:
        """Details of one listing, or None if the symbol does not exist."""
        ...
