"""
Импорт загадок из Excel «загадки савок.xlsx» в таблицу puzzle и эталонные фото в photo_answer/.

Колонки листа «Обычные »: номер | текст | ответ | подсказка | вес
Колонки листа «Партнёрские»: номер | текст | ответ | вес

Запуск из корня проекта:
  python scripts/import_puzzles_from_xlsx.py
  python scripts/import_puzzles_from_xlsx.py "/path/to/file.xlsx"
"""
from __future__ import annotations

import argparse
import shutil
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

DEFAULT_XLSX = Path.home() / "Downloads" / "загадки савок.xlsx"
PHOTO_ANSWER_DIR = ROOT / settings.puzzle_answer_photo_path
PHOTO_HINT_DIR = ROOT / settings.puzzle_photo_path

NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


@dataclass
class SheetImage:
    row: int  # 1-based, как в Excel
    col: int  # 1-based
    data: bytes
    ext: str


def _sheet_name_map(wb_names: list[str]) -> dict[str, str]:
    result = {}
    for name in wb_names:
        key = name.strip().lower()
        if key.startswith("обыч"):
            result["standart"] = name
        elif key.startswith("парт"):
            result["contributor"] = name
    return result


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
            images.append(SheetImage(row=row, col=col, data=data, ext=ext))

    return images


