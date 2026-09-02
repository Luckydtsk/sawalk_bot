"""
Импорт тренажёров с листа «Тренажеры» в puzzle (is_graffiti=True) и photo_answer/.

Колонка A — номер (1–9), колонка B — эталонное фото тренажёра.

Запуск:
  python scripts/import_trainers_from_xlsx.py
  python scripts/import_trainers_from_xlsx.py "/path/to/загадки савок.xlsx"
"""
from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import create_engine, delete
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.config import settings  # noqa: E402
from domain.models import Puzzle  # noqa: E402

DEFAULT_XLSX = Path.home() / "Downloads" / "загадки савок.xlsx"
PHOTO_ANSWER_DIR = ROOT / settings.puzzle_answer_photo_path
TRAINER_COUNT = 9
TRAINER_WEIGHT = 1

NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


@dataclass
class SheetImage:
    row: int
    col: int
    data: bytes
    ext: str


def _extract_trainers_images(xlsx_path: Path) -> dict[int, SheetImage]:
    images_by_row: dict[int, SheetImage] = {}
    with zipfile.ZipFile(xlsx_path) as z:
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {rel.get("Id"): rel.get("Target") for rel in rels.findall("rel:Relationship", NS)}

        wb = ET.fromstring(z.read("xl/workbook.xml"))
        sheet_rid = None
        for sheet in wb.findall(".//main:sheet", NS):
            if sheet.get("name") == "Тренажеры":
                sheet_rid = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                break
        if sheet_rid is None:
            raise ValueError('Лист "Тренажеры" не найден в Excel')

        sheet_path = "xl/" + rid_to_target[sheet_rid].lstrip("/")
        sheet_rels_path = sheet_path.replace("worksheets/", "worksheets/_rels/").replace(".xml", ".xml.rels")
        drawing = None
        if sheet_rels_path in z.namelist():
            srels = ET.fromstring(z.read(sheet_rels_path))
            for rel in srels.findall("rel:Relationship", NS):
                if "drawing" in rel.get("Target", ""):
                    drawing = "xl/drawings/" + rel.get("Target").split("/")[-1]

        if not drawing or drawing not in z.namelist():
            raise ValueError("На листе «Тренажеры» нет изображений")

        dr = ET.fromstring(z.read(drawing))
        dr_rels_path = drawing.replace("drawings/", "drawings/_rels/") + ".rels"
        emb: dict[str, str] = {}
        if dr_rels_path in z.namelist():
            dr_rels = ET.fromstring(z.read(dr_rels_path))
            for rel in dr_rels.findall("rel:Relationship", NS):
                if "image" in rel.get("Type", ""):
                    emb[rel.get("Id")] = rel.get("Target").replace("../", "xl/")

        for anchor in list(dr.findall(".//xdr:twoCellAnchor", NS)) + list(dr.findall(".//xdr:oneCellAnchor", NS)):
            from_el = anchor.find("xdr:from", NS)
            if from_el is None:
                continue
            row = int(from_el.find("xdr:row", NS).text) + 1
            col = int(from_el.find("xdr:col", NS).text) + 1
            if col != 2:
                continue
            blip = anchor.find(".//a:blip", NS)
            if blip is None:
                continue
            rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            media_path = emb.get(rid or "")
            if not media_path or media_path not in z.namelist():
                continue
            data = z.read(media_path)
            ext = Path(media_path).suffix.lower()
            if ext == ".bin" and data[:8] == b"\x89PNG\r\n\x1a\n":
                ext = ".png"
            images_by_row[row] = SheetImage(row=row, col=col, data=data, ext=ext)

    return images_by_row


def import_trainers(xlsx_path: Path) -> None:
    if not xlsx_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {xlsx_path}")

    images_by_row = _extract_trainers_images(xlsx_path)
    if len(images_by_row) < TRAINER_COUNT:
        raise ValueError(f"Ожидалось {TRAINER_COUNT} фото, найдено {len(images_by_row)}")

    PHOTO_ANSWER_DIR.mkdir(parents=True, exist_ok=True)
    for n in range(1, TRAINER_COUNT + 1):
        image = images_by_row.get(n)
        if image is None:
            raise ValueError(f"Нет фото для тренажёра №{n} (строка {n}, колонка B)")

        ext = ".jpg" if image.ext in {".jpg", ".jpeg"} else ".png"
        path = PHOTO_ANSWER_DIR / f"answer_{n}_0_1{ext}"
        path.write_bytes(image.data)

    url = URL.create(
        drivername="postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_pass,
        host=settings.db_host,
        port=int(settings.db_port),
        database=settings.db_name,
    )
    engine = create_engine(url)
    Session = sessionmaker(bind=engine)

    puzzle_rows = []
    for n in range(1, TRAINER_COUNT + 1):
        puzzle_rows.append(
            {
                "text": f"Найдите и сфотографируйте тренажёр №{n}.",
                "answer": f"Тренажёр №{n}",
                "hint_text": "",
                "puzzle_number": n,
                "is_hint_contains_photo": False,
                "is_hint_contains_text": False,
                "is_contributor": False,
                "is_graffiti": True,
                "is_bereal": False,
                "weight": TRAINER_WEIGHT,
            }
        )

    with Session() as session:
        session.execute(delete(Puzzle).where(Puzzle.is_graffiti.is_(True)))
        for row in puzzle_rows:
            session.add(Puzzle(**row))
        session.commit()

    print(f"Импортировано тренажёров: {TRAINER_COUNT}")
    print(f"Фото эталонов: {PHOTO_ANSWER_DIR}/answer_1_0_1.* … answer_{TRAINER_COUNT}_0_1.*")
    print(f"Записей в puzzle (is_graffiti=true): {TRAINER_COUNT}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Импорт тренажёров из Excel")
    parser.add_argument("xlsx", nargs="?", default=str(DEFAULT_XLSX))
    args = parser.parse_args()
    import_trainers(Path(args.xlsx).expanduser())


if __name__ == "__main__":
    main()
