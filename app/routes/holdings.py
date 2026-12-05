"""Lots (purchases): list, add, edit, delete; plus the stock search box."""

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models import Lot, Security
from app.parsing import parse_decimal
from app.providers.base import ProviderError
from app.securities import UnknownSymbolError, get_or_create_security
from app.web import (
    ProviderDep,
    SessionDep,
    account_names,
    is_htmx,
    last_used_account,
    templates,
    toast_response,
)

router = APIRouter()


@dataclass
class LotForm:
    """The purchase form as typed; validate() parses it."""

    symbol: str = ""
    account: str = ""
    shares: str = ""
    price_per_share: str = ""
    fee: str = "0"
    bought_on: str = ""
    note: str = ""

    @classmethod
    def from_lot(cls, lot: Lot) -> "LotForm":
        return cls(
            symbol=lot.symbol,
            account=lot.account,
            shares=f"{lot.shares.normalize():f}",
            price_per_share=f"{lot.price_per_share.normalize():f}",
            fee=f"{lot.fee.normalize():f}",
            bought_on=lot.bought_on.isoformat(),
            note=lot.note or "",
        )

    @classmethod
    async def from_request(cls, request: Request) -> "LotForm":
        form = await request.form()
        return cls(**{k: str(form.get(k, "")).strip() for k in asdict(cls())})

    def validate(self) -> tuple[dict, dict[str, str]]:
        """-> (parsed values, errors by field name)."""
        values: dict = {"account": self.account, "note": self.note or None}
        errors: dict[str, str] = {}
        if not self.account:
            errors["account"] = "Enter an account, e.g. IBI."
        elif len(self.account) > 64:
            errors["account"] = "Keep the account name under 64 characters."
        for name, label, allow_zero in (
            ("shares", "Shares", False),
            ("price_per_share", "Price", False),
            ("fee", "Fee", True),
        ):
            raw = getattr(self, name) or ("0" if allow_zero else "")
            try:
                value = parse_decimal(raw)
            except ValueError:
                errors[name] = f"{label}: enter a number."
                continue
            if value < 0 or (value == 0 and not allow_zero):
                errors[name] = f"{label} must be {'zero or more' if allow_zero else 'above zero'}."
            values[name] = value
        try:
            values["bought_on"] = date.fromisoformat(self.bought_on)
            if values["bought_on"] > date.today():
                errors["bought_on"] = "The date is in the future."
        except ValueError:
            errors["bought_on"] = "Enter the purchase date."
        return values, errors


def _render_form(request, session, form: LotForm, errors=None, lot: Lot | None = None, status=200):
    return templates.TemplateResponse(
        request,
        "lot_form.html",
        {
            "form": form,
            "errors": errors or {},
            "lot": lot,
            "accounts": account_names(session),
            "currency": _known_currency(session, form.symbol),
        },
        status_code=status,
    )


def _known_currency(session, symbol: str) -> str:
    """The currency of an already-stored security, so the form can label the price."""
    security = session.get(Security, symbol.strip().upper()) if symbol.strip() else None
    return security.currency if security else ""


def _resolve_security(session, provider, form: LotForm, errors: dict[str, str]):
    try:
        return get_or_create_security(session, form.symbol, provider)
    except UnknownSymbolError as exc:
        errors["symbol"] = str(exc)
    except ProviderError:
        errors["symbol"] = "Could not reach Yahoo Finance to check this symbol. Try again."
    return None


def _redirect(path: str, **params) -> RedirectResponse:
    query = urlencode({k: v for k, v in params.items() if v})
    return RedirectResponse(f"{path}?{query}" if query else path, status_code=303)


@router.get("/securities/search")
def search_securities(request: Request, provider: ProviderDep, symbol: str = ""):
    """HTMX partial: listings matching what is typed in the stock box."""
    results, error = [], ""
    if len(symbol.strip()) >= 1:
        try:
            results = provider.search(symbol)
        except ProviderError:
            error = "Search is unavailable right now; type the full Yahoo symbol, e.g. TEVA.TA."
    return templates.TemplateResponse(
        request, "_search_results.html", {"results": results, "error": error, "q": symbol}
    )


