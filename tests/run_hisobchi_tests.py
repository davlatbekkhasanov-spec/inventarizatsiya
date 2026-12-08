"""Hisobchi tuzatishlari — pytest siz ishga tushirish."""

from __future__ import annotations

import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ.setdefault("BOT_TOKEN", "test-token-for-pytest")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/test")


def run():
    import tests.test_hisobchi_fixes as t

    cases = [
        ("time_naive_utc", t.TestTimeFmt().test_naive_utc_treated_as_utc_not_local),
        ("time_aware_utc", t.TestTimeFmt().test_aware_utc_converts_to_tashkent),
        ("work_30min", t.TestTimeFmt().test_session_work_seconds_30_min_prihod),
        ("work_pause", t.TestTimeFmt().test_session_work_seconds_subtracts_pause),
        ("norm_prihod", t.TestWorkTypeNorm().test_normalize_prihod_variants),
        ("mpp_split", t.TestWorkTypeNorm().test_prihod_uses_3_min_norm),
        ("prihod_kaizen", t.TestWorkTypeNorm().test_invent_default_not_applied_to_prihod),
        ("hub_prihod", t.TestHubSummary().test_prihod_summary_prefix_and_norm),
        ("hub_proverka", t.TestHubSummary().test_proverka_summary_prefix_and_norm),
        ("mon_off", t.TestMonitorConfig().test_monitor_disabled_by_default),
    ]

    try:
        import tests.test_mesta_hub_parity as hub

        cases.extend(
            [
                ("hub_parity_toxirov", hub.test_toxirov_sessions_match_bot),
                ("hub_parity_teja", hub.test_long_teja_sh_format),
            ]
        )
    except ImportError:
        pass

    ok = fail = 0
    for name, fn in cases:
        try:
            fn()
            print(f"PASS  {name}")
            ok += 1
        except Exception as exc:
            print(f"FAIL  {name}: {exc}")
            traceback.print_exc()
            fail += 1

    print(f"\n=== {ok} passed, {fail} failed ===")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run())
