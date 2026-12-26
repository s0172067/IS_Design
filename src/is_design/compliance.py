"""F7: проверка соответствия обязательствам и требованиям (правила комплаенс-агента)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from is_design.forecast import ForecastPoint


@dataclass(frozen=True)
class Obligation:
    id: int
    description: str
    due_date: date
    status: str = "open"


@dataclass(frozen=True)
class Finding:
    severity: str  # "error" или "warning"
    code: str
    message: str


def check_obligations(obligations: list[Obligation], today: date) -> list[Finding]:
    """OBL1: открытое обязательство с истекшим сроком."""
    return [
        Finding("error", "OBL1", f"обязательство «{o.description}» просрочено с {o.due_date.isoformat()}")
        for o in obligations if o.status != "done" and o.due_date < today
    ]


def check_deadline(project_due: date, contract_deadline: date) -> list[Finding]:
    """DL1: плановая сдача проекта позже срока по договору."""
    if project_due > contract_deadline:
        return [Finding("error", "DL1",
                        f"плановая сдача {project_due.isoformat()} позже срока договора "
                        f"{contract_deadline.isoformat()}")]
    return []


def check_cash(forecast: list[ForecastPoint]) -> list[Finding]:
    """CASH1: нижняя граница прогноза денежного потока уходит ниже нуля."""
    worst = min((p.low for p in forecast), default=0.0)
    if worst < 0:
        return [Finding("warning", "CASH1", f"возможен кассовый разрыв: нижняя граница {worst:,.0f} руб.")]
    return []


def check_history(cash_history_len: int) -> list[Finding]:
    """CASH0: истории меньше двух периодов, прогноз не построен."""
    if cash_history_len < 2:
        return [Finding("warning", "CASH0", "истории денежного потока меньше двух периодов, прогноз не построен")]
    return []


def check_load(load_by_member: dict[str, float]) -> list[Finding]:
    """LOAD1: коэффициент загрузки исполнителя выше 1."""
    return [
        Finding("warning", "LOAD1", f"перегрузка исполнителя «{name}»: {ratio:.0%}")
        for name, ratio in sorted(load_by_member.items()) if ratio > 1.0
    ]
