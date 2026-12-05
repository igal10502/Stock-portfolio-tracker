"""Broker CSV import: upload -> preview (fix matches) -> confirm."""

from datetime import date
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.importers.broker_csv import CsvFormatError, ImportRow, match_rows, parse_broker_csv
from app.models import Lot
from app.parsing import parse_decimal
from app.providers.base import ProviderError
from app.securities import UnknownSymbolError, get_or_create_security, to_info
from app.web import ProviderDep, SessionDep, account_names, last_used_account, templates

router = APIRouter()

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def _render_upload(request, session, account="", error="", status=200):
    return templates.TemplateResponse(
        request,
        "import.html",
        {"accounts": account_names(session), "account": account, "error": error},
        status_code=status,
    )


def _render_preview(
    request,
    account: str,
    rows: list[ImportRow],
    include: list[bool],
    error: str = "",
    status: int = 200,
):
    return templates.TemplateResponse(
        request,
        "import_preview.html",
        {"account": account, "rows": list(zip(rows, include, strict=True)), "error": error},
        status_code=status,
    )


def _lot_key(symbol, bought_on, shares, price) -> tuple:
    return (symbol, bought_on, shares.normalize(), price.normalize())


def _flag_duplicates(session: Session, account: str, rows: list[ImportRow]) -> None:
    """Warn about rows that match a purchase already in this account (a re-import)."""
    existing = {
        _lot_key(lot.symbol, lot.bought_on, lot.shares, lot.price_per_share)
        for lot in session.scalars(select(Lot).where(Lot.account == account))
    }
    for row in rows:
        if (
            row.match
            and row.shares
            and row.price
            and row.bought_on
            and _lot_key(row.match.symbol, row.bought_on, row.shares, row.price) in existing
        ):
            row.duplicate = True
            row.warnings.append("Already in this account: probably imported before.")


@router.get("/import")
def import_page(request: Request, session: SessionDep):
    return _render_upload(request, session, account=last_used_account(session))


@router.post("/import")
async def import_preview(request: Request, session: SessionDep, provider: ProviderDep):
    form = await request.form()
    account = str(form.get("account", "")).strip()
    upload = form.get("file")
    if not account:
        return _render_upload(
            request, session, error="Choose the account to import into.", status=422
        )
    if not isinstance(upload, UploadFile) or not upload.filename:
        return _render_upload(request, session, account, "Choose a CSV file.", 422)
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return _render_upload(request, session, account, "The file is over 5 MB.", 422)

    try:
        rows = parse_broker_csv(data)
    except CsvFormatError as exc:
        return _render_upload(request, session, account, str(exc), 422)
    match_rows(rows, session, provider)
    _flag_duplicates(session, account, rows)
    include = [row.ready and not row.duplicate for row in rows]
    return _render_preview(request, account, rows, include)


def _rows_from_form(form) -> tuple[list[ImportRow], list[bool]]:
    rows, include = [], []
    count = int(str(form.get("row_count", "0")) or 0)
    for i in range(count):

        def field(name: str, i=i) -> str:
            return str(form.get(f"rows-{i}-{name}", "")).strip()

        row = ImportRow(
            line=int(field("line") or 0),
            symbol=field("symbol").upper(),
            isin=field("isin").upper(),
            name=field("name"),
            currency=field("currency"),
        )
        try:
            row.shares = parse_decimal(field("shares"))
            row.price = parse_decimal(field("price"))
            row.fee = parse_decimal(field("fee") or "0")
            row.bought_on = date.fromisoformat(field("bought_on"))
        except ValueError:
            row.errors.append("This row could not be read; fix it in the file and re-upload.")
        rows.append(row)
        include.append(field("include") == "on")
    return rows, include


@router.post("/import/confirm")
async def import_confirm(request: Request, session: SessionDep, provider: ProviderDep):
    form = await request.form()
    account = str(form.get("account", "")).strip()
    rows, include = _rows_from_form(form)

    chosen = [row for row, inc in zip(rows, include, strict=True) if inc]
    for row in chosen:
        if row.errors:
            continue
        if row.shares <= 0 or row.price <= 0 or row.fee < 0:
            row.errors.append("Shares and price must be above zero.")
            continue
        try:
            security = get_or_create_security(session, row.symbol, provider, isin=row.isin)
            row.match = to_info(security)
        except UnknownSymbolError as exc:
            row.errors.append(str(exc))
        except ProviderError:
            row.errors.append("Could not reach Yahoo Finance to check this symbol.")

    if not account or not chosen or any(row.errors for row in chosen):
        session.rollback()
        error = (
            "Missing account."
            if not account
            else "Tick at least one row to import."
            if not chosen
            else "Some rows need fixing; nothing was saved yet."
        )
        return _render_preview(request, account, rows, include, error=error, status=422)

    for row in chosen:
        session.add(
            Lot(
                symbol=row.match.symbol,
                account=account,
                shares=row.shares,
                price_per_share=row.price,
                fee=row.fee,
                bought_on=row.bought_on,
                source="import",
                note=f"Imported from CSV line {row.line}",
            )
        )
    session.commit()
    query = urlencode(
        {"account": account, "msg": f"Imported {len(chosen)} purchase(s) into {account}."}
    )
    return RedirectResponse(f"/?{query}", status_code=303)
