"""F5: генерация вариантов развития; F6: оценка вариантов и карта рисков."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

MAX_VARIANTS = 10

WEIGHTS = {"days": 0.30, "cost": 0.30, "risk": 0.25, "load": 0.15}

RISK_LEVELS = {
    (1, 1): "низкий", (1, 2): "низкий", (2, 1): "низкий",
    (1, 3): "средний", (2, 2): "средний", (3, 1): "средний",
    (2, 3): "высокий", (3, 2): "высокий", (3, 3): "высокий",
}


@dataclass(frozen=True)
class Lever:
    """Управленческое воздействие: изменение срока, стоимости, риска и загрузки."""
    name: str
    delta_days: int = 0
    delta_cost: float = 0.0
    delta_risk: int = 0
    delta_load: float = 0.0


@dataclass(frozen=True)
class Metrics:
    days: int
    cost: float
    risk: int
    load: float


@dataclass(frozen=True)
class Variant:
    levers: tuple[str, ...]
    metrics: Metrics
    score: float = 0.0


def generate_variants(base: Metrics, levers: list[Lever], limit: int = MAX_VARIANTS) -> list[Variant]:
    """Все сочетания воздействий (от меньшего числа к большему), не более limit вариантов."""
    variants: list[Variant] = []
    for size in range(len(levers) + 1):
        for combo in combinations(levers, size):
            metrics = Metrics(
                days=base.days + sum(l.delta_days for l in combo),
                cost=base.cost + sum(l.delta_cost for l in combo),
                risk=base.risk + sum(l.delta_risk for l in combo),
                load=base.load + sum(l.delta_load for l in combo),
            )
            variants.append(Variant(tuple(l.name for l in combo), metrics))
            if len(variants) == limit:
                return variants
    return variants


def score_variants(variants: list[Variant]) -> list[Variant]:
    """Оценка F6: S = sum w_k * (1 - n_k), n_k — нормированное значение критерия (0 — лучшее).

    Критерии: срок, стоимость, суммарный риск, максимальная загрузка.
    Возвращает варианты, отсортированные по убыванию оценки.
    """
    if not variants:
        return []

    def normalized(values: list[float]) -> list[float]:
        low, high = min(values), max(values)
        if high == low:
            return [0.0 for _ in values]
        return [(v - low) / (high - low) for v in values]

    columns = {
        "days": normalized([v.metrics.days for v in variants]),
        "cost": normalized([v.metrics.cost for v in variants]),
        "risk": normalized([v.metrics.risk for v in variants]),
        "load": normalized([v.metrics.load for v in variants]),
    }
    scored = []
    for idx, variant in enumerate(variants):
        score = sum(WEIGHTS[k] * (1 - columns[k][idx]) for k in WEIGHTS)
        scored.append(Variant(variant.levers, variant.metrics, round(score, 4)))
    return sorted(scored, key=lambda v: v.score, reverse=True)


@dataclass(frozen=True)
class RiskItem:
    description: str
    probability: int
    impact: int

    @property
    def level(self) -> str:
        return risk_level(self.probability, self.impact)


def risk_level(probability: int, impact: int) -> str:
    """Уровень риска по карте 3×3 (вероятность и существенность — баллы 1–3)."""
    if probability not in (1, 2, 3) or impact not in (1, 2, 3):
        raise ValueError("probability and impact must be 1, 2 or 3")
    return RISK_LEVELS[(probability, impact)]


def rank_risks(risks: list[RiskItem]) -> list[RiskItem]:
    """Ранжирование: сначала по вероятности, затем по существенности (по убыванию)."""
    return sorted(risks, key=lambda r: (r.probability, r.impact), reverse=True)
