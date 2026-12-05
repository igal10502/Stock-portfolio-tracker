"""Yahoo Finance via yfinance: unofficial, free, no key, covers exchanges worldwide."""

import logging

import yfinance as yf

from app.exchanges import listing_for, normalize_currency
from app.providers.base import ProviderError, SearchResult, SecurityInfo

# yfinance logs every 404 for an unknown symbol at ERROR level; we report it ourselves.
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

# Stocks and funds only: options and crypto are out of scope for v1.
SUPPORTED_QUOTE_TYPES = {"EQUITY", "ETF", "MUTUALFUND"}


class YFinanceProvider:
    def search(self, query: str, limit: int = 8) -> list[SearchResult]:
        query = query.strip()
        if not query:
            return []
        try:
            quotes = yf.Search(query, max_results=limit * 2, news_count=0).quotes
        except Exception as exc:  # yfinance raises many kinds; all mean "source failed"
            raise ProviderError(f"Search failed: {exc}") from exc

        results = []
        for q in quotes:
            symbol = q.get("symbol")
            if not symbol or q.get("quoteType") not in SUPPORTED_QUOTE_TYPES:
                continue
            listing = listing_for(symbol)
            results.append(
                SearchResult(
                    symbol=symbol,
                    name=q.get("longname") or q.get("shortname") or symbol,
                    exchange=q.get("exchDisp") or (listing.exchange if listing else ""),
                    country=listing.country if listing else "",
                    currency=listing.currency if listing else "?",
                    quote_type=q.get("typeDisp") or q.get("quoteType", ""),
                )
            )
        return results[:limit]

    def security_info(self, symbol: str) -> SecurityInfo | None:
        symbol = symbol.strip().upper()
        try:
            info = yf.Ticker(symbol).info
        except Exception as exc:
            raise ProviderError(f"Lookup of {symbol} failed: {exc}") from exc

        # An unknown symbol comes back as a near-empty dict without a currency.
        if not info or not info.get("currency"):
            return None
        if info.get("quoteType") not in SUPPORTED_QUOTE_TYPES:
            return None

        currency, quote_unit = normalize_currency(info["currency"])
        listing = listing_for(symbol)
        return SecurityInfo(
            symbol=symbol,
            name=info.get("longName") or info.get("shortName") or symbol,
            exchange=info.get("fullExchangeName")
            or (listing.exchange if listing else info.get("exchange", "")),
            country=info.get("country") or (listing.country if listing else ""),
            currency=currency,
            quote_unit=quote_unit,
            timezone=info.get("exchangeTimezoneName") or (listing.timezone if listing else "UTC"),
            sector=info.get("sector"),
        )


_provider = YFinanceProvider()


def get_provider() -> YFinanceProvider:
    """FastAPI dependency; tests override it with an offline fake."""
    return _provider
