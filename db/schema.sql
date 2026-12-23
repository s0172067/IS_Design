-- Физическая модель ИС «Мультиагентная система для планирования организации малого бизнеса»
-- СУБД: PostgreSQL 18. Сгенерировано из src/is_design/schema_spec.py.
-- Клиент: Заказчик или внутренний продукт
CREATE TABLE client (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(200) NOT NULL,
    inn varchar(12) UNIQUE,
    contact varchar(200),
    is_internal boolean NOT NULL DEFAULT false
);

-- Договор: Договор с клиентом (ВХ-4)
CREATE TABLE contract (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id bigint NOT NULL REFERENCES client(id),
    number varchar(50) NOT NULL UNIQUE,
    amount numeric(14,2) NOT NULL CHECK (amount >= 0),
    currency char(3) NOT NULL DEFAULT 'RUB',
    signed_on date NOT NULL,
    deadline date NOT NULL,
    payment_terms varchar(200),
    CHECK (deadline >= signed_on)
);

-- Обязательство: Обязательство по договору или внутренний срок (ВХ-6)
CREATE TABLE obligation (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id bigint REFERENCES contract(id),
    description varchar(300) NOT NULL,
    due_date date NOT NULL,
    responsible varchar(100),
    status varchar(20) NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done'))
);

-- Проект: Проект разработки (ВХ-1)
CREATE TABLE project (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code varchar(20) NOT NULL UNIQUE,
    name varchar(200) NOT NULL,
    client_id bigint NOT NULL REFERENCES client(id),
    contract_id bigint REFERENCES contract(id),
    start_date date NOT NULL,
    due_date date NOT NULL,
    budget numeric(14,2) NOT NULL CHECK (budget >= 0),
    labor_hours numeric(8,1) NOT NULL CHECK (labor_hours >= 0),
    status varchar(20) NOT NULL DEFAULT 'plan' CHECK (status IN ('plan', 'in_progress', 'done', 'paused')),
    CHECK (due_date >= start_date)
);

-- Исполнитель: Сотрудник или подрядчик команды
CREATE TABLE member (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name varchar(150) NOT NULL,
    role varchar(50) NOT NULL,
    capacity_h_week numeric(4,1) NOT NULL DEFAULT 40 CHECK (capacity_h_week BETWEEN 0 AND 60),
    is_active boolean NOT NULL DEFAULT true
);

-- Задача: Задача проекта (ВХ-2)
CREATE TABLE task (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES project(id),
    title varchar(200) NOT NULL,
    status varchar(20) NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'doing', 'done', 'blocked')),
    assignee_id bigint REFERENCES member(id),
    estimate_h numeric(6,1) NOT NULL CHECK (estimate_h >= 0),
    due_date date,
    external_id varchar(64) UNIQUE
);

-- Зависимость задач: Связь «предшественник — последователь» для сетевого графика (F3)
CREATE TABLE task_dependency (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    predecessor_id bigint NOT NULL REFERENCES task(id),
    successor_id bigint NOT NULL REFERENCES task(id),
    UNIQUE (predecessor_id, successor_id),
    CHECK (predecessor_id <> successor_id)
);

-- Табель: Отметка о затраченном времени (ВХ-3)
CREATE TABLE time_entry (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id bigint NOT NULL REFERENCES member(id),
    task_id bigint REFERENCES task(id),
    work_date date NOT NULL,
    hours numeric(4,1) NOT NULL CHECK (hours > 0 AND hours <= 24),
    UNIQUE (member_id, task_id, work_date)
);

-- Статья затрат и доходов: Плановая или фактическая операция по проекту (ВХ-4)
CREATE TABLE finance_item (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint REFERENCES project(id),
    kind varchar(10) NOT NULL CHECK (kind IN ('income', 'expense')),
    category varchar(100) NOT NULL,
    amount numeric(14,2) NOT NULL CHECK (amount >= 0),
    planned_date date NOT NULL,
    fact_date date
);

-- Банковская операция: Строка выписки банка (ВХ-5)
CREATE TABLE bank_transaction (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account varchar(50) NOT NULL,
    posted_on date NOT NULL,
    amount numeric(14,2) NOT NULL,
    purpose varchar(300),
    finance_item_id bigint REFERENCES finance_item(id),
    external_id varchar(64) NOT NULL UNIQUE
);

-- Прогноз денежного потока: Результат прогноза F4 (ВЫ-2)
CREATE TABLE cashflow_forecast (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint REFERENCES project(id),
    horizon_months smallint NOT NULL CHECK (horizon_months BETWEEN 1 AND 12),
    period_start date NOT NULL,
    expected numeric(14,2) NOT NULL,
    low numeric(14,2) NOT NULL,
    high numeric(14,2) NOT NULL,
    method varchar(50) NOT NULL DEFAULT 'Holt',
    is_preliminary boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (low <= expected AND expected <= high)
);

-- Риск: Риск проекта с оценками вероятности и существенности (ВЫ-3)
CREATE TABLE risk (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES project(id),
    description varchar(300) NOT NULL,
    category varchar(1) NOT NULL CHECK (category IN ('R', 'S', 'A')),
    probability smallint NOT NULL CHECK (probability BETWEEN 1 AND 3),
    impact smallint NOT NULL CHECK (impact BETWEEN 1 AND 3),
    mitigation varchar(300)
);

-- Сценарий: Вариант развития, сформированный F5 и оцененный F6
CREATE TABLE scenario (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint REFERENCES project(id),
    title varchar(200) NOT NULL,
    assumptions text,
    score numeric(5,4) CHECK (score BETWEEN 0 AND 1),
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Решение: Решение владельца по плану или сценарию
CREATE TABLE decision (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scenario_id bigint REFERENCES scenario(id),
    decided_by varchar(100) NOT NULL,
    decided_at timestamptz NOT NULL DEFAULT now(),
    outcome varchar(20) NOT NULL CHECK (outcome IN ('approved', 'rejected', 'modified')),
    comment text
);

-- Подключение: Внешний инструмент, подключенный через менеджер подключений (MCP)
CREATE TABLE connection (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(100) NOT NULL UNIQUE,
    kind varchar(20) NOT NULL CHECK (kind IN ('tracker', 'spreadsheet', 'bank', 'accounting', 'other')),
    endpoint varchar(300) NOT NULL,
    secret_ref varchar(100),
    is_enabled boolean NOT NULL DEFAULT true
);

-- Согласие: Явное согласие владельца на доступ агента к данным подключения (F2)
CREATE TABLE consent (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    connection_id bigint NOT NULL REFERENCES connection(id),
    agent varchar(20) NOT NULL CHECK (agent IN ('core', 'creative', 'analytical', 'compliance')),
    scope varchar(200) NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT now(),
    granted_by varchar(100),
    granted_at timestamptz,
    expires_at timestamptz,
    revoked_at timestamptz,
    CHECK (expires_at IS NULL OR granted_at IS NULL OR expires_at > granted_at)
);

-- Журнал событий: Неизменяемый журнал действий и решений (ВЫ-5)
CREATE TABLE audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at timestamptz NOT NULL DEFAULT now(),
    actor varchar(100) NOT NULL,
    action varchar(50) NOT NULL,
    entity_name varchar(50) NOT NULL,
    entity_id bigint,
    details jsonb
);

CREATE OR REPLACE FUNCTION audit_log_readonly() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_log_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_readonly();
