import os
import sys
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from is_design.db import DSN_ENV, Database, DbAuditLog, DbConsentStore, connect, init_schema  # noqa: E402
from is_design.consent import ConsentError, ConsentGate  # noqa: E402
from is_design.cycle import CORE_SCOPE, run_cycle_db  # noqa: E402

try:
    import psycopg
    from psycopg import sql
except ImportError:  # pragma: no cover
    psycopg = None

NOW = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)
TODAY = date(2027, 1, 10)


@unittest.skipUnless(os.environ.get(DSN_ENV) and psycopg, f"нужна переменная {DSN_ENV}")
class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = "is_test_" + uuid.uuid4().hex[:8]
        cls.conn = connect()
        cls.conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cls.schema)))
        cls.conn.commit()
        cls.conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cls.schema)))
        init_schema(cls.conn)
        cls.db = Database(cls.conn)

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(cls.schema)))
        cls.conn.commit()
        cls.conn.close()

    def test_risks_and_scenarios(self):
        from is_design.scenarios import Lever, Metrics, generate_variants, score_variants
        client = self.db.insert("client", name="Риски")
        project = self.db.insert("project", code=f"R-{self.schema}", name="Риски", client_id=client,
                                 start_date=date(2027, 1, 1), due_date=date(2027, 6, 1),
                                 budget=100000, labor_hours=100)
        self.db.insert("risk", project_id=project, description="уход ключевого разработчика",
                       category="R", probability=2, impact=3)
        risks = self.db.load_risks(project)
        self.assertEqual(len(risks), 1)
        self.assertEqual(risks[0].level, "высокий")
        variants = score_variants(generate_variants(
            Metrics(days=60, cost=1000000, risk=6, load=0.9),
            [Lever("найм", delta_days=-10, delta_cost=300000, delta_load=-0.3),
             Lever("новое направление", delta_days=15, delta_cost=100000, delta_risk=2, delta_load=0.4)]))
        self.db.save_scenarios(project, variants)
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM scenario WHERE project_id = %s", (project,))
            self.assertEqual(cur.fetchone()[0], len(variants))

    def test_schema_has_17_tables(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = %s "
                        "AND table_type = 'BASE TABLE'", (self.schema,))
            self.assertEqual(cur.fetchone()[0], 17)

    def test_audit_log_is_append_only(self):
        audit = DbAuditLog(self.db)
        audit.record(NOW, "тест", "probe", "consent", None)
        with self.assertRaises(psycopg.Error):
            self.conn.execute("UPDATE audit_log SET actor = 'чужой' WHERE action = 'probe'")
        self.conn.rollback()
        with self.assertRaises(psycopg.Error):
            self.conn.execute("DELETE FROM audit_log WHERE action = 'probe'")
        self.conn.rollback()

    def _ensure_connection(self, name, kind):
        with self.conn.cursor() as cur:
            cur.execute("SELECT 1 FROM connection WHERE name = %s", (name,))
            if cur.fetchone() is None:
                self.db.insert("connection", name=name, kind=kind, endpoint=f"https://{name}.example")

    def test_consent_gate_over_database(self):
        self._ensure_connection("tracker", "tracker")
        gate = ConsentGate(DbAuditLog(self.db), DbConsentStore(self.db))
        consent = gate.request("tracker", "core", CORE_SCOPE, NOW)
        with self.assertRaises(ConsentError):
            gate.check("tracker", "core", CORE_SCOPE, NOW)
        gate.grant(consent.id, "владелец", NOW + timedelta(days=7), NOW)
        gate.check("tracker", "core", CORE_SCOPE, NOW)
        with self.assertRaises(ConsentError):
            gate.check("tracker", "creative", CORE_SCOPE, NOW)
        gate.revoke(consent.id, "владелец", NOW)
        with self.assertRaises(ConsentError):
            gate.check("tracker", "core", CORE_SCOPE, NOW)
        actions = [e.action for e in DbAuditLog(self.db).events]
        self.assertIn("access_allowed", actions)
        self.assertIn("access_denied", actions)

    def test_cycle_reads_database_and_saves_forecast(self):
        client = self.db.insert("client", name="Заказчик")
        contract = self.db.insert("contract", client_id=client, number="Д-1", amount=500000,
                                  signed_on=date(2026, 9, 1), deadline=date(2027, 4, 1))
        project = self.db.insert("project", code="PRJ-1", name="Приложение", client_id=client,
                                 contract_id=contract, start_date=date(2026, 10, 1),
                                 due_date=date(2027, 3, 1), budget=500000, labor_hours=400)
        anna = self.db.insert("member", full_name="Анна", role="разработчик", capacity_h_week=40)
        t1 = self.db.insert("task", project_id=project, title="Каркас", estimate_h=16, assignee_id=anna)
        t2 = self.db.insert("task", project_id=project, title="Экраны", estimate_h=8, assignee_id=anna)
        self.db.insert("task_dependency", predecessor_id=t1, successor_id=t2)
        self.db.insert("time_entry", member_id=anna, task_id=t1, work_date=date(2027, 1, 11), hours=24)
        self.db.insert("time_entry", member_id=anna, task_id=t1, work_date=date(2027, 1, 12), hours=21)
        fin = self.db.insert("finance_item", project_id=project, kind="income", category="оплата",
                             amount=100000, planned_date=date(2027, 1, 1))
        for month in range(1, 9):
            self.db.insert("bank_transaction", account="0001", posted_on=date(2026, month + 1 if month < 12 else 1, 5),
                           amount=100000 + 7000 * month - 2000 * (month % 3), finance_item_id=fin,
                           external_id=f"op-{self.schema}-{month}")
        self.db.insert("obligation", description="квартальный отчет", due_date=date(2027, 1, 5), status="open")
        self._ensure_connection("tracker", "tracker")

        gate = ConsentGate(DbAuditLog(self.db), DbConsentStore(self.db))
        with self.assertRaises(ConsentError):
            run_cycle_db(self.db, gate, "tracker", NOW, TODAY, project, date(2027, 1, 11))

        consent = gate.request("tracker", "core", CORE_SCOPE, NOW)
        gate.grant(consent.id, "владелец", NOW + timedelta(days=7), NOW)
        result = run_cycle_db(self.db, gate, "tracker", NOW, TODAY, project, date(2027, 1, 11))

        self.assertEqual(result.project_length_days, 3)
        codes = sorted(f.code for f in result.findings)
        self.assertIn("OBL1", codes)
        self.assertIn("LOAD1", codes)
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM cashflow_forecast WHERE project_id = %s", (project,))
            self.assertEqual(cur.fetchone()[0], 3)


if __name__ == "__main__":
    unittest.main()
