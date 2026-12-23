"""F3: сетевое планирование (метод критического пути) и расчет загрузки."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil

HOURS_PER_DAY = 8


@dataclass(frozen=True)
class PlanTask:
    id: int
    estimate_h: float
    predecessors: tuple[int, ...] = ()


@dataclass(frozen=True)
class ScheduleItem:
    task_id: int
    es: int
    ef: int
    ls: int
    lf: int

    @property
    def slack(self) -> int:
        return self.ls - self.es

    @property
    def critical(self) -> bool:
        return self.slack == 0


def duration_days(estimate_h: float) -> int:
    """Длительность задачи в рабочих днях: d = ceil(t / 8)."""
    if estimate_h < 0:
        raise ValueError("estimate must be non-negative")
    return ceil(estimate_h / HOURS_PER_DAY)


def topological_order(tasks: list[PlanTask]) -> list[int]:
    indegree = {t.id: 0 for t in tasks}
    successors: dict[int, list[int]] = {t.id: [] for t in tasks}
    for task in tasks:
        for pred in task.predecessors:
            if pred not in indegree:
                raise ValueError(f"unknown predecessor {pred} for task {task.id}")
            indegree[task.id] += 1
            successors[pred].append(task.id)
    queue = sorted(i for i, d in indegree.items() if d == 0)
    order: list[int] = []
    while queue:
        current = queue.pop(0)
        order.append(current)
        for nxt in successors[current]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
        queue.sort()
    if len(order) != len(tasks):
        raise ValueError("cycle in task dependencies")
    return order


def critical_path_schedule(tasks: list[PlanTask]) -> tuple[list[ScheduleItem], int]:
    """Возвращает график и длительность проекта в днях.

    ES_i = max(EF_j), j — предшественники i; EF_i = ES_i + d_i;
    LF_i = min(LS_k), k — последователи i (для конечных задач LF_i = T); LS_i = LF_i - d_i.
    """
    by_id = {t.id: t for t in tasks}
    order = topological_order(tasks)
    duration = {t.id: duration_days(t.estimate_h) for t in tasks}
    successors: dict[int, list[int]] = {t.id: [] for t in tasks}
    for task in tasks:
        for pred in task.predecessors:
            successors[pred].append(task.id)

    es: dict[int, int] = {}
    ef: dict[int, int] = {}
    for i in order:
        es[i] = max((ef[p] for p in by_id[i].predecessors), default=0)
        ef[i] = es[i] + duration[i]
    project_length = max(ef.values(), default=0)

    lf: dict[int, int] = {}
    ls: dict[int, int] = {}
    for i in reversed(order):
        lf[i] = min((ls[s] for s in successors[i]), default=project_length)
        ls[i] = lf[i] - duration[i]

    schedule = [ScheduleItem(i, es[i], ef[i], ls[i], lf[i]) for i in order]
    return schedule, project_length


def load_ratio(hours: float, capacity_h: float) -> float:
    """Коэффициент загрузки за период: L = H / C."""
    if capacity_h <= 0:
        raise ValueError("capacity must be positive")
    return hours / capacity_h


def is_overloaded(hours: float, capacity_h: float) -> bool:
    return load_ratio(hours, capacity_h) > 1.0
