from sqlalchemy.exc import IntegrityError


def get_sqlstate(exc: IntegrityError) -> str | None:
    """Best-effort extraction of the PostgreSQL SQLSTATE from an IntegrityError."""
    orig = getattr(exc, "orig", None)
    candidates = [orig, getattr(orig, "__cause__", None)]
    for candidate in candidates:
        if candidate is None:
            continue
        for attr in ("sqlstate", "pgcode"):
            state = getattr(candidate, attr, None)
            if state:
                return str(state)
    return None
