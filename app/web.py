"""Shared pieces for the web routes: dependencies, templates and display filters."""

from decimal import Decimal
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Lot
from app.providers.base import SecurityProvider
from app.providers.yfinance_data import get_provider

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[SecurityProvider, Depends(get_provider)]

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


def money(value: Decimal | None, places: int = 2) -> str:
    return "—" if value is None else f"{value:,.{places}f}"


def qty(value: Decimal | None) -> str:
    """Share counts: no trailing zeros, so 10 shows as 10 and 0.5 as 0.5."""
    return "—" if value is None else f"{value.normalize():,f}"


def price(value: Decimal | None) -> str:
    """Prices: at least 2 decimals, up to 6 when the price has them."""
    if value is None:
        return "—"
    exponent = value.normalize().as_tuple().exponent
    places = min(max(-exponent if isinstance(exponent, int) else 0, 2), 6)
    return f"{value:,.{places}f}"


templates.env.filters.update(money=money, qty=qty, price=price)


def account_names(session: Session) -> list[str]:
    return list(session.scalars(select(Lot.account).distinct().order_by(Lot.account)))


def last_used_account(session: Session) -> str:
    return session.scalars(select(Lot.account).order_by(Lot.id.desc()).limit(1)).first() or ""
