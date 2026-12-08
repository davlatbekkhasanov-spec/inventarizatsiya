"""Hisobchi bot — vaqt, prihod normasi, monitor tuzatishlari."""

from __future__ import annotations

import os
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

def _approx(a, b, abs_tol=1):
    if abs(a - b) > abs_tol:
        raise AssertionError(f"{a} != {b} (tol={abs_tol})")

os.environ.setdefault("BOT_TOKEN", "test-token-for-pytest")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/test")

from bot.config import get_settings
from bot.database.models import SessionStatus, WorkSession
from bot.services.hub_summary import compact_hub_summary
from bot.services.mesta import _norm_for
from bot.utils.norm import kaizen_points, time_saved_minutes
from bot.utils.time_fmt import fmt_hm, session_work_seconds
from bot.work_types import WorkType, minutes_per_position, normalize_work_type

UTC = ZoneInfo("UTC")


def _ws(
    *,
    started_utc: datetime,
    finished_utc: datetime | None = None,
    work_type: str = WorkType.prihod,
    pause_sec: int = 0,
    status: str = SessionStatus.finished,
    positions: int = 10,
) -> WorkSession:
    ws = WorkSession()
    ws.work_type = work_type
    ws.started_at = started_utc
    ws.finished_at = finished_utc
    ws.total_pause_sec = pause_sec
    ws.status = status
    ws.total_positions = positions
    return ws


class TestTimeFmt:
    def test_naive_utc_treated_as_utc_not_local(self):
        naive_utc = datetime(2026, 8, 27, 6, 0, 0)
        assert fmt_hm(naive_utc) == "11:00"

    def test_aware_utc_converts_to_tashkent(self):
        aware = datetime(2026, 8, 27, 6, 0, 0, tzinfo=UTC)
        assert fmt_hm(aware) == "11:00"

    def test_session_work_seconds_30_min_prihod(self):
        start = datetime(2026, 8, 27, 6, 0, 0, tzinfo=UTC)
        end = datetime(2026, 8, 27, 6, 30, 0, tzinfo=UTC)
        ws = _ws(started_utc=start, finished_utc=end)
        _approx(session_work_seconds(ws, end), 1800.0)

    def test_session_work_seconds_subtracts_pause(self):
        start = datetime(2026, 8, 27, 6, 0, 0, tzinfo=UTC)
        end = datetime(2026, 8, 27, 7, 0, 0, tzinfo=UTC)
        ws = _ws(started_utc=start, finished_utc=end, pause_sec=600)
        _approx(session_work_seconds(ws, end), 3000.0)


class TestWorkTypeNorm:
    def test_normalize_prihod_variants(self):
        assert normalize_work_type("prihod") == WorkType.prihod
        assert normalize_work_type("Prihod") == WorkType.prihod
        assert normalize_work_type("приход") == WorkType.prihod

    def test_prihod_uses_3_min_norm(self):
        get_settings.cache_clear()
        with patch.dict(os.environ, {"MINUTES_PER_POSITION": "2", "MINUTES_PER_POSITION_PRIHOD": "3"}):
            get_settings.cache_clear()
            assert minutes_per_position(WorkType.prihod) == 3.0
            assert minutes_per_position(WorkType.inventarizatsiya) == 2.0
        get_settings.cache_clear()

    def test_invent_default_not_applied_to_prihod(self):
        get_settings.cache_clear()
        with patch.dict(os.environ, {"MINUTES_PER_POSITION": "2", "MINUTES_PER_POSITION_PRIHOD": "3"}):
            get_settings.cache_clear()
            ws = _ws(
                started_utc=datetime(2026, 8, 27, 6, 0, 0, tzinfo=UTC),
                finished_utc=datetime(2026, 8, 27, 6, 20, 0, tzinfo=UTC),
                positions=10,
            )
            norm = _norm_for(ws, actual=10, end=ws.finished_at)
            _approx(norm.work_minutes, 20.0, abs_tol=0.1)
            saved = time_saved_minutes(10, norm.work_minutes, 3.0, pause_minutes=0)
            assert kaizen_points(saved, 3.0) == 3


class TestHubSummary:
    def test_prihod_summary_prefix_and_norm(self):
        get_settings.cache_clear()
        with patch.dict(os.environ, {"MINUTES_PER_POSITION": "2", "MINUTES_PER_POSITION_PRIHOD": "3"}):
            get_settings.cache_clear()
            ws = _ws(
                started_utc=datetime(2026, 8, 27, 6, 0, 0, tzinfo=UTC),
                finished_utc=datetime(2026, 8, 27, 6, 15, 0, tzinfo=UTC),
                positions=10,
            )
            norm = _norm_for(ws, actual=10, end=ws.finished_at)
            summary = compact_hub_summary(ws, norm)
            assert summary.startswith("Приход:")
            assert "poz 10" in summary
            assert "ish 15:00" in summary

    def test_proverka_summary_prefix_and_norm(self):
        get_settings.cache_clear()
        with patch.dict(
            os.environ,
            {
                "MINUTES_PER_POSITION": "2",
                "MINUTES_PER_POSITION_PRIHOD": "3",
                "MINUTES_PER_POSITION_PROVERKA": "2",
            },
        ):
            get_settings.cache_clear()
            ws = _ws(
                started_utc=datetime(2026, 8, 27, 6, 0, 0, tzinfo=UTC),
                finished_utc=datetime(2026, 8, 27, 6, 10, 0, tzinfo=UTC),
                work_type=WorkType.proverka,
                positions=10,
            )
            from bot.work_types import minutes_per_position

            assert minutes_per_position(WorkType.proverka) == 2.0
            norm = _norm_for(ws, actual=10, end=ws.finished_at)
            summary = compact_hub_summary(ws, norm)
            assert summary.startswith("Проверка сборки:")
            assert "poz 10" in summary
            assert "ish 10:00" in summary


class TestMonitorConfig:
    def test_monitor_disabled_by_default(self):
        get_settings.cache_clear()
        env = {k: v for k, v in os.environ.items() if k != "MONITOR_ENABLED"}
        with patch.dict(os.environ, env, clear=True):
            os.environ["BOT_TOKEN"] = "test-token"
            os.environ["DATABASE_URL"] = "postgresql+asyncpg://u:p@localhost/test"
            get_settings.cache_clear()
            assert get_settings().monitor_enabled is False
        get_settings.cache_clear()
