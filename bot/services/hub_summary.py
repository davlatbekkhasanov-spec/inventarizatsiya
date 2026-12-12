from __future__ import annotations

from bot.database.models import WorkSession
from bot.utils.norm import NormStatus
from bot.work_types import hub_summary_prefix, normalize_work_type


def compact_hub_summary(ws: WorkSession, norm: NormStatus) -> str:
    del norm
    prefix = hub_summary_prefix(ws.work_type)
    return f"{prefix}: poz {ws.total_positions}"