def _cell_str(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def _cell_int(value, default: int = 2) -> int:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return default
    return int(value)


def _images_by_row(images: list[SheetImage]) -> dict[int, list[SheetImage]]:
    grouped: dict[int, list[SheetImage]] = {}
    for img in images:
        grouped.setdefault(img.row, []).append(img)
    for row in grouped:
        grouped[row].sort(key=lambda x: (x.col, x.ext))
    return grouped


def _save_answer_photo(
    puzzle_number: int,
    is_contributor: bool,
    is_graffiti: bool,
    image: SheetImage,
) -> Path:
    PHOTO_ANSWER_DIR.mkdir(parents=True, exist_ok=True)
    ext = ".jpg" if image.ext in {".jpg", ".jpeg"} else ".png"
    name = f"answer_{puzzle_number}_{int(is_contributor)}_{int(is_graffiti)}{ext}"
    path = PHOTO_ANSWER_DIR / name
    path.write_bytes(image.data)
    return path


def _save_hint_photo(puzzle_number: int, is_contributor: bool, image: SheetImage, index: int) -> Path:
    PHOTO_HINT_DIR.mkdir(parents=True, exist_ok=True)
    ext = ".jpg" if image.ext in {".jpg", ".jpeg"} else ".png"
    name = f"hint_{puzzle_number}_{index}_{int(is_contributor)}{ext}"
    path = PHOTO_HINT_DIR / name
    path.write_bytes(image.data)
    return path


def _is_trainer_or_bereal_answer_photo(path: Path) -> bool:
    """Эталоны тренажёров (graffiti=1) и бирила не трогаем при импорте обычных загадок."""
    stem = path.stem
    if stem.startswith("answer_bereal_"):
        return True
    parts = stem.split("_")
    return len(parts) >= 4 and parts[0] == "answer" and parts[-1] == "1"


def _pick_answer_image(row_images: list[SheetImage]) -> SheetImage | None:
    if not row_images:
        return None
    # Эталон обычно в правых колонках (E/F)
    for img in sorted(row_images, key=lambda x: (-x.col, x.ext)):
        if img.col >= 5:
            return img
    return row_images[-1]


def _hint_images(row_images: list[SheetImage], answer: SheetImage | None) -> list[SheetImage]:
    hints = [img for img in row_images if answer is None or img is not answer]
    hints = [img for img in hints if img.col < 5]
    return hints


def _read_puzzle_rows(df: pd.DataFrame, *, contributor: bool) -> list[dict]:
    rows: list[dict] = []
    for _, row in df.iterrows():
        if pd.isna(row.iloc[0]):
            continue
        puzzle_number = int(row.iloc[0])
        text = _cell_str(row.iloc[1])
        answer = _cell_str(row.iloc[2])
        if contributor:
            hint = ""
            weight = _cell_int(row.iloc[3] if len(row) > 3 else None)
        else:
            hint = _cell_str(row.iloc[3] if len(row) > 3 else None)
            weight = _cell_int(row.iloc[4] if len(row) > 4 else None)

        if not text and not answer:
            continue

        rows.append(
            {
                "puzzle_number": puzzle_number,
                "text": text or f"[загадка №{puzzle_number}]",
                "answer": answer or "[уточните ответ в Excel]",
                "hint_text": hint,
                "weight": weight,
                "is_contributor": contributor,
                "is_graffiti": False,
                "is_bereal": False,
            }
        )
    return rows


def import_from_xlsx(xlsx_path: Path, *, clear_existing: bool = True) -> None:
    if not xlsx_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {xlsx_path}")

    xl = pd.ExcelFile(xlsx_path)
    sheet_map = _sheet_name_map(xl.sheet_names)

    missing = [k for k in ("standart", "contributor") if k not in sheet_map]
    if missing:
        raise ValueError(f"В файле нет листов: {missing}. Найдены: {xl.sheet_names}")

    standart_df = pd.read_excel(xlsx_path, sheet_name=sheet_map["standart"], header=None)
    contributor_df = pd.read_excel(xlsx_path, sheet_name=sheet_map["contributor"], header=None)

    standart_images = _images_by_row(_extract_sheet_images(xlsx_path, sheet_map["standart"]))
    contributor_images = _images_by_row(_extract_sheet_images(xlsx_path, sheet_map["contributor"]))

    puzzle_rows = _read_puzzle_rows(standart_df, contributor=False)
    puzzle_rows.extend(_read_puzzle_rows(contributor_df, contributor=True))

    if clear_existing:
        if PHOTO_ANSWER_DIR.exists():
            for path in PHOTO_ANSWER_DIR.glob("answer_*"):
                if _is_trainer_or_bereal_answer_photo(path):
                    continue
                path.unlink()
        if PHOTO_HINT_DIR.exists():
            for path in PHOTO_HINT_DIR.glob("hint_*"):
                path.unlink()

    saved_answers = 0
    saved_hints = 0

    for puzzle in puzzle_rows:
        images = contributor_images if puzzle["is_contributor"] else standart_images
        row_images = images.get(puzzle["puzzle_number"], [])
        answer_img = _pick_answer_image(row_images)
        if answer_img is not None:
            _save_answer_photo(
                puzzle["puzzle_number"],
                puzzle["is_contributor"],
                puzzle["is_graffiti"],
                answer_img,
            )
            saved_answers += 1

        for idx, hint_img in enumerate(_hint_images(row_images, answer_img), start=1):
            _save_hint_photo(puzzle["puzzle_number"], puzzle["is_contributor"], hint_img, idx)
            saved_hints += 1

        puzzle["is_hint_contains_photo"] = any(
            _hint_images(row_images, answer_img)
        )
        puzzle["is_hint_contains_text"] = bool(puzzle["hint_text"])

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

    with Session() as session:
        if clear_existing:
            session.execute(delete(Puzzle).where(Puzzle.is_graffiti.is_(False)))
        for row in puzzle_rows:
            session.add(Puzzle(**row))
        session.commit()

    standart_count = max(
        (p["puzzle_number"] for p in puzzle_rows if not p["is_contributor"]),
        default=0,
    )
    contributor_count = max(
        (p["puzzle_number"] for p in puzzle_rows if p["is_contributor"]),
        default=0,
    )

    print(f"Файл: {xlsx_path}")
    print(f"Загадок в БД: {len(puzzle_rows)} (обычных: {len(standart_df)}, партнёрских: {len(contributor_df)})")
    print(f"Эталонных фото в {PHOTO_ANSWER_DIR.name}/: {saved_answers}")
    print(f"Фото подсказок в {PHOTO_HINT_DIR.name}/: {saved_hints}")
    print(
        f"Рекомендуется в .env или config: standart_puzzle_count={standart_count}, "
        f"contributor_puzzle_count={contributor_count}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Импорт загадок из Excel в БД Sawalk")
    parser.add_argument("xlsx", nargs="?", default=str(DEFAULT_XLSX), help="Путь к .xlsx")
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Не удалять старые puzzle и фото перед импортом",
    )
    args = parser.parse_args()
    import_from_xlsx(Path(args.xlsx).expanduser(), clear_existing=not args.no_clear)


if __name__ == "__main__":
    main()
