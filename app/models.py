"""SQLAlchemy tables.

Phase 1 holds what you own: securities, lots (purchases) and sales. Prices, rates,
dividends and snapshots arrive in later phases. Prices are stored in the stock's own
currency (never in pence/agorot) and converted to NIS only when calculating.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, DecimalText


def utcnow() -> datetime:
    return datetime.now(UTC)


class Security(Base):
    """One listing, e.g. TEVA.TA (Tel Aviv, ILS) and TEVA (NYSE, USD) are two rows."""

    __tablename__ = "securities"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)  # Yahoo symbol
    name: Mapped[str] = mapped_column(String(200))
    exchange: Mapped[str] = mapped_column(String(64))
    country: Mapped[str] = mapped_column(String(64))  # company domicile, for withholding tax
    currency: Mapped[str] = mapped_column(String(3))  # ISO code: ILS, GBP, never ILA/GBp
    quote_unit: Mapped[int] = mapped_column(Integer, default=1)  # 100 when quoted in agorot/pence
    timezone: Mapped[str] = mapped_column(String(64))
    isin: Mapped[str | None] = mapped_column(String(12), index=True)
    sector: Mapped[str | None] = mapped_column(String(100))
    pays_dividend: Mapped[bool | None]

    lots: Mapped[list["Lot"]] = relationship(back_populates="security")


class Lot(Base):
    """One purchase. Buying the same stock twice makes two lots."""

    __tablename__ = "lots"

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("securities.symbol"), index=True)
    account: Mapped[str] = mapped_column(String(64), index=True)
    shares: Mapped[Decimal] = mapped_column(DecimalText)
    price_per_share: Mapped[Decimal] = mapped_column(DecimalText)  # in the stock's currency
    fee: Mapped[Decimal] = mapped_column(DecimalText, default=Decimal(0))
    bought_on: Mapped[date] = mapped_column(Date)
    # Bank of Israel representative rate on bought_on; filled in from Phase 2.
    fx_to_ils_on_purchase: Mapped[Decimal | None] = mapped_column(DecimalText)
    source: Mapped[str] = mapped_column(String(10), default="manual")  # manual / import
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    security: Mapped[Security] = relationship(back_populates="lots")
    sales: Mapped[list["Sale"]] = relationship(back_populates="lot")

    @property
    def sold_shares(self) -> Decimal:
        return sum((s.shares for s in self.sales), Decimal(0))


class Sale(Base):
    """Shares sold out of one lot (sales are matched to lots FIFO)."""

    __tablename__ = "sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    lot_id: Mapped[int] = mapped_column(ForeignKey("lots.id"), index=True)
    shares: Mapped[Decimal] = mapped_column(DecimalText)
    price_per_share: Mapped[Decimal] = mapped_column(DecimalText)
    fee: Mapped[Decimal] = mapped_column(DecimalText, default=Decimal(0))
    sold_on: Mapped[date] = mapped_column(Date)
    fx_to_ils_on_sale: Mapped[Decimal | None] = mapped_column(DecimalText)

    lot: Mapped[Lot] = relationship(back_populates="sales")
