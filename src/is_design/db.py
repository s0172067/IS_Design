"""Слой доступа к PostgreSQL.

Строка подключения берется из переменной окружения IS_DESIGN_DSN и не хранится в репозитории.
Пример: postgresql://user:password@localhost:5432/is_design
"""

from __future__ import annotations

import os
from datetime import date, datetime
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from is_design.compliance import Obligation
from is_design.consent import AuditEvent, Consent
from is_design.ddl import build_statements
from is_design.forecast import ForecastPoint
from is_design.planning import PlanTask
from is_design.scenarios import RiskItem, Variant

DSN_ENV = "IS_DESIGN_DSN"


def dsn_from_env() -> str:
    dsn = os.environ.get(DSN_ENV)
    if not dsn:
        raise RuntimeError(f"задайте строку подключения в переменной окружения {DSN_ENV}")
    return dsn


def connect(dsn: str | None = None, schema: str | None = None) -> psycopg.Connection:
    conn = psycopg.connect(dsn or dsn_from_env())
    if schema:
        conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
    return conn


def init_schema(conn: psycopg.Connection) -> None:
    """Создает таблицы, функцию и триггер журнала из спецификации."""
    for statement in build_statements():
        conn.execute(statement)
    conn.commit()


class Database:
    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn

    # ----- запись -----

    def insert(self, table: str, **values: Any) -> int:
        columns = list(values)
        query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
            sql.Identifier(table),
            sql.SQL(", ").join(sql.Identifier(c) for c in columns),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        )
        with self.conn.cursor() as cur:
            cur.execute(query, [values[c] for c in columns])
            new_id = cur.fetchone()[0]
        self.conn.commit()
        return new_id

    def save_forecast(self, project_id: int, points: list[ForecastPoint], preliminary: bool,
                      period_start: date) -> None:
        with self.conn.cursor() as cur:
            for p in points:
                cur.execute(
                    """INSERT INTO cashflow_forecast
                       (project_id, horizon_months, period_start, expected, low, high, method, is_preliminary)
                       VALUES (%s, %s, %s, %s, %s, %s, 'Holt', %s)""",
                    (project_id, p.month, period_start, round(p.expected, 2), round(p.low, 2),
                     round(p.high, 2), preliminary),
                )
        self.conn.commit()

    # ----- чтение -----

    def load_plan_tasks(self, project_id: int) -> list[PlanTask]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT id, estimate_h FROM task WHERE project_id = %s ORDER BY id", (project_id,))
            tasks = cur.fetchall()
            cur.execute(
                """SELECT d.successor_id, d.predecessor_id
                   FROM task_dependency d JOIN task t ON t.id = d.successor_id
                   WHERE t.project_id = %s""", (project_id,))
            preds: dict[int, list[int]] = {}
            for successor, predecessor in cur.fetchall():
                preds.setdefault(successor, []).append(predecessor)
        return [PlanTask(tid, float(est), tuple(preds.get(tid, ()))) for tid, est in tasks]

    def load_cash_history(self, project_id: int) -> list[float]:
        """Месячный чистый денежный поток по банковским операциям проекта."""
        with self.conn.cursor() as cur:
            cur.execute(
                """SELECT date_trunc('month', b.posted_on)::date AS month, SUM(b.amount)
                   FROM bank_transaction b JOIN finance_item f ON f.id = b.finance_item_id
                   WHERE f.project_id = %s
                   GROUP BY month ORDER BY month""", (project_id,))
            return [float(total) for _, total in cur.fetchall()]

    def load_obligations(self) -> list[Obligation]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT id, description, due_date, status FROM obligation ORDER BY due_date")
            return [Obligation(i, d, due, status) for i, d, due, status in cur.fetchall()]

    def load_project_deadlines(self, project_id: int) -> tuple[date, date]:
        """Плановая сдача проекта и срок договора (если договор не привязан, срок равен сдаче)."""
        with self.conn.cursor() as cur:
            cur.execute(
                """SELECT p.due_date, COALESCE(c.deadline, p.due_date)
                   FROM project p LEFT JOIN contract c ON c.id = p.contract_id
                   WHERE p.id = %s""", (project_id,))
            return cur.fetchone()

    def load_member_loads(self, week_start: date) -> dict[str, float]:
        """Коэффициент загрузки H / C за неделю, начинающуюся с week_start."""
        with self.conn.cursor() as cur:
            cur.execute(
                """SELECT m.full_name,
                          COALESCE(SUM(t.hours), 0) / NULLIF(m.capacity_h_week, 0)
                   FROM member m
                   LEFT JOIN time_entry t ON t.member_id = m.id
                        AND t.work_date >= %s AND t.work_date < %s + 7
                   WHERE m.is_active AND m.capacity_h_week > 0
                   GROUP BY m.id, m.full_name, m.capacity_h_week""", (week_start, week_start))
            return {name: float(load) for name, load in cur.fetchall() if load is not None}

    def load_risks(self, project_id: int) -> list[RiskItem]:
        with self.conn.cursor() as cur:
            cur.execute("SELECT description, probability, impact FROM risk WHERE project_id = %s "
                        "ORDER BY id", (project_id,))
            return [RiskItem(d, p, i) for d, p, i in cur.fetchall()]

    def save_scenarios(self, project_id: int, variants: list[Variant]) -> None:
        with self.conn.cursor() as cur:
            for v in variants:
                title = " + ".join(v.levers) if v.levers else "базовый вариант"
                cur.execute(
                    "INSERT INTO scenario (project_id, title, score) VALUES (%s, %s, %s)",
                    (project_id, title, v.score))
        self.conn.commit()

    def add_audit(self, occurred_at: datetime, actor: str, action: str, entity_name: str,
                  entity_id: int | None, details: dict[str, Any]) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO audit_log (occurred_at, actor, action, entity_name, entity_id, details)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (occurred_at, actor, action, entity_name, entity_id, Jsonb(details)))
        self.conn.commit()


