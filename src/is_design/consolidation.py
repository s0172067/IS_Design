"""F1: консолидация данных из внешних источников и сверка с оценками."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

DEFAULT_TOLERANCE = 0.2


@dataclass(frozen=True)
class TimeRow:
    external_id: str
    member: str
    task: str
    work_date: date
    hours: float


@dataclass(frozen=True)
class Discrepancy:
    task: str
    estimate_h: float
    spent_h: float


def deduplicate(rows: list[TimeRow]) -> tuple[list[TimeRow], int]:
    """Исключает повторно загруженные строки по внешнему идентификатору."""
    seen: set[str] = set()
    kept: list[TimeRow] = []
    for row in rows:
        if row.external_id in seen:
            continue
        seen.add(row.external_id)
        kept.append(row)
    return kept, len(rows) - len(kept)


def spent_hours(rows: list[TimeRow]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for row in rows:
        totals[row.task] = totals.get(row.task, 0.0) + row.hours
    return totals


def discrepancies(estimates: dict[str, float], rows: list[TimeRow],
                  tolerance: float = DEFAULT_TOLERANCE) -> list[Discrepancy]:
    """Задачи, у которых факт превышает оценку больше чем на tolerance (по умолчанию 20%)."""
    result = []
    for task, spent in sorted(spent_hours(rows).items()):
        estimate = estimates.get(task)
        if estimate is None:
            continue
        if spent > estimate * (1 + tolerance):
            result.append(Discrepancy(task, estimate, spent))
    return result
