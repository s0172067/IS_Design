"""Цикл планирования: последовательность функций F2 → F1 → F3 → F4 → F7."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from is_design.compliance import (Finding, Obligation, check_cash, check_deadline,
                                  check_history, check_load, check_obligations)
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


def _checked_horizon(horizon: int) -> int:
    """Горизонт прогноза в месяцах: допустимо от 1 до 12 (ограничение таблицы cashflow_forecast)."""
    if not 1 <= horizon <= 12:
        raise ValueError("horizon must be between 1 and 12 months")
    return horizon


def run_cycle(gate: ConsentGate, connection: str, now: datetime, today: date,
              data: CycleInput, horizon: int = 3) -> CycleResult:
    """Запускает цикл только при действующем согласии на доступ ядра к данным подключения."""
    gate.check(connection, CORE_AGENT, CORE_SCOPE, now)
    schedule, length = critical_path_schedule(data.tasks)
    if len(data.cash_history) >= 2:
        forecast, preliminary = holt_forecast(data.cash_history, _checked_horizon(horizon))
    else:
        forecast, preliminary = [], True
    findings = (check_obligations(data.obligations, today)
                + check_deadline(data.project_due, data.contract_deadline)
                + check_cash(forecast)
                + check_history(len(data.cash_history))
                + check_load(data.load_by_member))
    return CycleResult(schedule, length, forecast, preliminary, findings)


def run_cycle_db(db, gate: ConsentGate, connection: str, now: datetime, today: date,
                 project_id: int, week_start: date, horizon: int = 3) -> CycleResult:
    """Цикл над данными PostgreSQL: читает задачи, денежный поток, обязательства и загрузку,
    выполняет расчеты и сохраняет прогноз в cashflow_forecast."""
    project_due, contract_deadline = db.load_project_deadlines(project_id)
    data = CycleInput(
        tasks=db.load_plan_tasks(project_id),
        cash_history=db.load_cash_history(project_id),
        obligations=db.load_obligations(),
        project_due=project_due,
        contract_deadline=contract_deadline,
        load_by_member=db.load_member_loads(week_start),
    )
    result = run_cycle(gate, connection, now, today, data, horizon)
    db.save_forecast(project_id, result.forecast, result.preliminary, today.replace(day=1))
    return result