class DbAuditLog:
    """Журнал событий в таблице audit_log (тот же интерфейс, что и AuditLog)."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def record(self, occurred_at: datetime, actor: str, action: str, entity_name: str,
               entity_id: int | None = None, **details: Any) -> AuditEvent:
        self._db.add_audit(occurred_at, actor, action, entity_name, entity_id, dict(details))
        return AuditEvent(occurred_at, actor, action, entity_name, entity_id, dict(details))

    @property
    def events(self) -> tuple[AuditEvent, ...]:
        with self._db.conn.cursor() as cur:
            cur.execute("SELECT occurred_at, actor, action, entity_name, entity_id, details "
                        "FROM audit_log ORDER BY id")
            return tuple(AuditEvent(*row) for row in cur.fetchall())


class DbConsentStore:
    """Согласия в таблице consent; подключение задается по имени."""

    def __init__(self, db: Database) -> None:
        self._db = db

    def _connection_id(self, name: str) -> int:
        with self._db.conn.cursor() as cur:
            cur.execute("SELECT id FROM connection WHERE name = %s", (name,))
            row = cur.fetchone()
        if row is None:
            raise KeyError(f"подключение «{name}» не найдено")
        return row[0]

    def new(self, connection: str, agent: str, scope: str, now: datetime) -> Consent:
        new_id = self._db.insert("consent", connection_id=self._connection_id(connection), agent=agent,
                                 scope=scope, requested_at=now)
        return Consent(new_id, connection, agent, scope, now)

    def _row_to_consent(self, row) -> Consent:
        cid, name, agent, scope, requested, granted_by, granted, expires, revoked = row
        return Consent(cid, name, agent, scope, requested, granted_by, granted, expires, revoked)

    _SELECT = ("SELECT c.id, n.name, c.agent, c.scope, c.requested_at, c.granted_by, "
               "c.granted_at, c.expires_at, c.revoked_at FROM consent c JOIN connection n ON n.id = c.connection_id")

    def get(self, consent_id: int) -> Consent:
        with self._db.conn.cursor() as cur:
            cur.execute(self._SELECT + " WHERE c.id = %s", (consent_id,))
            return self._row_to_consent(cur.fetchone())

    def update(self, consent: Consent) -> None:
        with self._db.conn.cursor() as cur:
            cur.execute(
                """UPDATE consent SET granted_by = %s, granted_at = %s, expires_at = %s, revoked_at = %s
                   WHERE id = %s""",
                (consent.granted_by, consent.granted_at, consent.expires_at, consent.revoked_at, consent.id))
        self._db.conn.commit()

    def all(self) -> list[Consent]:
        with self._db.conn.cursor() as cur:
            cur.execute(self._SELECT + " ORDER BY c.id")
            return [self._row_to_consent(r) for r in cur.fetchall()]
