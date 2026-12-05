"""Broker CSV import: parse an export into purchase rows, then match each row to a listing.

Brokers name their columns differently, so headers are matched against the aliases
below (case, spaces and punctuation ignored). Add an alias here to support a new
broker's export. Nothing is saved by this module: the rows go to a preview first.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.exchanges import listing_for
from app.models import Security
from app.parsing import parse_date, parse_decimal
from app.providers.base import ProviderError, SecurityInfo, SecurityProvider
from app.securities import find_by_isin, to_info

# Field -> header aliases, in order of preference (e.g. trade date before settle date).
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "symbol": ("symbol", "ticker", "tickersymbol", "stocksymbol"),
    "isin": ("isin", "isincode"),
    "name": ("name", "description", "securityname", "security", "companyname"),
    "shares": ("shares", "quantity", "qty", "units", "numberofshares"),
    "price": (
        "price",
        "tradeprice",
        "tprice",
        "pricepershare",
        "unitprice",
        "buyprice",
        "purchaseprice",
    ),
    "date": ("tradedate", "date", "purchasedate", "boughton", "datetime", "settledate"),
    "fee": ("fee", "fees", "commission", "commissions", "ibcommission", "commfee", "brokerfee"),
    "currency": ("currency", "ccy"),
}
REQUIRED_FIELDS = ("shares", "price", "date")

ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")


class CsvFormatError(ValueError):
    """The file is not a CSV we can read (wrong encoding, missing columns)."""


@dataclass
class ImportRow:
    line: int
    symbol: str = ""
    isin: str = ""
    name: str = ""
    shares: Decimal | None = None
    price: Decimal | None = None
    bought_on: date | None = None
    fee: Decimal = Decimal(0)
    currency: str = ""
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    match: SecurityInfo | None = None
    duplicate: bool = False  # matches a purchase already saved in the account

    @property
    def ready(self) -> bool:
        return not self.errors and self.match is not None


def _key(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1255"):  # cp1255: Hebrew Windows exports
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise CsvFormatError("Could not read the file: save it as UTF-8 CSV and try again.")


def _map_columns(headers: list[str]) -> dict[str, int]:
    keys = [_key(h) for h in headers]
    columns = {}
    for name, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in keys:
                columns[name] = keys.index(alias)
                break
    return columns


def parse_broker_csv(data: bytes) -> list[ImportRow]:
    text = _decode(data)
    if not text.strip():
        raise CsvFormatError("The file is empty.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)

    headers = next(reader, [])
    columns = _map_columns(headers)
    missing = [f for f in REQUIRED_FIELDS if f not in columns]
    if "symbol" not in columns and "isin" not in columns:
        missing.append("symbol or ISIN")
    if missing:
        found = ", ".join(h for h in headers if h.strip()) or "none"
        raise CsvFormatError(f"Missing column(s): {', '.join(missing)}. Columns found: {found}.")

    rows = []
    for line_no, cells in enumerate(reader, start=2):

        def cell(name: str, cells=cells) -> str:
            idx = columns.get(name)
            return cells[idx].strip() if idx is not None and idx < len(cells) else ""

        if not any(cell(name) for name in columns):
            continue  # blank or separator line
        row = ImportRow(
            line=line_no,
            symbol=cell("symbol").upper(),
            isin=cell("isin").upper(),
            name=cell("name"),
            currency=cell("currency").upper(),
        )
        if not row.symbol and not row.isin:
            row.errors.append("No symbol or ISIN.")
        if row.isin and not ISIN_RE.match(row.isin):
            row.warnings.append(f"'{row.isin}' does not look like an ISIN.")
            row.isin = ""
        _parse_numbers(row, cell)
        rows.append(row)

    if not rows:
        raise CsvFormatError("The file has a header row but no purchases.")
    return rows


def _parse_numbers(row: ImportRow, cell) -> None:
    try:
        row.shares = parse_decimal(cell("shares"))
        if row.shares <= 0:
            row.errors.append("Shares must be positive (sales are recorded on the stock's page).")
    except ValueError as exc:
        row.errors.append(f"Shares: {exc}.")
    try:
        row.price = parse_decimal(cell("price"))
        if row.price <= 0:
            row.errors.append("Price must be positive.")
    except ValueError as exc:
        row.errors.append(f"Price: {exc}.")
    try:
        row.bought_on = parse_date(cell("date"))
        if row.bought_on > date.today():
            row.errors.append("Date is in the future.")
    except ValueError as exc:
        row.errors.append(f"Date: {exc}.")
    if cell("fee"):
        try:
            row.fee = abs(parse_decimal(cell("fee")))  # some brokers report fees as negative
        except ValueError as exc:
            row.errors.append(f"Fee: {exc}.")


def _pick_listing(candidates: list[str], isin: str, currency: str) -> str:
    """Among listings for one ISIN, prefer the CSV's currency, then the ISIN's country.

    Teva's ISIN (IL...) finds both TEVA (NYSE, USD) and TEVA.TA: a USD trade means NYSE.
    """
    isin_country = {"IL": "Israel", "US": "United States", "GB": "United Kingdom"}.get(isin[:2])

    def score(symbol: str) -> int:
        listing = listing_for(symbol)
        if listing is None:
            return 0
        return 2 * (listing.currency == currency) + (listing.country == isin_country)

    return max(candidates, key=score)  # max keeps Yahoo's order among ties


def _lookup(row: ImportRow, session: Session, provider: SecurityProvider) -> SecurityInfo | None:
    if row.isin:
        stored = find_by_isin(session, row.isin)
        if stored:
            return to_info(stored)
        results = provider.search(row.isin)
        if results:
            symbol = _pick_listing([r.symbol for r in results], row.isin, row.currency)
            info = provider.security_info(symbol)
            if info:
                return info
    if row.symbol:
        stored = session.get(Security, row.symbol)
        if stored:
            return to_info(stored)
        return provider.security_info(row.symbol)
    return None


def match_rows(rows: list[ImportRow], session: Session, provider: SecurityProvider) -> None:
    """Set row.match for each row: by ISIN first, then symbol; stored securities first."""
    cache: dict[tuple[str, str, str], SecurityInfo | None] = {}
    failed: set[tuple[str, str, str]] = set()
    for row in rows:
        key = (row.isin, row.symbol, row.currency)
        if key not in cache:
            try:
                cache[key] = _lookup(row, session, provider)
            except ProviderError:
                cache[key] = None
                failed.add(key)
        row.match = cache[key]
        if key in failed:
            row.warnings.append("Stock lookup failed (network?). Type the symbol below.")
        elif row.match is None:
            row.warnings.append("No matching stock: type its Yahoo symbol, e.g. TEVA.TA.")
        elif row.currency and row.currency != row.match.currency:
            row.warnings.append(
                f"File says {row.currency} but {row.match.symbol} trades in "
                f"{row.match.currency}: check the listing."
            )
