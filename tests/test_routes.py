"""End-to-end through the web routes: the Phase 1 gate ("entered and imported
purchases are listed")."""

from datetime import date, timedelta
from decimal import Decimal as D

from sqlalchemy import select

from app.models import Lot, Sale, Security


def add(client, **overrides):
    data = {
        "symbol": "AAPL",
        "account": "IBI",
        "shares": "10",
        "price_per_share": "185.50",
        "fee": "2",
        "bought_on": "2024-01-15",
        "note": "",
    }
    data.update(overrides)
    return client.post("/lots", data=data, follow_redirects=False)


def test_pages_load(client):
    for path in ("/", "/lots", "/lots/new", "/import", "/health"):
        assert client.get(path).status_code == 200, path


def test_entered_purchase_is_listed(client, session):
    response = add(client)
    assert response.status_code == 303
    page = client.get(response.headers["location"]).text
    assert "AAPL" in page and "Apple Inc." in page
    assert "185.70" in page  # avg cost: (10 × 185.50 + 2) / 10
    security = session.get(Security, "AAPL")
    assert security.currency == "USD"
    lot = session.scalars(select(Lot)).one()
    assert lot.shares == D("10") and lot.price_per_share == D("185.50") and lot.source == "manual"


def test_tel_aviv_stock_is_stored_in_shekels(client, session):
    add(client, symbol="teva.ta", price_per_share="60.12")
    security = session.get(Security, "TEVA.TA")
    assert (security.currency, security.quote_unit) == ("ILS", 100)


def test_buying_twice_makes_two_lots(client, session):
    add(client)
    add(client, shares="5", price_per_share="190", bought_on="2024-02-01")
    assert len(session.scalars(select(Lot)).all()) == 2
    page = client.get("/").text
    assert "15" in page  # shares summed in one holding row


def test_account_filter(client):
    add(client, account="IBI")
    add(client, symbol="HSBA.L", account="Interactive Brokers", price_per_share="6.42")
    page = client.get("/", params={"account": "IBI"}).text
    assert "AAPL" in page and "HSBA.L" not in page


def test_form_errors_are_shown_not_saved(client, session):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    response = add(client, shares="abc", price_per_share="0", bought_on=tomorrow, account="")
    assert response.status_code == 422
    for message in (
        "Shares: enter a number",
        "Price must be above zero",
        "in the future",
        "Enter an account",
    ):
        assert message in response.text
    assert session.scalars(select(Lot)).first() is None


def test_unknown_symbol_warns(client, session):
    response = add(client, symbol="NOPE")
    assert response.status_code == 422
    assert "No stock or fund found for symbol NOPE" in response.text
    assert session.get(Security, "NOPE") is None


def test_provider_down_warns(client, provider):
    provider.down = True
    response = add(client)
    assert response.status_code == 422
    assert "Could not reach Yahoo Finance" in response.text


def test_search_partial(client, provider):
    page = client.get("/securities/search", params={"symbol": "teva"}).text
    assert "TEVA.TA" in page and "Tel Aviv" in page and "ILS" in page
    provider.down = True
    assert "unavailable" in client.get("/securities/search", params={"symbol": "x"}).text


