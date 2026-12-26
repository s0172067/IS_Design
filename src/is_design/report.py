"""Экспорт результатов планирования в CSV (для таблиц и приложений отчетов)."""

from __future__ import annotations

import csv
from pathlib import Path

from is_design.cycle import CycleResult


def forecast_rows(result: CycleResult) -> list[dict]:
    return [
        {"месяц": p.month, "ожидаемое_руб": round(p.expected, 2),
         "нижняя_граница_руб": round(p.low, 2), "верхняя_граница_руб": round(p.high, 2)}
        for p in result.forecast
    ]


def findings_rows(result: CycleResult) -> list[dict]:
    return [{"уровень": f.severity, "код": f.code, "описание": f.message} for f in result.findings]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    """Пишет CSV в кодировке UTF-8 с BOM, чтобы файл корректно открывался в Excel."""
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
