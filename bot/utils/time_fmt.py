from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from bot.config import get_settings
from bot.database.models import SessionStatus, WorkSession

_UTC = ZoneInfo("UTC")


def tz() -> ZoneInfo:
    try:
        return ZoneInfo(get_settings().tz)
    except Exception:
        return ZoneInfo("Asia/Tashkent")


def now_dt() -> datetime:
    return datetime.now(tz())


def as_utc_aware(dt: datetime) -> datetime:
    """DB vaqti — naive bo'lsa UTC deb olinadi (Postgres timestamptz)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=_UTC)
    return dt.astimezone(_UTC)


def to_local(dt: datetime) -> datetime:
    return as_utc_aware(dt).astimezone(tz())


def fmt_hm(dt: datetime) -> str:
    return to_local(dt).strftime("%H:%M")


def fmt_hms(dt: datetime) -> str:
    return to_local(dt).strftime("%H:%M:%S")


def fmt_datetime(dt: datetime) -> str:
    return to_local(dt).strftime("%d.%m.%Y %H:%M")


def elapsed_minutes(start: datetime, end: datetime | None = None) -> float:
    end_utc = as_utc_aware(end) if end else as_utc_aware(now_dt())
    start_utc = as_utc_aware(start)
    return max(0.0, (end_utc - start_utc).total_seconds() / 60.0)


def fmt_minutes(m: float) -> str:
    m = max(0.0, float(m))
    whole = int(m)
    sec = int(round((m - whole) * 60))
    if whole >= 60:
        h, mins = divmod(whole, 60)
        if mins or sec:
            return f"{h} soat {mins} daq" + (f" {sec} son" if sec else "")
        return f"{h} soat"
    if whole and sec:
        return f"{whole} daq {sec} son"
    if whole:
        return f"{whole} daqiqa"
    return f"{sec} soniya"


def fmt_clock_from_seconds(sec: float) -> str:
    """Hub uchun: <1 soat MM:SS, ≥1 soat H:MM:SS (yordamchi parser bilan mos)."""
    s = max(0, int(sec))
    h, rem = divmod(s, 3600)
    m, secs = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{secs:02d}"
    return f"{m}:{secs:02d}"


def session_work_seconds(ws: WorkSession, end: datetime | None = None) -> float:
    end_dt = end or ws.finished_at or now_dt()
    start = as_utc_aware(ws.started_at)
    end_utc = as_utc_aware(end_dt)
    total = max(0.0, (end_utc - start).total_seconds())
    pause = float(ws.total_pause_sec or 0)
    if ws.paused_at and ws.status == SessionStatus.paused:
        p = as_utc_aware(ws.paused_at)
        pause += max(0.0, (as_utc_aware(now_dt()) - p).total_seconds())
    return max(0.0, total - pause)


def session_pause_seconds(ws: WorkSession, end: datetime | None = None) -> float:
    end_dt = end or ws.finished_at or now_dt()
    start = as_utc_aware(ws.started_at)
    end_utc = as_utc_aware(end_dt)
    total = max(0.0, (end_utc - start).total_seconds())
    work = session_work_seconds(ws, end_dt)
    return max(0.0, total - work)
