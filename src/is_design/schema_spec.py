"""Спецификация физической модели данных (PostgreSQL 18).

Из этой спецификации генерируются db/schema.sql и таблицы описания
в отчете лабораторной работы №5, поэтому документ и база не расходятся.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Col:
    name: str
    ptype: str
    null: bool = True
    check: str | None = None
    default: str | None = None
    note: str = ""
    fk: str | None = None
    unique: bool = False


@dataclass(frozen=True)
class Table:
    name: str
    entity: str
    description: str
    cols: tuple[Col, ...]
    unique_together: tuple[tuple[str, ...], ...] = ()
    checks: tuple[str, ...] = ()


PK = Col("id", "bigint", null=False, note="ключ (identity)")

STATUS_PLAN = ("plan", "in_progress", "done", "paused")

TABLES: tuple[Table, ...] = (
    Table("client", "Клиент", "Заказчик или внутренний продукт",
          (PK,
           Col("name", "varchar(200)", null=False, note="наименование"),
           Col("inn", "varchar(12)", unique=True, note="ИНН, при наличии"),
           Col("contact", "varchar(200)", note="контакт; персональные данные (ФЗ-152)"),
           Col("is_internal", "boolean", null=False, default="false", note="внутренний продукт")),
          ),
    Table("contract", "Договор", "Договор с клиентом (ВХ-4)",
          (PK,
           Col("client_id", "bigint", null=False, fk="client.id"),
           Col("number", "varchar(50)", null=False, unique=True, note="номер договора"),
           Col("amount", "numeric(14,2)", null=False, check="amount >= 0", note="сумма, руб."),
           Col("currency", "char(3)", null=False, default="'RUB'", note="код валюты"),
           Col("signed_on", "date", null=False, note="дата подписания"),
           Col("deadline", "date", null=False, note="срок сдачи по договору"),
           Col("payment_terms", "varchar(200)", note="условия оплаты")),
          checks=("deadline >= signed_on",)),
    Table("obligation", "Обязательство", "Обязательство по договору или внутренний срок (ВХ-6)",
          (PK,
           Col("contract_id", "bigint", fk="contract.id", note="договор, если обязательство договорное"),
           Col("description", "varchar(300)", null=False, note="содержание обязательства"),
           Col("due_date", "date", null=False, note="срок исполнения"),
           Col("responsible", "varchar(100)", note="ответственный"),
           Col("status", "varchar(20)", null=False, default="'open'",
               check="status IN ('open', 'done')", note="просрочка вычисляется, не хранится")),
          ),
    Table("project", "Проект", "Проект разработки (ВХ-1)",
          (PK,
           Col("code", "varchar(20)", null=False, unique=True, note="код проекта"),
           Col("name", "varchar(200)", null=False, note="наименование"),
           Col("client_id", "bigint", null=False, fk="client.id"),
           Col("contract_id", "bigint", fk="contract.id"),
           Col("start_date", "date", null=False, note="плановое начало"),
           Col("due_date", "date", null=False, note="плановая сдача"),
           Col("budget", "numeric(14,2)", null=False, check="budget >= 0", note="бюджет, руб."),
           Col("labor_hours", "numeric(8,1)", null=False, check="labor_hours >= 0", note="трудоемкость, ч"),
           Col("status", "varchar(20)", null=False, default="'plan'",
               check="status IN ('plan', 'in_progress', 'done', 'paused')")),
          checks=("due_date >= start_date",)),
    Table("member", "Исполнитель", "Сотрудник или подрядчик команды",
          (PK,
           Col("full_name", "varchar(150)", null=False, note="ФИО"),
           Col("role", "varchar(50)", null=False, note="роль в команде"),
           Col("capacity_h_week", "numeric(4,1)", null=False, default="40",
               check="capacity_h_week BETWEEN 0 AND 60", note="доступный фонд, ч/нед."),
           Col("is_active", "boolean", null=False, default="true", note="участвует в планировании")),
          ),
    Table("task", "Задача", "Задача проекта (ВХ-2)",
          (PK,
           Col("project_id", "bigint", null=False, fk="project.id"),
           Col("title", "varchar(200)", null=False, note="наименование"),
           Col("status", "varchar(20)", null=False, default="'todo'",
               check="status IN ('todo', 'doing', 'done', 'blocked')"),
           Col("assignee_id", "bigint", fk="member.id", note="исполнитель"),
           Col("estimate_h", "numeric(6,1)", null=False, check="estimate_h >= 0", note="оценка, ч"),
           Col("due_date", "date", note="срок"),
           Col("external_id", "varchar(64)", unique=True, note="идентификатор в трекере (для сверки)")),
          ),
    Table("task_dependency", "Зависимость задач", "Связь «предшественник — последователь» для сетевого графика (F3)",
          (PK,
           Col("predecessor_id", "bigint", null=False, fk="task.id"),
           Col("successor_id", "bigint", null=False, fk="task.id")),
          unique_together=(("predecessor_id", "successor_id"),),
          checks=("predecessor_id <> successor_id",)),
    Table("time_entry", "Табель", "Отметка о затраченном времени (ВХ-3)",
          (PK,
           Col("member_id", "bigint", null=False, fk="member.id"),
           Col("task_id", "bigint", fk="task.id"),
           Col("work_date", "date", null=False, note="дата работы"),
           Col("hours", "numeric(4,1)", null=False, check="hours > 0 AND hours <= 24", note="часы")),
          unique_together=(("member_id", "task_id", "work_date"),)),
    Table("finance_item", "Статья затрат и доходов", "Плановая или фактическая операция по проекту (ВХ-4)",
          (PK,
           Col("project_id", "bigint", fk="project.id"),
           Col("kind", "varchar(10)", null=False, check="kind IN ('income', 'expense')"),
           Col("category", "varchar(100)", null=False, note="статья"),
           Col("amount", "numeric(14,2)", null=False, check="amount >= 0", note="сумма, руб."),
           Col("planned_date", "date", null=False, note="плановая дата"),
           Col("fact_date", "date", note="фактическая дата")),
          ),
    Table("bank_transaction", "Банковская операция", "Строка выписки банка (ВХ-5)",
          (PK,
           Col("account", "varchar(50)", null=False, note="счет"),
           Col("posted_on", "date", null=False, note="дата операции"),
           Col("amount", "numeric(14,2)", null=False, note="сумма со знаком, руб."),
           Col("purpose", "varchar(300)", note="назначение платежа"),
           Col("finance_item_id", "bigint", fk="finance_item.id"),
           Col("external_id", "varchar(64)", null=False, unique=True, note="идентификатор операции банка")),
          ),
    Table("cashflow_forecast", "Прогноз денежного потока", "Результат прогноза F4 (ВЫ-2)",
          (PK,
           Col("project_id", "bigint", fk="project.id"),
           Col("horizon_months", "smallint", null=False, check="horizon_months BETWEEN 1 AND 12"),
           Col("period_start", "date", null=False, note="начало периода прогноза"),
           Col("expected", "numeric(14,2)", null=False, note="ожидаемое значение, руб."),
           Col("low", "numeric(14,2)", null=False, note="нижняя граница, руб."),
           Col("high", "numeric(14,2)", null=False, note="верхняя граница, руб."),
           Col("method", "varchar(50)", null=False, default="'Holt'", note="метод"),
           Col("is_preliminary", "boolean", null=False, default="false", note="истории меньше 6 месяцев"),
           Col("created_at", "timestamptz", null=False, default="now()", note="момент расчета")),
          checks=("low <= expected AND expected <= high",)),
    Table("risk", "Риск", "Риск проекта с оценками вероятности и существенности (ВЫ-3)",
          (PK,
           Col("project_id", "bigint", null=False, fk="project.id"),
           Col("description", "varchar(300)", null=False, note="описание риска"),
           Col("category", "varchar(1)", null=False, check="category IN ('R', 'S', 'A')",
               note="R — разработки, S — системный, A — применения (лаб. 7)"),
           Col("probability", "smallint", null=False, check="probability BETWEEN 1 AND 3", note="балл 1–3"),
           Col("impact", "smallint", null=False, check="impact BETWEEN 1 AND 3", note="балл 1–3"),
           Col("mitigation", "varchar(300)", note="превентивное мероприятие")),
          ),
    Table("scenario", "Сценарий", "Вариант развития, сформированный F5 и оцененный F6",
          (PK,
           Col("project_id", "bigint", fk="project.id"),
           Col("title", "varchar(200)", null=False, note="наименование варианта"),
           Col("assumptions", "text", note="допущения"),
           Col("score", "numeric(5,4)", check="score BETWEEN 0 AND 1", note="итоговая оценка F6"),
           Col("created_at", "timestamptz", null=False, default="now()", note="момент создания")),
          ),
    Table("decision", "Решение", "Решение владельца по плану или сценарию",
          (PK,
           Col("scenario_id", "bigint", fk="scenario.id", note="сценарий, если решение относится к нему"),
           Col("decided_by", "varchar(100)", null=False, note="кто принял решение"),
           Col("decided_at", "timestamptz", null=False, default="now()", note="момент решения"),
           Col("outcome", "varchar(20)", null=False,
               check="outcome IN ('approved', 'rejected', 'modified')"),
           Col("comment", "text", note="комментарий владельца")),
          ),
    Table("connection", "Подключение", "Внешний инструмент, подключенный через менеджер подключений (MCP)",
          (PK,
           Col("name", "varchar(100)", null=False, unique=True, note="название подключения"),
           Col("kind", "varchar(20)", null=False,
               check="kind IN ('tracker', 'spreadsheet', 'bank', 'accounting', 'other')"),
           Col("endpoint", "varchar(300)", null=False, note="адрес сервиса без учетных данных"),
           Col("secret_ref", "varchar(100)", note="ссылка на секрет в хранилище, сам секрет не хранится"),
           Col("is_enabled", "boolean", null=False, default="true")),
          ),
    Table("consent", "Согласие", "Явное согласие владельца на доступ агента к данным подключения (F2)",
          (PK,
           Col("connection_id", "bigint", null=False, fk="connection.id"),
           Col("agent", "varchar(20)", null=False,
               check="agent IN ('core', 'creative', 'analytical', 'compliance')",
               note="ядро, творческий, аналитический или комплаенс-агент"),
           Col("scope", "varchar(200)", null=False, note="перечень разрешенных данных"),
           Col("requested_at", "timestamptz", null=False, default="now()", note="момент запроса"),
           Col("granted_by", "varchar(100)", note="кто выдал согласие"),
           Col("granted_at", "timestamptz", note="момент выдачи"),
           Col("expires_at", "timestamptz", note="срок действия"),
           Col("revoked_at", "timestamptz", note="момент отзыва")),
          checks=("expires_at IS NULL OR granted_at IS NULL OR expires_at > granted_at",)),
    Table("audit_log", "Журнал событий", "Неизменяемый журнал действий и решений (ВЫ-5)",
          (PK,
           Col("occurred_at", "timestamptz", null=False, default="now()", note="момент события"),
           Col("actor", "varchar(100)", null=False, note="кто или какой агент выполнил действие"),
           Col("action", "varchar(50)", null=False, note="действие"),
           Col("entity_name", "varchar(50)", null=False, note="имя сущности"),
           Col("entity_id", "bigint", note="идентификатор записи"),
           Col("details", "jsonb", note="подробности события")),
          ),
)

EXTRA_SQL = (
    "CREATE OR REPLACE FUNCTION audit_log_readonly() RETURNS trigger AS $$\n"
    "BEGIN\n"
    "    RAISE EXCEPTION 'audit_log is append-only';\n"
    "END;\n"
    "$$ LANGUAGE plpgsql;",
    "CREATE TRIGGER audit_log_no_update_delete\n"
    "    BEFORE UPDATE OR DELETE ON audit_log\n"
    "    FOR EACH ROW EXECUTE FUNCTION audit_log_readonly();",
)
