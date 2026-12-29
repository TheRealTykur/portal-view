from decimal import Decimal

from app.modules.reports.dashboard import calculate_net_worth_change


def test_negative_net_worth_improvement_is_positive():
    change, percent = calculate_net_worth_change(
        Decimal("-5000"), Decimal("-10000")
    )
    assert change == Decimal("5000")
    assert percent == Decimal("50")


def test_negative_net_worth_deterioration_is_negative():
    change, percent = calculate_net_worth_change(
        Decimal("-15000"), Decimal("-10000")
    )
    assert change == Decimal("-5000")
    assert percent == Decimal("-50")


def test_crossing_from_negative_to_positive_is_improvement():
    change, percent = calculate_net_worth_change(
        Decimal("5000"), Decimal("-10000")
    )
    assert change == Decimal("15000")
    assert percent == Decimal("150")


def test_zero_baseline_has_no_percentage():
    change, percent = calculate_net_worth_change(
        Decimal("5000"), Decimal("0")
    )
    assert change == Decimal("5000")
    assert percent is None


def test_missing_value_has_no_comparison():
    assert calculate_net_worth_change(None, Decimal("100")) == (None, None)
    assert calculate_net_worth_change(Decimal("100"), None) == (None, None)



def test_current_net_worth_vs_latest_saved_snapshot_example():
    change, percent = calculate_net_worth_change(
        Decimal("-50086.42"), Decimal("-49236.03")
    )
    assert change == Decimal("-850.39")
    assert percent.quantize(Decimal("0.01")) == Decimal("-1.73")
