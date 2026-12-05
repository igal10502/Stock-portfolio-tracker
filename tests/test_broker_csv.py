from datetime import date
from decimal import Decimal as D

import pytest

from app.importers.broker_csv import CsvFormatError, match_rows, parse_broker_csv
from app.models import Security
from app.parsing import parse_date, parse_decimal


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("12", "12"),
        ("1,234.50", "1234.50"),
        ("1234,5", "1234.5"),
        ("1,234", "1234"),
        (" 3 ", "3"),
        ("-1.25", "-1.25"),
        ("1\u00a0000", "1000"),
    ],
)
def test_parse_decimal(text, expected):
    assert parse_decimal(text) == D(expected)


@pytest.mark.parametrize("text", ["", "abc", "NaN", "Infinity"])
def test_parse_decimal_rejects_junk(text):
    with pytest.raises(ValueError):
        parse_decimal(text)


@pytest.mark.parametrize(
    "text",
    [
        "2024-03-04",
        "04/03/2024",
        "04.03.2024",
        "20240304",
        "2024-03-04, 09:30:00",
        "2024-03-04T09:30:00",
    ],
)
def test_parse_date_is_day_first(text):
    assert parse_date(text) == date(2024, 3, 4)


def test_interactive_brokers_style_export():
    data = (
        b"Symbol,Date/Time,Quantity,T. Price,Comm/Fee,Currency\n"
        b'AAPL,"2024-01-15, 09:30:00",10,185.50,-1.00,USD\n'
        b"HSBA.L,2024-02-01,100,6.42,-3,GBP\n"
    )
    rows = parse_broker_csv(data)
    assert len(rows) == 2
    first = rows[0]
    assert (first.symbol, first.shares, first.price, first.fee, first.currency) == (
        "AAPL",
        D("10"),
        D("185.50"),
        D("1.00"),
        "USD",
    )
    assert first.bought_on == date(2024, 1, 15)
    assert not first.errors


def test_semicolon_file_with_bom_and_isin():
    data = "\ufeffISIN;Name;Quantity;Price;Trade Date\nIL0006290147;Teva;50;60,12;15/01/2024\n"
    rows = parse_broker_csv(data.encode("utf-8"))
    assert rows[0].isin == "IL0006290147"
    assert rows[0].price == D("60.12")
    assert rows[0].bought_on == date(2024, 1, 15)


def test_hebrew_windows_encoding_is_read():
    data = "Symbol,Name,Quantity,Price,Date\nTEVA.TA,טבע,5,60,2024-01-15\n".encode("cp1255")
    assert parse_broker_csv(data)[0].name == "טבע"


def test_bad_values_become_row_errors_not_crashes():
    data = (
        b"Symbol,Quantity,Price,Date\n"
        b"AAPL,-5,185,2024-01-15\n"  # a sale
        b"AAPL,abc,185,2024-01-15\n"
        b"AAPL,5,185,2999-01-01\n"
        b",5,185,2024-01-15\n"
        b",,,\n"  # blank line is skipped
    )
    rows = parse_broker_csv(data)
    assert len(rows) == 4
    assert all(row.errors for row in rows)


def test_missing_columns_are_named():
    with pytest.raises(CsvFormatError, match="price"):
        parse_broker_csv(b"Symbol,Quantity,Date\nAAPL,1,2024-01-01\n")
    with pytest.raises(CsvFormatError, match="symbol or ISIN"):
        parse_broker_csv(b"Quantity,Price,Date\n1,2,2024-01-01\n")


def test_empty_file():
    with pytest.raises(CsvFormatError):
        parse_broker_csv(b"")
    with pytest.raises(CsvFormatError):
        parse_broker_csv(b"Symbol,Quantity,Price,Date\n")


def test_match_by_isin_prefers_the_listing_in_the_files_currency(session, provider):
    data = (
        b"ISIN,Quantity,Price,Date,Currency\n"
        b"IL0006290147,10,17.5,2024-01-15,USD\n"
        b"IL0006290147,10,60.1,2024-01-15,ILS\n"
        b"US0378331005,1,185,2024-01-15,USD\n"
    )
    rows = parse_broker_csv(data)
    match_rows(rows, session, provider)
    assert [r.match.symbol for r in rows] == ["TEVA", "TEVA.TA", "AAPL"]
    assert all(r.ready for r in rows)


def test_match_by_symbol_uses_stored_security_first(session, provider):
    session.add(
        Security(
            symbol="XYZ.TA",
            name="Stored Co",
            exchange="Tel Aviv",
            country="Israel",
            currency="ILS",
            quote_unit=100,
            timezone="Asia/Jerusalem",
        )
    )
    session.commit()
    rows = parse_broker_csv(b"Symbol,Quantity,Price,Date\nxyz.ta,1,10,2024-01-01\n")
    match_rows(rows, session, provider)
    assert rows[0].match.name == "Stored Co"
    assert provider.info_calls == 0


def test_unmatched_and_currency_mismatch_warn(session, provider):
    data = b"Symbol,Quantity,Price,Date,Currency\nNOPE,1,10,2024-01-01,\nAAPL,1,10,2024-01-01,EUR\n"
    rows = parse_broker_csv(data)
    match_rows(rows, session, provider)
    assert rows[0].match is None and not rows[0].ready
    assert any("No matching stock" in w for w in rows[0].warnings)
    assert any("EUR" in w for w in rows[1].warnings)


def test_provider_down_warns_once_per_row(session, provider):
    provider.down = True
    rows = parse_broker_csv(b"Symbol,Quantity,Price,Date\nAAPL,1,10,2024-01-01\n")
    match_rows(rows, session, provider)
    assert rows[0].match is None
    assert len(rows[0].warnings) == 1 and "lookup failed" in rows[0].warnings[0]
