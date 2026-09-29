"""
Таблица баллов САВОК: команды × загадки, галки и формула Excel.

Запуск из корня проекта:
  python scripts/export_db_to_xlsx.py
  python scripts/export_db_to_xlsx.py ~/Desktop/баллы.xlsx
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.services.score_grid import export_score_grid  # noqa: E402


def main() -> None:
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    parser = argparse.ArgumentParser(description="Таблица баллов САВОК в Excel")
    parser.add_argument(
        "xlsx",
        nargs="?",
        default=str(ROOT / "exports" / f"sawalk_scores_{stamp}.xlsx"),
        help="Куда сохранить .xlsx",
    )
    args = parser.parse_args()
    path = export_score_grid(Path(args.xlsx).expanduser())
    print(f"Готово: {path}")
    print("Лист «Баллы»: ИСТИНА/ЛОЖЬ из списка, формула считает как бот, колонка «Из БД» — контроль.")
    print("Кликни ячейку с галочкой и выбери ИСТИНА или ЛОЖЬ — сумма пересчитается сама.")


if __name__ == "__main__":
    main()
