import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from is_design.compliance import Obligation  # noqa: E402
from is_design.consent import AuditLog, ConsentError, ConsentGate  # noqa: E402
from is_design.cycle import CORE_SCOPE, CycleInput, run_cycle  # noqa: E402
from is_design.planning import PlanTask  # noqa: E402

NOW = datetime(2027, 1, 10, 9, 0)


class ConsentTests(unittest.TestCase):
    def setUp(self):
        self.audit = AuditLog()
        self.gate = ConsentGate(self.audit)

    def test_access_denied_until_granted(self):
        consent = self.gate.request("tracker", "core", CORE_SCOPE, NOW)
        self.assertEqual(consent.state(NOW), "запрошено")
        with self.assertRaises(ConsentError):
            self.gate.check("tracker", "core", CORE_SCOPE, NOW)
        self.gate.grant(consent.id, "владелец", NOW + timedelta(days=7), NOW)
        self.gate.check("tracker", "core", CORE_SCOPE, NOW)

    def test_access_denied_after_expiry_and_revocation(self):
        consent = self.gate.request("tracker", "core", CORE_SCOPE, NOW)
        self.gate.grant(consent.id, "владелец", NOW + timedelta(days=1), NOW)
        later = NOW + timedelta(days=2)
        self.assertEqual(consent.state(later), "истекло")
        with self.assertRaises(ConsentError):
            self.gate.check("tracker", "core", CORE_SCOPE, later)

        consent2 = self.gate.request("bank", "compliance", "ВХ-5", NOW)
        self.gate.grant(consent2.id, "владелец", NOW + timedelta(days=7), NOW)
        self.gate.revoke(consent2.id, "владелец", NOW)
        self.assertEqual(consent2.state(NOW), "отозвано")

    def test_every_decision_is_audited(self):
        consent = self.gate.request("tracker", "core", CORE_SCOPE, NOW)
        self.gate.grant(consent.id, "владелец", NOW + timedelta(days=7), NOW)
        self.gate.check("tracker", "core", CORE_SCOPE, NOW)
        with self.assertRaises(ConsentError):
            self.gate.check("tracker", "creative", CORE_SCOPE, NOW)
        actions = [e.action for e in self.audit.events]
        self.assertEqual(actions, ["consent_requested", "consent_granted", "access_allowed", "access_denied"])


class CycleTests(unittest.TestCase):
    def test_cycle_runs_only_with_consent(self):
        audit = AuditLog()
        gate = ConsentGate(audit)
        data = CycleInput(
            tasks=[PlanTask(1, 16), PlanTask(2, 8, (1,))],
            cash_history=[100.0, 110.0, 120.0, 125.0, 135.0, 140.0, 150.0, 160.0],
            obligations=[Obligation(1, "отчет за квартал", date(2027, 1, 5))],
            project_due=date(2027, 3, 1),
            contract_deadline=date(2027, 4, 1),
            load_by_member={"Анна": 1.1},
        )
        with self.assertRaises(ConsentError):
            run_cycle(gate, "tracker", NOW, date(2027, 1, 10), data)

        consent = gate.request("tracker", "core", CORE_SCOPE, NOW)
        gate.grant(consent.id, "владелец", NOW + timedelta(days=7), NOW)
        result = run_cycle(gate, "tracker", NOW, date(2027, 1, 10), data)
        self.assertEqual(result.project_length_days, 3)
        codes = sorted(f.code for f in result.findings)
        self.assertEqual(codes, ["LOAD1", "OBL1"])


class ShortHistoryTests(unittest.TestCase):
    def test_short_history_gives_warning_instead_of_error(self):
        audit = AuditLog()
        gate = ConsentGate(audit)
        consent = gate.request("tracker", "core", CORE_SCOPE, NOW)
        gate.grant(consent.id, "владелец", NOW + timedelta(days=7), NOW)
        data = CycleInput(tasks=[PlanTask(1, 8)], cash_history=[100.0],
                          obligations=[], project_due=date(2027, 3, 1),
                          contract_deadline=date(2027, 4, 1))
        result = run_cycle(gate, "tracker", NOW, date(2027, 1, 10), data)
        self.assertEqual(result.forecast, [])
        self.assertTrue(result.preliminary)
        self.assertEqual([f.code for f in result.findings], ["CASH0"])


if __name__ == "__main__":
    unittest.main()
