"""All money math lives here, in Decimal, with unit tests in tests/test_calculations.py.

Every value is computed in the stock's own currency first; conversion to NIS (from
Phase 2) multiplies by a rate and never mixes currencies before that.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

ZERO = Decimal(0)


@dataclass(frozen=True)
class LotPosition:
    """The numbers of one lot needed for position math."""

    shares: Decimal
    price_per_share: Decimal
    fee: Decimal = ZERO
    sold_shares: Decimal = ZERO

    @property
    def remaining(self) -> Decimal:
        return self.shares - self.sold_shares

    @property
    def remaining_cost(self) -> Decimal:
        """Cost of the shares still held, fee included pro rata.

        With no sales this is shares × price + fee. After a partial sale the sold
        part takes its share of the fee with it, so the rest is not overstated.
        """
        if self.shares == 0:
            return ZERO
        fraction = self.remaining / self.shares
        return self.remaining * self.price_per_share + self.fee * fraction


def shares_held(positions: Iterable[LotPosition]) -> Decimal:
    """Sum of lot shares − shares sold."""
    return sum((p.remaining for p in positions), ZERO)


def cost_basis(positions: Iterable[LotPosition]) -> Decimal:
    """What the shares still held cost, fees included, in the stock's currency."""
    return sum((p.remaining_cost for p in positions), ZERO)


def average_cost(positions: Iterable[LotPosition]) -> Decimal | None:
    """(sum of shares × buy price + fees) ÷ shares held; None when nothing is held."""
    positions = list(positions)
    held = shares_held(positions)
    if held == 0:
        return None
    return cost_basis(positions) / held


def quote_to_currency(quoted_price: Decimal, quote_unit: int) -> Decimal:
    """A Yahoo quote in agorot/pence -> the price in shekels/pounds."""
    return quoted_price / quote_unit
