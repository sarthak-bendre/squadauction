from datetime import UTC, datetime


def utcnow() -> datetime:
    """Naive UTC timestamp. All DATETIME columns store UTC without a zone."""
    return datetime.now(UTC).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
