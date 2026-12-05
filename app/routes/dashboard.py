"""Dashboard: the holdings list, one row per stock, filterable by account."""

from decimal import Decimal

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models import Lot
from app.portfolio import build_holdings
from app.web import SessionDep, account_names, templates

router = APIRouter()


@router.get("/")
def dashboard(request: Request, session: SessionDep, account: str = "", msg: str = ""):
    query = select(Lot).options(selectinload(Lot.security), selectinload(Lot.sales))
    if account:
        query = query.where(Lot.account == account)
    holdings = build_holdings(session.scalars(query))

    # Costs are totalled per currency: amounts in different currencies are never added.
    cost_by_currency: dict[str, Decimal] = {}
    for h in holdings:
        currency = h.security.currency
        cost_by_currency[currency] = cost_by_currency.get(currency, Decimal(0)) + h.cost_basis

    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "holdings": holdings,
            "cost_by_currency": sorted(cost_by_currency.items()),
            "accounts": account_names(session),
            "account": account,
            "msg": msg,
        },
    )


@router.get("/holdings/lots")
def holding_lots(request: Request, session: SessionDep, symbol: str, account: str = ""):
    """HTMX partial: the purchases behind one holding, shown when its row is expanded."""
    query = (
        select(Lot)
        .options(selectinload(Lot.security), selectinload(Lot.sales))
        .where(Lot.symbol == symbol)
        .order_by(Lot.bought_on.desc(), Lot.id.desc())
    )
    if account:
        query = query.where(Lot.account == account)
    return templates.TemplateResponse(
        request, "_holding_lots.html", {"lots": session.scalars(query).all(), "symbol": symbol}
    )
