"""Resolve dashboard date ranges (UTC)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone


def resolve_dashboard_range(
    *,
    days: int = 7,
    date_from: datetime | date | None = None,
    date_to: datetime | date | None = None,
) -> tuple[datetime, datetime, str]:
    """
    Returns (start inclusive, end inclusive, human label).
    Default: last `days` calendar days through end of today (UTC).
    """
    now = datetime.now(timezone.utc)
    if date_to is None:
        end = now
    elif isinstance(date_to, date) and not isinstance(date_to, datetime):
        end = datetime.combine(date_to, time(23, 59, 59, 999999), tzinfo=timezone.utc)
    else:
        end = _as_utc(date_to)

    if date_from is None:
        start_day = (end.date() if end.tzinfo else end.replace(tzinfo=timezone.utc).date()) - timedelta(
            days=max(1, days) - 1
        )
        start = datetime.combine(start_day, time.min, tzinfo=timezone.utc)
    elif isinstance(date_from, date) and not isinstance(date_from, datetime):
        start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
    else:
        start = _as_utc(date_from)

    if start > end:
        start, end = end, start

    label = f"{start.strftime('%d/%m/%Y')} — {end.strftime('%d/%m/%Y')}"
    if days == 7 and date_from is None and date_to is None:
        label = "Últimos 7 dias"
    return start, end, label


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
