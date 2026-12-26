import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from is_design.compliance import Finding  # noqa: E402
from is_design.cycle import CycleResult  # noqa: E402
from is_design.forecast import ForecastPoint  # noqa: E402
from is_design.report import findings_rows, forecast_rows, write_csv  # noqa: E402


def sample_result() -> CycleResult:
    return CycleResult(
        schedule=[],
        project_length_days=4,
        forecast=[ForecastPoint(1, 156083.4567, 150360.1, 161807.9)],
        preliminary=False,
        findings=[Finding("error", "OBL1", "обязательство просрочено")],
    )


class ReportTests(unittest.TestCase):
    def test_forecast_rows_are_rounded(self):
        rows = forecast_rows(sample_result())
        self.assertEqual(rows[0]["месяц"], 1)
        self.assertEqual(rows[0]["ожидаемое_руб"], 156083.46)

    def test_findings_rows(self):
        rows = findings_rows(sample_result())
        self.assertEqual(rows, [{"уровень": "error", "код": "OBL1", "описание": "обязательство просрочено"}])

    def test_csv_round_trip_with_cyrillic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "findings.csv"
            rows = findings_rows(sample_result())
            write_csv(path, rows, ["уровень", "код", "описание"])
            with open(path, encoding="utf-8-sig", newline="") as fh:
                loaded = list(csv.DictReader(fh))
        self.assertEqual(loaded, rows)


if __name__ == "__main__":
    unittest.main()
