import pandas as pd
import pytest
from checks import PriceChecker, bond_yield, tbill_yield, isin_ok, load_data

vendor, official, actions, master, internal = load_data()
checker = PriceChecker(vendor, official, master, actions)


def test_bond_at_par_yields_its_coupon():
    # valued exactly on a coupon date, so there is no accrued interest
    y = bond_yield(100, 7.0, pd.Timestamp("2036-06-15"), pd.Timestamp("2026-06-15"))
    assert y == pytest.approx(7.0, abs=0.02)


def test_tbill_yield():
    # 98.2 for 91 days: 1.8 / 98.2 * 365 / 91
    y = tbill_yield(98.2, pd.Timestamp("2026-12-31"), pd.Timestamp("2026-10-01"))
    assert y == pytest.approx(7.352, abs=0.001)


def test_isin_check_digit():
    assert isin_ok("INE009A01021")          # Infosys
    assert not isin_ok("INE009A01012")
    assert master["isin"].dropna().map(isin_ok).all()


def test_bonus_halves_previous_close():
    prev, note = checker.previous_close("TECHM", "2026-11-30")
    assert prev == pytest.approx(1813.90 / 2)
    assert "Bonus" in note


def test_coupon_taken_off_on_ex_date_only():
    prev, _ = checker.previous_close("754GS2036", "2026-11-20")     # coupon on 23 Nov
    assert prev == pytest.approx(105.54 - 7.54 / 2)
    _, note = checker.previous_close("754GS2036", "2026-11-19")
    assert note == ""
