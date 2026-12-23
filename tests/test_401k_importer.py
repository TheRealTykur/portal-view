from datetime import date
from decimal import Decimal
import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "import_401k_holdings.py"
spec = importlib.util.spec_from_file_location("import_401k_holdings", MODULE_PATH)
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)


def test_csv_import_ignores_summary_fields_and_builds_contribution_rows(tmp_path):
    csv_path = tmp_path / "schwab.csv"
    csv_path.write_text(
        'Name,Symbol,Election,Market Value,Quantity,Price,% of Account\n'
        'Schwab S&P 500 Index,SWPPX,25%,$100.00,5.000,20.00,10%\n'
        'Employee Pre-tax,,,$50.00,2.500,20.00,\n'
        'Safe Harbor Company Match,,,$30.00,1.500,20.00,\n'
        'Employee Roth,,,$20.00,1.000,20.00,\n',
        encoding="utf-8",
    )
    funds = importer.parse_csv(csv_path)
    assert len(funds) == 1
    assert funds["SWPPX"]["holdings"]["Employee Pre-tax"] == Decimal("2.500")
    sql = importer.build_sql(funds, date(2026, 12, 23))
    assert "Election" not in sql
    assert "Market Value" not in sql
    assert "Percent of Account" not in sql
    assert "'Employee Pre-tax', 2.500" in sql
    assert "RAISE EXCEPTION" in sql
