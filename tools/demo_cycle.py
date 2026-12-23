"""Демонстрация: заполняет базу примерными данными проекта «Демо» и запускает цикл планирования.

    py -3.12 tools\\demo_cycle.py

Строка подключения берется из переменной IS_DESIGN_DSN. Повторный запуск не дублирует данные.
"""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from is_design.consent import ConsentGate  # noqa: E402
from is_design.cycle import CORE_SCOPE, run_cycle_db  # noqa: E402
from is_design.db import Database, DbAuditLog, DbConsentStore, connect  # noqa: E402

NOW = datetime(2027, 1, 10, 9, 0, tzinfo=timezone.utc)
TODAY = date(2027, 1, 10)


def seed(db: Database) -> int:
    with db.conn.cursor() as cur:
        cur.execute("SELECT id FROM project WHERE code = 'DEMO-1'")
        row = cur.fetchone()
    if row:
        return row[0]
    client = db.insert("client", name="Демо-заказчик", is_internal=False)
    contract = db.insert("contract", client_id=client, number="Д-DEMO-1", amount=500000,
                         signed_on=date(2026, 9, 1), deadline=date(2027, 4, 1))
    project = db.insert("project", code="DEMO-1", name="Демо-приложение", client_id=client,
                        contract_id=contract, start_date=date(2026, 10, 1), due_date=date(2027, 3, 1),
                        budget=500000, labor_hours=400)
    anna = db.insert("member", full_name="Анна", role="разработчик", capacity_h_week=40)
    ivan = db.insert("member", full_name="Иван", role="дизайнер", capacity_h_week=40)
    t1 = db.insert("task", project_id=project, title="Каркас приложения", estimate_h=16, assignee_id=anna,
                   external_id="DEMO-T1")
    t2 = db.insert("task", project_id=project, title="Экраны", estimate_h=8, assignee_id=anna,
                   external_id="DEMO-T2")
    t3 = db.insert("task", project_id=project, title="Макеты", estimate_h=24, assignee_id=ivan,
                   external_id="DEMO-T3")
    db.insert("task_dependency", predecessor_id=t1, successor_id=t2)
    db.insert("task_dependency", predecessor_id=t3, successor_id=t2)
    db.insert("time_entry", member_id=anna, task_id=t1, work_date=date(2027, 1, 11), hours=24)
    db.insert("time_entry", member_id=anna, task_id=t1, work_date=date(2027, 1, 12), hours=21)
    fin = db.insert("finance_item", project_id=project, kind="income", category="оплата этапа",
                    amount=100000, planned_date=date(2027, 1, 1))
    for month in range(1, 9):
        db.insert("bank_transaction", account="40702", posted_on=date(2026, month + 1 if month < 12 else 1, 5),
                  amount=100000 + 7000 * month - 2000 * (month % 3), finance_item_id=fin,
                  external_id=f"DEMO-OP-{month}")
    db.insert("obligation", description="квартальный отчет заказчику", due_date=date(2027, 1, 5), status="open")
    return project


def ensure_connection(db: Database, name: str, kind: str) -> None:
    with db.conn.cursor() as cur:
        cur.execute("SELECT 1 FROM connection WHERE name = %s", (name,))
        if cur.fetchone() is None:
            db.insert("connection", name=name, kind=kind, endpoint=f"https://{name}.example")


if __name__ == "__main__":
    conn = connect()
    db = Database(conn)
    project = seed(db)
    ensure_connection(db, "tracker", "tracker")
    gate = ConsentGate(DbAuditLog(db), DbConsentStore(db))
    consent = gate.request("tracker", "core", CORE_SCOPE, NOW)
    gate.grant(consent.id, "владелец", NOW + timedelta(days=7), NOW)
    result = run_cycle_db(db, gate, "tracker", NOW, TODAY, project, date(2027, 1, 11))
    print(f"длина проекта: {result.project_length_days} дн.")
    print("критический путь:", [s.task_id for s in result.schedule if s.critical])
    for p in result.forecast:
        print(f"прогноз, месяц +{p.month}: {p.expected:,.0f} руб. [{p.low:,.0f}; {p.high:,.0f}]")
    print("предварительный прогноз:", result.preliminary)
    for f in result.findings:
        print(f"[{f.severity}] {f.code}: {f.message}")
    conn.close()
