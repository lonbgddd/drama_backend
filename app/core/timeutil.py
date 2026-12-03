from datetime import date, datetime, time, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))  # check-in / daily limits follow UTC+7


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(dt: datetime) -> datetime:
    """SQLite hands back naive datetimes; Postgres timestamptz is already aware."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def today_vn() -> date:
    return datetime.now(VN_TZ).date()


def start_of_day_vn_utc(d: date | None = None) -> datetime:
    """UTC instant of 00:00 (UTC+7) for the given local date."""
    d = d or today_vn()
    return datetime.combine(d, time.min, tzinfo=VN_TZ).astimezone(timezone.utc)
