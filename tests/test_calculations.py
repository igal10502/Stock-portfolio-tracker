from decimal import Decimal as D

from app import calculations as calc
from app.calculations import LotPosition


def test_shares_held_subtracts_sales():
    lots = [LotPosition(D("10"), D("100")), LotPosition(D("5"), D("120"), sold_shares=D("2"))]
    assert calc.shares_held(lots) == D("13")


def test_average_cost_includes_fees():
    # (10 × 100 + 5) + (10 × 110 + 5) = 2110 over 20 shares
    lots = [LotPosition(D("10"), D("100"), D("5")), LotPosition(D("10"), D("110"), D("5"))]
    assert calc.average_cost(lots) == D("105.5")
    assert calc.cost_basis(lots) == D("2110")


def test_cost_basis_is_shares_held_times_average_cost():
    lots = [LotPosition(D("3"), D("33.33"), D("1.5")), LotPosition(D("7"), D("41.20"), D("2"))]
    assert calc.cost_basis(lots) == calc.shares_held(lots) * calc.average_cost(lots)


def test_partial_sale_takes_its_share_of_the_fee():
    # 10 shares at 100 with a 10 fee; 4 sold -> 6 left costing 600 + 6/10 of the fee
    lot = LotPosition(D("10"), D("100"), D("10"), sold_shares=D("4"))
    assert calc.cost_basis([lot]) == D("606")
    assert calc.average_cost([lot]) == D("101")


def test_nothing_held_has_no_average_cost():
    assert calc.average_cost([]) is None
    assert calc.average_cost([LotPosition(D("5"), D("10"), sold_shares=D("5"))]) is None
    assert calc.cost_basis([LotPosition(D("5"), D("10"), sold_shares=D("5"))]) == 0


def test_fractional_shares_stay_exact():
    lots = [LotPosition(D("0.1"), D("100")), LotPosition(D("0.2"), D("100"))]
    assert calc.shares_held(lots) == D("0.3")  # 0.1 + 0.2 != 0.3 in float
    assert calc.cost_basis(lots) == D("30.0")


def test_quote_unit_converts_agorot_and_pence():
    assert calc.quote_to_currency(D("6012"), 100) == D("60.12")
    assert calc.quote_to_currency(D("185.5"), 1) == D("185.5")
