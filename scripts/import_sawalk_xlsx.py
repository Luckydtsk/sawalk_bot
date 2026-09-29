"""
Импорт загадок САВОК из файла вида «Загадки.xlsx»:

  лист «ФИНАЛ»: обычные, затем после пустой строки партнёрские
    A — номер, B — текст, E — ответ, F — подсказка, картинка напротив строки (колонка F/G)
  лист «граффити»: A — номер, картинка напротив

Запуск из корня проекта:
  python scripts/import_sawalk_xlsx.py
  python scripts/import_sawalk_xlsx.py "/Users/denispershin/Downloads/Загадки.xlsx"
"""
from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, delete
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.config import settings  # noqa: E402
from domain.models import Puzzle  # noqa: E402

DEFAULT_XLSX = Path.home() / "Downloads" / "Загадки.xlsx"
PHOTO_ANSWER_DIR = ROOT / settings.puzzle_answer_photo_path
DIFFICULTY_WEIGHT = {"легкая": 1, "средняя": 2, "сложная": 3}
GRAFFITI_WEIGHT = 1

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
    row_off: int
    data: bytes
    ext: str


def _cell_str(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def _weight_from_difficulty(value) -> int:
    key = _cell_str(value).casefold()
    return DIFFICULTY_WEIGHT.get(key, 2)


def _extract_sheet_images(xlsx_path: Path, sheet_xml_name: str) -> list[SheetImage]:
    images: list[SheetImage] = []
    with zipfile.ZipFile(xlsx_path) as z:
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rid_to_target = {rel.get("Id"): rel.get("Target") for rel in rels.findall("rel:Relationship", NS)}

        wb = ET.fromstring(z.read("xl/workbook.xml"))
        sheet_rid = None
        for sheet in wb.findall(".//main:sheet", NS):
            if sheet.get("name") == sheet_xml_name:
                sheet_rid = sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                break
        if not sheet_rid:
            return images

        sheet_path = "xl/" + rid_to_target[sheet_rid].lstrip("/")
        sheet_rels_path = sheet_path.replace("worksheets/", "worksheets/_rels/").replace(".xml", ".xml.rels")
        drawing = None
        if sheet_rels_path in z.namelist():
            srels = ET.fromstring(z.read(sheet_rels_path))
            for rel in srels.findall("rel:Relationship", NS):
                if "drawing" in rel.get("Target", ""):
                    drawing = "xl/drawings/" + rel.get("Target").split("/")[-1]

        if not drawing or drawing not in z.namelist():
            return images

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
            row_off_el = from_el.find("xdr:rowOff", NS)
            row_off = int(row_off_el.text) if row_off_el is not None and row_off_el.text else 0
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
            images.append(SheetImage(row=row, col=col, row_off=row_off, data=data, ext=ext))
    return images


def _images_by_row(images: list[SheetImage]) -> dict[int, list[SheetImage]]:
    grouped: dict[int, list[SheetImage]] = {}
    for img in images:
        grouped.setdefault(img.row, []).append(img)
    for row in grouped:
        grouped[row].sort(key=lambda item: (item.col, item.row_off))
    return grouped


def _save_answer_photo(puzzle_number: int, is_contributor: bool, is_graffiti: bool, image: SheetImage) -> Path:
    PHOTO_ANSWER_DIR.mkdir(parents=True, exist_ok=True)
    ext = ".jpg" if image.ext in {".jpg", ".jpeg"} else ".png"
    name = f"answer_{puzzle_number}_{int(is_contributor)}_{int(is_graffiti)}{ext}"
    path = PHOTO_ANSWER_DIR / name
    path.write_bytes(image.data)
    return path


def _read_final_puzzles(xlsx_path: Path) -> tuple[list[dict], dict[int, list[SheetImage]]]:
    df = pd.read_excel(xlsx_path, sheet_name="ФИНАЛ", header=None)
    images_by_row = _images_by_row(_extract_sheet_images(xlsx_path, "ФИНАЛ"))

    blocks: list[list[dict]] = []
    current: list[dict] = []
    for idx, row in df.iterrows():
        excel_row = int(idx) + 1
        number_raw = row.iloc[0] if len(row) else None
        text = _cell_str(row.iloc[1] if len(row) > 1 else None)
        if pd.isna(number_raw) or not text or str(number_raw).strip() == "№":
            if current:
                blocks.append(current)
                current = []
            continue
        current.append(
            {
                "excel_row": excel_row,
                "puzzle_number": int(number_raw),
                "text": text,
                "answer": _cell_str(row.iloc[4] if len(row) > 4 else None) or "[уточните ответ в Excel]",
                "hint_text": _cell_str(row.iloc[5] if len(row) > 5 else None),
                "weight": _weight_from_difficulty(row.iloc[2] if len(row) > 2 else None),
            }
        )
    if current:
        blocks.append(current)

    if not blocks:
        raise ValueError("На листе «ФИНАЛ» нет загадок")

    puzzles: list[dict] = []
    for block_index, block in enumerate(blocks):
        is_contributor = block_index > 0
        for item in block:
            puzzles.append(
                {
                    "text": item["text"],
                    "answer": item["answer"],
                    "hint_text": item["hint_text"],
                    "puzzle_number": item["puzzle_number"],
                    "is_hint_contains_photo": False,
                    "is_hint_contains_text": bool(item["hint_text"]),
                    "is_contributor": is_contributor,
                    "is_graffiti": False,
                    "is_bereal": False,
                    "weight": item["weight"],
                    "excel_row": item["excel_row"],
                }
            )
    return puzzles, images_by_row


def _read_graffiti(xlsx_path: Path) -> tuple[list[dict], list[SheetImage]]:
    df = pd.read_excel(xlsx_path, sheet_name="граффити", header=None)
    images = sorted(
        _extract_sheet_images(xlsx_path, "граффити"),
        key=lambda img: (img.row, img.row_off, img.col),
    )
    numbers: list[int] = []
    for _, row in df.iterrows():
        raw = row.iloc[0] if len(row) else None
        if pd.isna(raw):
            continue
        numbers.append(int(raw))
    if not numbers:
        raise ValueError("На листе «граффити» нет номеров")
    if len(images) < len(numbers):
        raise ValueError(f"Для граффити ожидалось {len(numbers)} фото, найдено {len(images)}")

    puzzles = []
    for number, image in zip(numbers, images, strict=False):
        puzzles.append(
            {
                "text": f"Найдите и сфотографируйте граффити №{number}.",
                "answer": f"Граффити №{number}",
                "hint_text": "",
                "puzzle_number": number,
                "is_hint_contains_photo": False,
                "is_hint_contains_text": False,
                "is_contributor": False,
                "is_graffiti": True,
                "is_bereal": False,
                "weight": GRAFFITI_WEIGHT,
                "image": image,
            }
        )
    return puzzles, images


def _engine():
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=settings.db_user,
        password=settings.db_pass,
        host=settings.db_host,
        port=int(settings.db_port),
        database=settings.db_name,
    )
    return create_engine(url)


