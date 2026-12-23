"""Генерация DDL-скрипта PostgreSQL из спецификации schema_spec."""

from __future__ import annotations

from is_design.schema_spec import EXTRA_SQL, TABLES, Table


def _column_sql(col) -> str:
    parts = [f"    {col.name} {col.ptype}"]
    if col.name == "id" and col.ptype == "bigint":
        parts.append("GENERATED ALWAYS AS IDENTITY PRIMARY KEY")
        return " ".join(parts)
    if not col.null:
        parts.append("NOT NULL")
    if col.default is not None:
        parts.append(f"DEFAULT {col.default}")
    if col.unique:
        parts.append("UNIQUE")
    if col.fk:
        ref_table, ref_col = col.fk.split(".")
        parts.append(f"REFERENCES {ref_table}({ref_col})")
    if col.check:
        parts.append(f"CHECK ({col.check})")
    return " ".join(parts)


def table_sql(table: Table) -> str:
    lines = [_column_sql(c) for c in table.cols]
    for cols in table.unique_together:
        lines.append(f"    UNIQUE ({', '.join(cols)})")
    for expr in table.checks:
        lines.append(f"    CHECK ({expr})")
    body = ",\n".join(lines)
    return (f"-- {table.entity}: {table.description}\n"
            f"CREATE TABLE {table.name} (\n{body}\n);")


def build_statements(tables: tuple[Table, ...] = TABLES) -> list[str]:
    """Отдельные SQL-операторы схемы; выполняются по одному."""
    return [table_sql(t) for t in tables] + list(EXTRA_SQL)


def build_ddl(tables: tuple[Table, ...] = TABLES) -> str:
    header = ("-- Физическая модель ИС «Мультиагентная система для планирования организации малого бизнеса»\n"
              "-- СУБД: PostgreSQL. Сгенерировано из src/is_design/schema_spec.py.\n")
    return header + "\n\n".join(build_statements(tables)) + "\n"
