"""Turns lots into holdings (one row per security) using calculations.py."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from app import calculations as calc
from app.models import Lot, Security


def position_of(lot: Lot) -> calc.LotPosition:
    return calc.LotPosition(
        shares=lot.shares,
        price_per_share=lot.price_per_share,
        fee=lot.fee,
        sold_shares=lot.sold_shares,
    )


@dataclass
class Holding:
    security: Security
    lots: list[Lot]
    shares: Decimal
    average_cost: Decimal | None
    cost_basis: Decimal

    @property
    def accounts(self) -> list[str]:
        return sorted({lot.account for lot in self.lots})


def build_holdings(lots: Iterable[Lot]) -> list[Holding]:
    """Group lots by security; securities with every share sold are left out."""
    by_symbol: dict[str, list[Lot]] = {}
    for lot in lots:
        by_symbol.setdefault(lot.symbol, []).append(lot)

    holdings = []
    for symbol in sorted(by_symbol):
        group = by_symbol[symbol]
        positions = [position_of(lot) for lot in group]
        shares = calc.shares_held(positions)
        if shares <= 0:
            continue
        holdings.append(
            Holding(
                security=group[0].security,
                lots=group,
                shares=shares,
                average_cost=calc.average_cost(positions),
                cost_basis=calc.cost_basis(positions),
            )
        )
    return holdings
