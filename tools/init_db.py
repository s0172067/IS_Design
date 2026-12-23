"""Создает схему ИС в базе, указанной в переменной окружения IS_DESIGN_DSN.

    py -3.12 tools\\init_db.py            # создать таблицы
    py -3.12 tools\\init_db.py --reset    # пересоздать схему public (удаляет данные!)
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from is_design.db import connect, init_schema  # noqa: E402

if __name__ == "__main__":
    conn = connect()
    if "--reset" in sys.argv:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
        conn.commit()
    init_schema(conn)
    print("схема создана")
    conn.close()
