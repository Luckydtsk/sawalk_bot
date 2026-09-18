import asyncio

_locks: dict[int, asyncio.Lock] = {}


def chat_lock(chat_id: int) -> asyncio.Lock:
    """Один lock на чат: при concurrent_updates=True апдейты одного чата не пересекаются."""
    lock = _locks.get(chat_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[chat_id] = lock
    return lock


def reset_chat_locks() -> None:
    """asyncio.Lock привязывается к event loop, поэтому при новом запуске нужны новые locks."""
    _locks.clear()
