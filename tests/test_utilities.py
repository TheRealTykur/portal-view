from decimal import Decimal, InvalidOperation

import pytest

from app.modules.utilities.routes import _parse_amount, _read_amounts


def test_parse_amount_accepts_blank_and_valid_money():
    assert _parse_amount("") is None
    assert _parse_amount("16.08") == Decimal("16.08")
    assert _parse_amount("0") == Decimal("0")


@pytest.mark.parametrize("value", ["-0.01", "1.001", "NaN", "Infinity", "10000000000000000"])
def test_parse_amount_rejects_invalid_money(value):
    with pytest.raises(InvalidOperation):
        _parse_amount(value)


def test_read_amounts_allows_partial_month_but_requires_one_value():
    values = _read_amounts({"water": "16.08", "electric": "", "gas": "", "internet": "", "sewer": ""})
    assert values == [Decimal("16.08"), None, None, None, None]

    with pytest.raises(ValueError):
        _read_amounts({"water": "", "electric": "", "gas": "", "internet": "", "sewer": ""})


def test_utilities_report_average_uses_only_complete_months():
    from datetime import date

    from app.modules.reports.routes import build_utility_report

    rows = [
        (date(2025, 1, 1), Decimal("10"), Decimal("20"), Decimal("30"), Decimal("40"), Decimal("50"), True),
        (date(2025, 2, 1), Decimal("10"), None, Decimal("30"), Decimal("40"), Decimal("50"), False),
        (date(2026, 1, 1), Decimal("20"), Decimal("30"), Decimal("40"), Decimal("50"), Decimal("60"), True),
    ]

    report = build_utility_report(rows)
    assert report["average_total"] == Decimal("175")
    assert report["complete_count"] == 2
    assert report["chart_labels"] == ["Jan 2025", "Feb 2025", "Jan 2026"]
    assert report["chart_values"]["electric"] == [20.0, None, 30.0]


def test_utilities_report_year_filter_applies_to_chart_and_average():
    from datetime import date

    from app.modules.reports.routes import build_utility_report

    rows = [
        (date(2025, 1, 1), Decimal("10"), Decimal("10"), Decimal("10"), Decimal("10"), Decimal("10"), True),
        (date(2026, 1, 1), Decimal("20"), Decimal("20"), Decimal("20"), Decimal("20"), Decimal("20"), True),
    ]

    report = build_utility_report(rows, "2026")
    assert report["selected_year"] == 2026
    assert report["average_total"] == Decimal("100")
    assert report["complete_count"] == 1
    assert report["chart_labels"] == ["Jan 2026"]


def test_utilities_report_invalid_year_falls_back_to_all_years():
    from datetime import date

    from app.modules.reports.routes import build_utility_report

    rows = [
        (date(2025, 1, 1), Decimal("1"), Decimal("1"), Decimal("1"), Decimal("1"), Decimal("1"), True),
        (date(2026, 1, 1), Decimal("2"), Decimal("2"), Decimal("2"), Decimal("2"), Decimal("2"), True),
    ]

    report = build_utility_report(rows, "not-a-year")
    assert report["selected_year"] == "all"
    assert report["complete_count"] == 2
    assert report["average_total"] == Decimal("7.5")


def test_utilities_report_highest_total_sums_individual_column_maxima():
    from datetime import date
    from app.modules.reports.routes import build_utility_report
    rows = [
        (date(2026, 1, 1), Decimal("100"), Decimal("10"), Decimal("10"), Decimal("10"), Decimal("10"), True),
        (date(2026, 2, 1), Decimal("20"), Decimal("200"), Decimal("20"), Decimal("20"), Decimal("20"), True),
        (date(2026, 3, 1), Decimal("30"), Decimal("30"), Decimal("300"), Decimal("30"), Decimal("30"), True),
        (date(2026, 4, 1), Decimal("40"), Decimal("40"), Decimal("40"), Decimal("400"), Decimal("40"), True),
        (date(2026, 5, 1), Decimal("50"), Decimal("50"), Decimal("50"), Decimal("50"), Decimal("500"), True),
    ]
    report = build_utility_report(rows, "2026")
    assert report["highest_total"] == Decimal("1500")
    assert report["latest_month"] == date(2026, 5, 1)
    assert report["latest_total"] == Decimal("700")


def test_utilities_report_latest_total_includes_partial_month():
    from datetime import date
    from app.modules.reports.routes import build_utility_report
    rows = [
        (date(2026, 1, 1), Decimal("10"), Decimal("20"), Decimal("30"), Decimal("40"), Decimal("50"), True),
        (date(2026, 2, 1), Decimal("25"), None, Decimal("5"), None, None, False),
    ]
    report = build_utility_report(rows)
    assert report["latest_total"] == Decimal("30")
    assert report["latest_is_complete"] is False
    assert report["highest_total"] == Decimal("165")
