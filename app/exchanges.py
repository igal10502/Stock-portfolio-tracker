"""Yahoo exchange suffixes and quote-currency quirks.

Used to label search results (Yahoo's search returns no currency) and as a fallback
when a quote lacks exchange details. The authoritative currency comes from the quote.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Listing:
    exchange: str
    country: str
    currency: str  # ISO code of the stock's currency
    timezone: str


# Suffix ("" = no suffix, i.e. a US listing) -> exchange details.
LISTINGS: dict[str, Listing] = {
    "": Listing("NYSE / Nasdaq", "United States", "USD", "America/New_York"),
    ".TA": Listing("Tel Aviv", "Israel", "ILS", "Asia/Jerusalem"),
    ".L": Listing("London", "United Kingdom", "GBP", "Europe/London"),
    ".IL": Listing("London IOB", "United Kingdom", "USD", "Europe/London"),
    ".DE": Listing("Xetra", "Germany", "EUR", "Europe/Berlin"),
    ".F": Listing("Frankfurt", "Germany", "EUR", "Europe/Berlin"),
    ".PA": Listing("Paris", "France", "EUR", "Europe/Paris"),
    ".AS": Listing("Amsterdam", "Netherlands", "EUR", "Europe/Amsterdam"),
    ".BR": Listing("Brussels", "Belgium", "EUR", "Europe/Brussels"),
    ".MI": Listing("Milan", "Italy", "EUR", "Europe/Rome"),
    ".MC": Listing("Madrid", "Spain", "EUR", "Europe/Madrid"),
    ".LS": Listing("Lisbon", "Portugal", "EUR", "Europe/Lisbon"),
    ".IR": Listing("Dublin", "Ireland", "EUR", "Europe/Dublin"),
    ".VI": Listing("Vienna", "Austria", "EUR", "Europe/Vienna"),
    ".HE": Listing("Helsinki", "Finland", "EUR", "Europe/Helsinki"),
    ".SW": Listing("SIX Swiss", "Switzerland", "CHF", "Europe/Zurich"),
    ".ST": Listing("Stockholm", "Sweden", "SEK", "Europe/Stockholm"),
    ".CO": Listing("Copenhagen", "Denmark", "DKK", "Europe/Copenhagen"),
    ".OL": Listing("Oslo", "Norway", "NOK", "Europe/Oslo"),
    ".T": Listing("Tokyo", "Japan", "JPY", "Asia/Tokyo"),
    ".HK": Listing("Hong Kong", "Hong Kong", "HKD", "Asia/Hong_Kong"),
    ".SI": Listing("Singapore", "Singapore", "SGD", "Asia/Singapore"),
    ".KS": Listing("Korea", "South Korea", "KRW", "Asia/Seoul"),
    ".NS": Listing("NSE India", "India", "INR", "Asia/Kolkata"),
    ".BO": Listing("BSE India", "India", "INR", "Asia/Kolkata"),
    ".AX": Listing("ASX", "Australia", "AUD", "Australia/Sydney"),
    ".TO": Listing("Toronto", "Canada", "CAD", "America/Toronto"),
    ".V": Listing("TSX Venture", "Canada", "CAD", "America/Toronto"),
    ".SA": Listing("São Paulo", "Brazil", "BRL", "America/Sao_Paulo"),
    ".JO": Listing("Johannesburg", "South Africa", "ZAR", "Africa/Johannesburg"),
}

# Yahoo quotes some markets in minor units: Tel Aviv in agorot, London in pence.
MINOR_UNIT_CURRENCIES: dict[str, tuple[str, int]] = {
    "ILA": ("ILS", 100),
    "GBp": ("GBP", 100),
    "GBX": ("GBP", 100),
    "ZAc": ("ZAR", 100),
    "ZAC": ("ZAR", 100),
}


def suffix_of(symbol: str) -> str:
    """'TEVA.TA' -> '.TA'; 'AAPL' -> ''. Yahoo writes share classes with '-', e.g. BRK-B."""
    _, dot, suffix = symbol.rpartition(".")
    return f".{suffix.upper()}" if dot else ""


def listing_for(symbol: str) -> Listing | None:
    return LISTINGS.get(suffix_of(symbol))


def normalize_currency(code: str) -> tuple[str, int]:
    """Yahoo currency code -> (ISO currency, quote unit). 'ILA' -> ('ILS', 100)."""
    if code in MINOR_UNIT_CURRENCIES:
        return MINOR_UNIT_CURRENCIES[code]
    return code.upper(), 1
