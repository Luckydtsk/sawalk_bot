from __future__ import annotations

import re
import secrets
from pathlib import Path

import bcrypt

_BCRYPT_PREFIXES = ("$2a$", "$2b$", "$2y$")


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def is_hashed_password(stored: str) -> bool:
    return stored.startswith(_BCRYPT_PREFIXES)


def verify_password(plain: str, stored: str) -> bool:
    if is_hashed_password(stored):
        try:
            return bcrypt.checkpw(plain.encode("utf-8"), stored.encode("utf-8"))
        except ValueError:
            return False
    return secrets.compare_digest(plain, stored)


def needs_rehash(stored: str) -> bool:
    return not is_hashed_password(stored)


def safe_path_segment(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\s]', "_", name.strip())
    cleaned = cleaned.replace("..", "_")
    return cleaned or "unknown"


def safe_join(root: Path, *parts: str) -> Path:
    root_resolved = root.resolve()
    candidate = root_resolved.joinpath(*parts).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValueError("Недопустимый путь к файлу")
    return candidate