@router.get("/lots")
def list_lots(
    request: Request, session: SessionDep, symbol: str = "", account: str = "", msg: str = ""
):
    query = (
        select(Lot)
        .options(selectinload(Lot.security), selectinload(Lot.sales))
        .order_by(Lot.bought_on.desc(), Lot.id.desc())
    )
    if symbol:
        query = query.where(Lot.symbol == symbol)
    if account:
        query = query.where(Lot.account == account)
    return templates.TemplateResponse(
        request,
        "lots.html",
        {
            "lots": session.scalars(query).all(),
            "symbol": symbol,
            "account": account,
            "accounts": account_names(session),
            "msg": msg,
        },
    )


@router.get("/lots/new")
def new_lot(request: Request, session: SessionDep, symbol: str = "", account: str = ""):
    form = LotForm(
        symbol=symbol,
        account=account or last_used_account(session),
        bought_on=date.today().isoformat(),
    )
    return _render_form(request, session, form)


@router.post("/lots")
async def create_lot(request: Request, session: SessionDep, provider: ProviderDep):
    form = await LotForm.from_request(request)
    values, errors = form.validate()
    security = _resolve_security(session, provider, form, errors)
    if errors:
        session.rollback()
        return _render_form(request, session, form, errors, status=422)

    lot = Lot(symbol=security.symbol, source="manual", **values)
    session.add(lot)
    session.commit()
    return _redirect(
        "/", msg=f"Saved: {lot.shares.normalize():f} × {security.symbol} in {lot.account}."
    )


def _get_lot(session, lot_id: int) -> Lot:
    lot = session.get(Lot, lot_id)
    if lot is None:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return lot


@router.get("/lots/{lot_id}/edit")
def edit_lot(request: Request, session: SessionDep, lot_id: int):
    lot = _get_lot(session, lot_id)
    return _render_form(request, session, LotForm.from_lot(lot), lot=lot)


@router.post("/lots/{lot_id}")
async def update_lot(request: Request, session: SessionDep, provider: ProviderDep, lot_id: int):
    lot = _get_lot(session, lot_id)
    form = await LotForm.from_request(request)
    values, errors = form.validate()
    security = _resolve_security(session, provider, form, errors)
    if lot.sales:
        if security is not None and security.symbol != lot.symbol:
            errors["symbol"] = "This purchase has sales recorded against it; keep its stock."
        if "shares" in values and values["shares"] < lot.sold_shares:
            errors["shares"] = f"{lot.sold_shares.normalize():f} of these shares are already sold."
    if errors:
        session.rollback()
        return _render_form(request, session, form, errors, lot=lot, status=422)

    lot.symbol = security.symbol
    for name, value in values.items():
        setattr(lot, name, value)
    session.commit()
    return _redirect("/lots", symbol=lot.symbol, msg="Purchase updated.")


@router.post("/lots/{lot_id}/delete")
def delete_lot(request: Request, session: SessionDep, lot_id: int) -> Response:
    """Deletes a lot. From HTMX the row is removed in place and a toast confirms."""
    lot = _get_lot(session, lot_id)
    if lot.sales:
        message = "This purchase has sales recorded against it, so it can't be deleted."
        if is_htmx(request):
            return toast_response(message, kind="error", swap=False)
        return _redirect("/lots", symbol=lot.symbol, msg=message)
    symbol, shares = lot.symbol, lot.shares
    session.delete(lot)
    session.commit()
    message = f"Deleted the purchase of {shares.normalize():f} × {symbol}."
    if is_htmx(request):
        return toast_response(message)
    return _redirect("/lots", msg=message)


def lot_cost(lot: Lot) -> Decimal:
    return lot.shares * lot.price_per_share + lot.fee


templates.env.globals["lot_cost"] = lot_cost
