from __future__ import annotations

import html
from enum import StrEnum

from bot.config import get_settings
from bot.employee_registry import is_female_employee


class WorkType(StrEnum):
    inventarizatsiya = "inventarizatsiya"
    prihod = "prihod"
    proverka = "proverka"


def normalize_work_type(work_type: WorkType | str | None) -> WorkType:
    raw = (str(work_type or "") or WorkType.inventarizatsiya).strip().lower()
    if raw in {WorkType.prihod, "приход"}:
        return WorkType.prihod
    if raw in {
        WorkType.proverka,
        "proverka_sborki",
        "проверка",
        "проверка сборки",
        "sborka",
    }:
        return WorkType.proverka
    return WorkType.inventarizatsiya


def minutes_per_position(work_type: WorkType | str | None) -> float:
    settings = get_settings()
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return settings.minutes_per_position_prihod
    if wt == WorkType.proverka:
        return settings.minutes_per_position_proverka
    return settings.minutes_per_position


def work_activity_type(work_type: WorkType | str | None) -> str:
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return "prihod"
    if wt == WorkType.proverka:
        return "proverka"
    return "invent"


def work_label(work_type: WorkType | str | None) -> str:
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return "Приход"
    if wt == WorkType.proverka:
        return "Проверка сборки"
    return "Инвентаризация"


def work_label_title(work_type: WorkType | str | None) -> str:
    return work_label(work_type)


def open_session_error(work_type: WorkType | str | None) -> str:
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return "У вас уже открыт Приход. Сначала завершите или продолжите."
    if wt == WorkType.proverka:
        return "У вас уже открыта Проверка сборки. Сначала завершите или продолжите."
    return "У вас уже открыта инвентаризация. Сначала завершите или продолжите."


def no_open_work_error() -> str:
    return (
        "Нет открытой смены. Нажмите «Инвентаризация», «Начать приход» "
        "или «Проверка сборки»."
    )


def _he(name: str) -> str:
    return html.escape((name or "Неизвестно").strip() or "Неизвестно")


def _ru_verb(name: str, male: str, female: str, tg_id: int | None = None) -> str:
    return female if is_female_employee(tg_id, name) else male


def group_started_message(
    *, name: str, work_type: WorkType | str | None, tg_id: int | None = None
) -> str:
    safe = _he(name)
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        action = _ru_verb(name, "начал приходовать", "начала приходовать", tg_id)
        return f"📥  <b>{safe}</b> {action}"
    if wt == WorkType.proverka:
        action = _ru_verb(
            name, "начал проверять сборку", "начала проверять сборку", tg_id
        )
        return f"🔎  <b>{safe}</b> {action}"
    action = _ru_verb(
        name, "начал инвентаризировать", "начала инвентаризировать", tg_id
    )
    return f"🚛  <b>{safe}</b> {action}"


def group_finished_message(
    *, name: str, work_type: WorkType | str | None, tg_id: int | None = None
) -> str:
    safe = _he(name)
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        action = _ru_verb(
            name, "закончил приходовать", "закончила приходовать", tg_id
        )
        return f"🏁  <b>{safe}</b> {action}"
    if wt == WorkType.proverka:
        action = _ru_verb(
            name, "закончил проверять сборку", "закончила проверять сборку", tg_id
        )
        return f"🏁  <b>{safe}</b> {action}"
    action = _ru_verb(
        name, "закончил инвентаризировать", "закончила инвентаризировать", tg_id
    )
    return f"🏁  <b>{safe}</b> {action}"


def timer_header(*, paused: bool, work_type: WorkType | str | None, pulse: str = "") -> str:
    if paused:
        return "⏸ <b>ПАУЗА</b>"
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return f"{pulse} <b>ПРИХОД — СЕКУНДОМЕР</b> {pulse}".strip()
    if wt == WorkType.proverka:
        return f"{pulse} <b>ПРОВЕРКА СБОРКИ — СЕКУНДОМЕР</b> {pulse}".strip()
    return f"{pulse} <b>ИНВЕНТАРИЗАЦИЯ — СЕКУНДОМЕР</b> {pulse}".strip()


def finish_title(work_type: WorkType | str | None) -> str:
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return "📊 <b>ПРИХОД ЗАВЕРШЁН</b>"
    if wt == WorkType.proverka:
        return "📊 <b>ПРОВЕРКА СБОРКИ ЗАВЕРШЕНА</b>"
    return "📊 <b>ИНВЕНТАРИЗАЦИЯ ЗАВЕРШЕНА</b>"


def positions_question(work_type: WorkType | str | None) -> str:
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return "Сколько позиций оприходовали?"
    if wt == WorkType.proverka:
        return "Сколько позиций проверили?"
    return "Сколько позиций сделали?"


def positions_unit(work_type: WorkType | str | None) -> str:
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return "позиций прихода"
    if wt == WorkType.proverka:
        return "позиций проверено"
    return "позиций"


def hub_summary_prefix(work_type: WorkType | str | None) -> str:
    wt = normalize_work_type(work_type)
    if wt == WorkType.prihod:
        return "Приход"
    if wt == WorkType.proverka:
        return "Проверка сборки"
    return "Inventarizatsiya"
