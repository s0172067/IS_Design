"""Выгружает последний прогноз денежного потока проекта из базы в CSV.

    py -3.12 tools\\export_forecast.py <код_проекта> <файл.csv>

Строка подключения берется из переменной IS_DESIGN_DSN.
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from is_design.db import connect  # noqa: E402
from is_design.report import write_csv  # noqa: E402

FIELDS = ["месяц", "ожидаемое_руб", "нижняя_граница_руб", "верхняя_граница_руб"]


def export(project_code: str, target: Path) -> int:
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT f.horizon_months, f.expected, f.low, f.high
                   FROM cashflow_forecast f JOIN project p ON p.id = f.project_id
                   WHERE p.code = %s
                     AND f.created_at = (SELECT max(f2.created_at) FROM cashflow_forecast f2
                                         WHERE f2.project_id = p.id)
                   ORDER BY f.horizon_months""", (project_code,))
            rows = [{"месяц": m, "ожидаемое_руб": float(e), "нижняя_граница_руб": float(lo),
                     "верхняя_граница_руб": float(hi)} for m, e, lo, hi in cur.fetchall()]
    finally:
        conn.close()
    write_csv(target, rows, FIELDS)
    return len(rows)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    count = export(sys.argv[1], Path(sys.argv[2]))
    print(f"записано строк: {count}")
