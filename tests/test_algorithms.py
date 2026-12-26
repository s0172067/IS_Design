import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from is_design.compliance import Obligation, check_cash, check_deadline, check_load, check_obligations  # noqa: E402
from is_design.consolidation import TimeRow, deduplicate, discrepancies  # noqa: E402
from is_design.forecast import holt_forecast  # noqa: E402
from is_design.planning import PlanTask, critical_path_schedule, duration_days, is_overloaded  # noqa: E402
from is_design.scenarios import (Lever, Metrics, RiskItem, generate_variants, rank_risks,  # noqa: E402
                                 risk_level, score_variants)


class PlanningTests(unittest.TestCase):
    def test_duration_is_ceiling_of_hours_per_day(self):
        self.assertEqual(duration_days(0), 0)
        self.assertEqual(duration_days(8), 1)
        self.assertEqual(duration_days(9), 2)

    def test_critical_path_and_slack(self):
        # 1 (16 ч, 2 д) -> 2 (8 ч, 1 д) -> 4 (8 ч, 1 д)
        # 1 -> 3 (32 ч, 4 д) -> 4; критический путь 1-3-4 длиной 6 дней
        tasks = [
            PlanTask(1, 16),
            PlanTask(2, 8, (1,)),
            PlanTask(3, 32, (1,)),
            PlanTask(4, 8, (2, 3)),
        ]
        schedule, length = critical_path_schedule(tasks)
        by_id = {s.task_id: s for s in schedule}
        self.assertEqual(length, 2 + 4 + 1)
        self.assertTrue(by_id[1].critical)
        self.assertTrue(by_id[3].critical)
        self.assertTrue(by_id[4].critical)
        self.assertFalse(by_id[2].critical)
        self.assertEqual(by_id[2].slack, 3)

    def test_cycle_is_rejected(self):
        with self.assertRaises(ValueError):
            critical_path_schedule([PlanTask(1, 8, (2,)), PlanTask(2, 8, (1,))])

    def test_overload(self):
        self.assertTrue(is_overloaded(45, 40))
        self.assertFalse(is_overloaded(40, 40))


class ForecastTests(unittest.TestCase):
    def test_linear_series_is_followed(self):
        series = [100.0 + 10 * t for t in range(8)]
        points, preliminary = holt_forecast(series, horizon=3)
        self.assertFalse(preliminary)
        self.assertAlmostEqual(points[0].expected, 180.0, delta=1.0)
        self.assertEqual(points[0].low, points[0].expected)

    def test_noisy_series_gives_interval(self):
        series = [100.0, 112.0, 119.0, 133.0, 138.0, 152.0, 158.0, 171.0]
        points, _ = holt_forecast(series, horizon=3)
        self.assertLess(points[0].low, points[0].expected)
        self.assertGreater(points[0].high, points[0].expected)
        self.assertGreater(points[2].high - points[2].low, points[0].high - points[0].low)

    def test_short_history_is_preliminary(self):
        _, preliminary = holt_forecast([10.0, 12.0, 11.0], horizon=2)
        self.assertTrue(preliminary)

    def test_needs_two_points(self):
        with self.assertRaises(ValueError):
            holt_forecast([10.0], horizon=1)


class ScenarioTests(unittest.TestCase):
    def test_variants_are_limited(self):
        base = Metrics(days=60, cost=1_000_000, risk=6, load=0.9)
        levers = [Lever(f"L{i}", delta_days=-1) for i in range(5)]
        variants = generate_variants(base, levers, limit=10)
        self.assertEqual(len(variants), 10)
        self.assertEqual(variants[0].levers, ())

    def test_scores_are_in_unit_interval_and_sorted(self):
        base = Metrics(days=60, cost=1_000_000, risk=6, load=0.9)
        levers = [Lever("hire", delta_days=-10, delta_cost=300_000, delta_load=-0.3),
                  Lever("new_product", delta_days=15, delta_cost=100_000, delta_risk=2, delta_load=0.4)]
        scored = score_variants(generate_variants(base, levers))
        self.assertTrue(all(0.0 <= v.score <= 1.0 for v in scored))
        self.assertEqual(scored, sorted(scored, key=lambda v: v.score, reverse=True))

    def test_risk_matrix_matches_lab7_map(self):
        self.assertEqual(risk_level(1, 1), "низкий")
        self.assertEqual(risk_level(2, 2), "средний")
        self.assertEqual(risk_level(3, 3), "высокий")
        self.assertEqual(risk_level(3, 1), "средний")

    def test_risk_ranking_by_probability_then_impact(self):
        risks = [RiskItem("a", 2, 3), RiskItem("b", 3, 1), RiskItem("c", 3, 2)]
        self.assertEqual([r.description for r in rank_risks(risks)], ["c", "b", "a"])


class ComplianceTests(unittest.TestCase):
    def test_overdue_obligation_is_error(self):
        findings = check_obligations([Obligation(1, "отчет", date(2027, 1, 10))], date(2027, 1, 15))
        self.assertEqual([f.code for f in findings], ["OBL1"])

    def test_done_obligation_is_not_reported(self):
        findings = check_obligations([Obligation(1, "отчет", date(2027, 1, 10), "done")], date(2027, 2, 1))
        self.assertEqual(findings, [])

    def test_deadline_after_contract(self):
        self.assertEqual(check_deadline(date(2027, 5, 1), date(2027, 4, 1))[0].code, "DL1")
        self.assertEqual(check_deadline(date(2027, 3, 1), date(2027, 4, 1)), [])

    def test_cash_gap_and_overload(self):
        from is_design.forecast import ForecastPoint
        self.assertEqual(check_cash([ForecastPoint(1, 50, -10, 90)])[0].code, "CASH1")
        self.assertEqual(check_load({"Анна": 1.2, "Иван": 0.8})[0].code, "LOAD1")


class ConsolidationTests(unittest.TestCase):
    def test_duplicates_removed_and_discrepancy_found(self):
        rows = [
            TimeRow("r1", "Анна", "T-1", date(2027, 1, 5), 6),
            TimeRow("r1", "Анна", "T-1", date(2027, 1, 5), 6),
            TimeRow("r2", "Иван", "T-1", date(2027, 1, 6), 8),
        ]
        kept, dropped = deduplicate(rows)
        self.assertEqual((len(kept), dropped), (2, 1))
        found = discrepancies({"T-1": 10}, kept)
        self.assertEqual(found[0].spent_h, 14)


class HorizonTests(unittest.TestCase):
    def test_horizon_limits(self):
        from is_design.cycle import _checked_horizon
        self.assertEqual(_checked_horizon(3), 3)
        with self.assertRaises(ValueError):
            _checked_horizon(13)
        with self.assertRaises(ValueError):
            _checked_horizon(0)


if __name__ == "__main__":
    unittest.main()