def test_edit_and_delete(client, session):
    add(client)
    lot_id = session.scalars(select(Lot.id)).one()
    form = client.get(f"/lots/{lot_id}/edit").text
    assert 'value="185.5"' in form
    response = client.post(
        f"/lots/{lot_id}",
        data={
            "symbol": "AAPL",
            "account": "IBI",
            "shares": "12",
            "price_per_share": "180",
            "fee": "0",
            "bought_on": "2024-01-16",
            "note": "fixed typo",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session.expire_all()
    lot = session.get(Lot, lot_id)
    assert (lot.shares, lot.price_per_share, lot.note) == (D("12"), D("180"), "fixed typo")

    assert client.post(f"/lots/{lot_id}/delete", follow_redirects=False).status_code == 303
    session.expire_all()
    assert session.get(Lot, lot_id) is None
    assert client.get("/lots/999/edit").status_code == 404


def test_lot_with_sales_cannot_be_deleted_or_shrunk(client, session):
    add(client)
    lot = session.scalars(select(Lot)).one()
    session.add(
        Sale(
            lot_id=lot.id,
            shares=D("4"),
            price_per_share=D("200"),
            fee=D("0"),
            sold_on=date(2024, 6, 1),
        )
    )
    session.commit()

    client.post(f"/lots/{lot.id}/delete")
    session.expire_all()
    assert session.get(Lot, lot.id) is not None
    response = client.post(
        f"/lots/{lot.id}",
        data={
            "symbol": "AAPL",
            "account": "IBI",
            "shares": "3",
            "price_per_share": "185.5",
            "fee": "2",
            "bought_on": "2024-01-15",
        },
    )
    assert response.status_code == 422 and "already sold" in response.text
    assert "6" in client.get("/").text  # 10 bought − 4 sold


def upload(client, csv: bytes, account="IBI"):
    return client.post(
        "/import", data={"account": account}, files={"file": ("trades.csv", csv, "text/csv")}
    )


def confirm_all(client, preview_html: str, account="IBI", overrides=None):
    """Submit the preview form the way a browser would."""
    import re

    fields = dict(re.findall(r'name="(rows-\d+-[a-z_]+)" value="([^"]*)"', preview_html))
    for name in re.findall(r'name="(rows-\d+-include)" checked', preview_html):
        fields[name] = "on"
    fields.update(overrides or {})
    count = re.search(r'name="row_count" value="(\d+)"', preview_html).group(1)
    return client.post(
        "/import/confirm",
        data={"account": account, "row_count": count, **fields},
        follow_redirects=False,
    )


CSV = (
    b"Symbol,ISIN,Quantity,Price,Trade Date,Commission,Currency\n"
    b"AAPL,,10,185.50,2024-01-15,-1,USD\n"
    b",IL0006290147,50,60.12,15/01/2024,5,ILS\n"
    b"WHAT,,1,10,2024-01-15,,USD\n"
)


def test_imported_purchases_are_listed(client, session):
    preview = upload(client, CSV)
    assert preview.status_code == 200
    assert "TEVA.TA" in preview.text and "No matching stock" in preview.text

    response = confirm_all(client, preview.text)  # the unmatched row is left unticked
    assert response.status_code == 303
    lots = session.scalars(select(Lot).order_by(Lot.symbol)).all()
    assert [(lot.symbol, lot.shares, lot.fee, lot.source) for lot in lots] == [
        ("AAPL", D("10"), D("1"), "import"),
        ("TEVA.TA", D("50"), D("5"), "import"),
    ]
    assert session.get(Security, "TEVA.TA").isin == "IL0006290147"
    page = client.get(response.headers["location"]).text
    assert "Imported 2 purchase(s) into IBI" in page and "TEVA.TA" in page


def test_import_fix_unmatched_symbol(client, session):
    preview = upload(client, CSV)
    response = confirm_all(
        client, preview.text, overrides={"rows-2-symbol": "HSBA.L", "rows-2-include": "on"}
    )
    assert response.status_code == 303
    assert session.scalars(select(Lot).where(Lot.symbol == "HSBA.L")).one()


def test_import_with_bad_ticked_row_saves_nothing(client, session):
    preview = upload(client, CSV)
    response = confirm_all(client, preview.text, overrides={"rows-2-include": "on"})
    assert response.status_code == 422
    assert "nothing was saved" in response.text
    assert session.scalars(select(Lot)).first() is None
    assert session.get(Security, "AAPL") is None  # rolled back too


def test_reimport_is_flagged_and_unticked(client, session):
    confirm_all(client, upload(client, CSV).text)
    second = upload(client, CSV)
    assert second.text.count("probably imported before") == 2
    assert 'name="rows-0-include" checked' not in second.text


def test_import_rejects_bad_files(client):
    assert "Missing column" in upload(client, b"Foo,Bar\n1,2\n").text
    assert "Choose the account" in upload(client, CSV, account="").text


HX = {"HX-Request": "true"}


def test_htmx_delete_removes_row_in_place_with_toast(client, session):
    add(client)
    lot_id = session.scalars(select(Lot.id)).one()
    response = client.post(f"/lots/{lot_id}/delete", headers=HX)
    assert response.status_code == 200 and response.text == ""
    assert "Deleted the purchase of 10" in response.headers["HX-Trigger"]
    session.expire_all()
    assert session.get(Lot, lot_id) is None


def test_htmx_delete_refusal_keeps_row(client, session):
    add(client)
    lot = session.scalars(select(Lot)).one()
    session.add(
        Sale(
            lot_id=lot.id,
            shares=D("1"),
            price_per_share=D("1"),
            fee=D("0"),
            sold_on=date(2024, 6, 1),
        )
    )
    session.commit()
    response = client.post(f"/lots/{lot.id}/delete", headers=HX)
    assert response.headers["HX-Reswap"] == "none"
    assert '"kind": "error"' in response.headers["HX-Trigger"]


def test_holding_detail_partial(client):
    add(client, account="IBI")
    add(client, account="Interactive Brokers", shares="3", bought_on="2024-02-01")
    page = client.get("/holdings/lots", params={"symbol": "AAPL"}).text
    assert "2 purchases of" in page and "Interactive Brokers" in page
    page = client.get("/holdings/lots", params={"symbol": "AAPL", "account": "IBI"}).text
    assert "1 purchase of" in page and "Interactive Brokers" not in page


def test_form_shows_currency_of_known_stock(client):
    add(client, symbol="TEVA.TA", price_per_share="60")
    page = client.get("/lots/new", params={"symbol": "TEVA.TA"}).text
    assert "in ILS" in page
