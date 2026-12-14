from __future__ import annotations

import logging

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from bot.employee_registry import (
    LEGACY_TG_ID_MAP,
    TG_EMPLOYEE,
    canonical_tg_id,
    operator_display_name,
    tg_id_lookup_variants,
)

log = logging.getLogger(__name__)

_PRIORITY_TG_IDS = (
    6510829704,
    2051507685,
    2053863653,
    6991673998,
)


async def find_user_by_telegram_variants(session: AsyncSession, telegram_id: int):
    from bot.database.models import User

    canon = canonical_tg_id(telegram_id)
    if canon is not None:
        user = await session.scalar(select(User).where(User.telegram_id == int(canon)))
        if user:
            return user

    for tid in sorted(tg_id_lookup_variants(telegram_id)):
        if canon is not None and int(tid) == int(canon):
            continue
        user = await session.scalar(select(User).where(User.telegram_id == tid))
        if user:
            return user
    return None


async def migrate_legacy_tg_ids(session: AsyncSession) -> None:
    """Postgres users + hub_day_push: eski telegram_id → joriy."""
    from bot.database.models import User

    for old_tg, new_tg in LEGACY_TG_ID_MAP.items():
        new_tg = int(new_tg)
        old_tg = int(old_tg)
        canon_name = TG_EMPLOYEE.get(new_tg) or operator_display_name(new_tg)
        new_exists = await session.scalar(
            select(User.id).where(User.telegram_id == new_tg).limit(1)
        )
        if new_exists:
            await session.execute(
                text("UPDATE users SET is_active = false WHERE telegram_id = :old"),
                {"old": old_tg},
            )
        else:
            await session.execute(
                text(
                    """
                    UPDATE users
                    SET telegram_id = :new,
                        full_name = COALESCE(NULLIF(full_name, ''), :name),
                        is_active = true
                    WHERE telegram_id = :old
                    """
                ),
                {"new": new_tg, "name": canon_name, "old": old_tg},
            )
        await session.execute(
            text(
                """
                UPDATE hub_day_push SET tg_id = :new
                WHERE tg_id = :old
                  AND NOT EXISTS (
                    SELECT 1 FROM hub_day_push h WHERE h.day = hub_day_push.day AND h.tg_id = :new
                  )
                """
            ),
            {"new": new_tg, "old": old_tg},
        )
        await session.execute(text("DELETE FROM hub_day_push WHERE tg_id = :old"), {"old": old_tg})
    await session.commit()
    log.info("Legacy TG ID migration applied")


async def ensure_canonical_team_users(session: AsyncSession) -> int:
    """Joriy ro'yxatdagi xodimlar uchun users qatori (yangi TG bilan)."""
    from bot.database.models import User

    touched = 0
    ids = set(int(t) for t in TG_EMPLOYEE.keys()) | set(_PRIORITY_TG_IDS)
    for raw_tid in sorted(ids):
        tid = int(canonical_tg_id(raw_tid) or raw_tid)
        name = TG_EMPLOYEE.get(tid) or operator_display_name(tid)
        canon_row = await session.scalar(select(User).where(User.telegram_id == tid).limit(1))
        if canon_row:
            if name and canon_row.full_name != name:
                canon_row.full_name = name
                touched += 1
            if not canon_row.is_active:
                canon_row.is_active = True
                touched += 1
            for variant in tg_id_lookup_variants(tid):
                if int(variant) == tid:
                    continue
                dup = await session.scalar(select(User).where(User.telegram_id == int(variant)).limit(1))
                if dup and dup.id != canon_row.id:
                    dup.is_active = False
                    touched += 1
            continue

        legacy = await find_user_by_telegram_variants(session, tid)
        if legacy and int(legacy.telegram_id) != tid:
            conflict = await session.scalar(select(User).where(User.telegram_id == tid).limit(1))
            if conflict and conflict.id != legacy.id:
                legacy.is_active = False
                touched += 1
            else:
                legacy.telegram_id = tid
                legacy.is_active = True
                if name:
                    legacy.full_name = name
                touched += 1
        elif legacy:
            if name and legacy.full_name != name:
                legacy.full_name = name
                touched += 1
        else:
            session.add(User(telegram_id=tid, full_name=name, is_active=True))
            touched += 1
    if touched:
        await session.commit()
        log.info("ensure_canonical_team_users: %s o'zgarish", touched)
    return touched