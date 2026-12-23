"""F4: прогноз денежного потока методом Хольта (линейный тренд с экспоненциальным сглаживанием)."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

ALPHA = 0.3
BETA = 0.1
Z_80 = 1.28
MIN_HISTORY_MONTHS = 6


@dataclass(frozen=True)
class ForecastPoint:
    month: int
    expected: float
    low: float
    high: float


def holt_forecast(series: list[float], horizon: int,
                  alpha: float = ALPHA, beta: float = BETA,
                  z: float = Z_80) -> tuple[list[ForecastPoint], bool]:
    """Прогноз на horizon периодов вперед.

    l_t = alpha * y_t + (1 - alpha) * (l_{t-1} + b_{t-1})
    b_t = beta * (l_t - l_{t-1}) + (1 - beta) * b_{t-1}
    y^_{t+h} = l_t + h * b_t,  интервал: y^ +- z * RMSE * sqrt(h)
    Возвращает прогноз и признак предварительности (истории меньше 6 месяцев).
    """
    if len(series) < 2:
        raise ValueError("at least two observations are required")
    if horizon < 1:
        raise ValueError("horizon must be positive")

    level = series[0]
    trend = series[1] - series[0]
    squared_errors: list[float] = []
    for y in series[1:]:
        predicted = level + trend
        squared_errors.append((y - predicted) ** 2)
        new_level = alpha * y + (1 - alpha) * (level + trend)
        trend = beta * (new_level - level) + (1 - beta) * trend
        level = new_level

    rmse = sqrt(sum(squared_errors) / len(squared_errors))
    points = []
    for h in range(1, horizon + 1):
        expected = level + h * trend
        half_width = z * rmse * sqrt(h)
        points.append(ForecastPoint(h, expected, expected - half_width, expected + half_width))
    return points, len(series) < MIN_HISTORY_MONTHS
