"""Find or create the securities row for a symbol."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Security
from app.providers.base import SecurityInfo, SecurityProvider


class UnknownSymbolError(ValueError):
    pass


def to_info(security: Security) -> SecurityInfo:
    return SecurityInfo(
        symbol=security.symbol,
        name=security.name,
        exchange=security.exchange,
        country=security.country,
        currency=security.currency,
        quote_unit=security.quote_unit,
        timezone=security.timezone,
        sector=security.sector,
        isin=security.isin,
    )


def find_by_isin(session: Session, isin: str) -> Security | None:
    return session.scalars(select(Security).where(Security.isin == isin.upper())).first()


def get_or_create_security(
    session: Session, symbol: str, provider: SecurityProvider, isin: str | None = None
) -> Security:
    """The stored row for symbol, fetching its details from the provider the first time.

    Raises UnknownSymbolError if the provider has no such listing, and ProviderError if
    the provider cannot be reached. Adds the new row to the session without committing.
    """
    symbol = symbol.strip().upper()
    if not symbol:
        raise UnknownSymbolError("Choose a stock.")
    security = session.get(Security, symbol)
    if security is None:
        info = provider.security_info(symbol)
        if info is None:
            raise UnknownSymbolError(f"No stock or fund found for symbol {symbol}.")
        security = Security(
            symbol=info.symbol,
            name=info.name,
            exchange=info.exchange,
            country=info.country,
            currency=info.currency,
            quote_unit=info.quote_unit,
            timezone=info.timezone,
            sector=info.sector,
        )
        session.add(security)
    if isin and not security.isin:
        security.isin = isin.strip().upper()
    return security
