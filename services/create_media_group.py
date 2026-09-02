from pathlib import Path

from telegram import Bot, InputMediaPhoto
from telegram import InlineKeyboardMarkup

_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _hint_photo_root(folder_path: str) -> Path:
    root = Path(folder_path)
    if not root.is_absolute():
        root = _PROJECT_ROOT / root
    return root


def find_hint_photo_paths(
    folder_path: str,
    puzzle_number: int,
    is_contributor: bool,
) -> list[Path]:
    root = _hint_photo_root(folder_path)
    if not root.is_dir():
        return []

    contributor_flag = int(is_contributor)
    paths: list[Path] = []
    for image_path in sorted(root.glob("hint_*")):
        if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".gif"}:
            continue

        parts = image_path.stem.split("_")
        if len(parts) < 4:
            continue

        try:
            photo_puzzle_number = int(parts[1])
            is_puzzle_contributor = int(parts[3])
        except ValueError:
            continue

        if photo_puzzle_number != puzzle_number or is_puzzle_contributor != contributor_flag:
            continue

        paths.append(image_path)

    return paths


async def send_hint_photos(
    bot: Bot,
    chat_id: int,
    folder_path: str,
    puzzle_number: int,
    puzzle_hint: str,
    is_contributor: bool,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> list[int]:
    """Отправляет фото подсказок. Возвращает message_id отправленных сообщений."""
    paths = find_hint_photo_paths(folder_path, puzzle_number, is_contributor)
    if not paths:
        return []

    if len(paths) == 1:
        with paths[0].open("rb") as photo:
            message = await bot.send_photo(
                chat_id=chat_id,
                photo=photo,
                caption=puzzle_hint or None,
                reply_markup=reply_markup,
            )
        return [message.message_id]

    handles = []
    media: list[InputMediaPhoto] = []
    try:
        for image_path in paths:
            handle = image_path.open("rb")
            handles.append(handle)
            hint_index = int(image_path.stem.split("_")[2])
            media.append(
                InputMediaPhoto(
                    media=handle,
                    caption=puzzle_hint if hint_index == 1 else "",
                )
            )
        messages = await bot.send_media_group(chat_id=chat_id, media=media)
        message_ids = [message.message_id for message in messages]
        if reply_markup is not None:
            button_message = await bot.send_message(
                chat_id=chat_id,
                text="👇",
                reply_markup=reply_markup,
            )
            message_ids.append(button_message.message_id)
        return message_ids
    finally:
        for handle in handles:
            handle.close()