def import_sawalk_xlsx(xlsx_path: Path) -> None:
    if not xlsx_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {xlsx_path}")

    puzzles, images_by_row = _read_final_puzzles(xlsx_path)
    graffiti, _graffiti_images = _read_graffiti(xlsx_path)

    PHOTO_ANSWER_DIR.mkdir(parents=True, exist_ok=True)
    for path in PHOTO_ANSWER_DIR.glob("answer_*"):
        if path.name.startswith("answer_bereal_"):
            continue
        path.unlink()

    missing_photos: list[str] = []
    saved = 0
    answer_images = sorted(
        [img for row_images in images_by_row.values() for img in row_images],
        key=lambda img: (img.row, img.row_off, img.col),
    )
    if len(answer_images) < len(puzzles):
        raise ValueError(
            f"На листе «ФИНАЛ» {len(puzzles)} загадок, а фото только {len(answer_images)}"
        )
    for puzzle, image in zip(puzzles, answer_images, strict=False):
        _save_answer_photo(
            puzzle["puzzle_number"],
            puzzle["is_contributor"],
            False,
            image,
        )
        saved += 1
        puzzle.pop("excel_row", None)

    for puzzle in graffiti:
        image = puzzle.pop("image")
        _save_answer_photo(puzzle["puzzle_number"], False, True, image)
        saved += 1

    engine = _engine()
    Session = sessionmaker(bind=engine)
    with Session() as session:
        session.execute(delete(Puzzle).where(Puzzle.is_bereal.is_(False)))
        for row in puzzles + graffiti:
            session.add(Puzzle(**row))
        session.commit()

    standart = [p for p in puzzles if not p["is_contributor"]]
    contributor = [p for p in puzzles if p["is_contributor"]]
    print(f"Файл: {xlsx_path}")
    print(f"Обычных: {len(standart)}, партнёрских: {len(contributor)}, граффити: {len(graffiti)}")
    print(f"Эталонных фото: {saved} → {PHOTO_ANSWER_DIR}/")
    if missing_photos:
        print("Нет картинки напротив: " + ", ".join(missing_photos))
    print(
        "В bot/config.py должно быть: "
        f"standart_puzzle_count={len(standart)}, "
        f"contributor_puzzle_count={len(contributor)}, "
        f"graffiti_puzzle_count={len(graffiti)}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Импорт загадок САВОК из Загадки.xlsx")
    parser.add_argument("xlsx", nargs="?", default=str(DEFAULT_XLSX), help="Путь к .xlsx")
    args = parser.parse_args()
    import_sawalk_xlsx(Path(args.xlsx).expanduser())


if __name__ == "__main__":
    main()
