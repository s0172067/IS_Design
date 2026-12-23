"""Записывает db/schema.sql из спецификации src/is_design/schema_spec.py."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from is_design.ddl import build_ddl  # noqa: E402

if __name__ == "__main__":
    target = ROOT / "db" / "schema.sql"
    target.parent.mkdir(exist_ok=True)
    target.write_text(build_ddl(), encoding="utf-8")
    print(f"written {target}")
