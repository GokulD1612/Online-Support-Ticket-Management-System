import time


_CACHE_TTL_SECONDS = 60
_ticket_cache: dict[int, tuple[float, list[dict]]] = {}


def get_ticket_list(user_id: int) -> list[dict] | None:
    entry = _ticket_cache.get(user_id)
    if entry is None:
        return None
    expires_at, tickets = entry
    if expires_at <= time.monotonic():
        _ticket_cache.pop(user_id, None)
        return None
    return tickets


def set_ticket_list(user_id: int, tickets: list[dict]) -> None:
    _ticket_cache[user_id] = (time.monotonic() + _CACHE_TTL_SECONDS, tickets)


def invalidate_ticket_list(user_id: int) -> None:
    _ticket_cache.pop(user_id, None)


def invalidate_all_ticket_lists() -> None:
    _ticket_cache.clear()


def clear_ticket_cache() -> None:
    _ticket_cache.clear()