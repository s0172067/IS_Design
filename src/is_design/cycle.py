"""Цикл планирования: последовательность функций F2 → F1 → F3 → F4 → F7."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from is_design.compliance import (Finding, Obligation, check_cash, check_deadline,
                                  check_load, check_obligations)
from is_design.consent import ConsentGate
from is_design.forecast import ForecastPoint, holt_forecast
from is_design.planning import PlanTask, ScheduleItem, critical_path_schedule

CORE_AGENT = "core"
CORE_SCOPE = "ВХ-1, ВХ-2, ВХ-3, ВХ-5"


@dataclass(frozen=True)
class CycleInput:
    tasks: list[PlanTask]
    cash_history: list[float]
    obligations: list[Obligation]
    project_due: date
    contract_deadline: date
    load_by_member: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class CycleResult:
    schedule: list[ScheduleItem]
    project_length_days: int
    forecast: list[ForecastPoint]
    preliminary: bool
    findings: list[Finding]


def run_cycle(gate: ConsentGate, connection: str, now: datetime, today: date,
              data: CycleInput, horizon: int = 3) -> CycleResult:
    """Запускает цикл только при действующем согласии на доступ ядра к данным подключения."""
    gate.check(connection, CORE_AGENT, CORE_SCOPE, now)
    schedule, length = critical_path_schedule(data.tasks)
    forecast, preliminary = holt_forecast(data.cash_history, horizon)
    findings = (check_obligations(data.obligations, today)
                + check_deadline(data.project_due, data.contract_deadline)
                + check_cash(forecast)
                + check_load(data.load_by_member))
    return CycleResult(schedule, length, forecast, preliminary, findings)
