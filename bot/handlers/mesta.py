from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.handlers.states import FinishStates
from bot.keyboards.worker import (
    BTN_FINISH_SET,
    BTN_PAUSE_SET,
    BTN_RESUME_SET,
    BTN_START_INV_SET,
    BTN_START_PRIHOD,
    BTN_START_PRIHOD_SET,
    BTN_START_PROVERKA,
    worker_active_kb,
    worker_idle_kb,
    worker_paused_kb,
)
from bot.services.hub_day import save_today_push
from bot.services.hub_summary import compact_hub_summary
from bot.services.live_timer import live_timer
from bot.database.models import SessionStatus
from bot.services.mesta import (
    complete_finish,
    get_open_session,
    list_active_sessions,
    pause_session,
    request_finish,
    resume_session,
    start_session,
)
from bot.services.notify import finish_message, send_group
from bot.utils.time_fmt import fmt_hm, fmt_minutes
from bot.work_types import (
    WorkType,
    group_finished_message,
    group_started_message,
    minutes_per_position,
    normalize_work_type,
    positions_question,
    work_activity_type,
    work_label_title,
)
from bot.yordamchi_push import (
    push_session_end_background,
    push_session_start_background,
    push_session_update_background,
    push_to_yordamchi_hub,
    push_to_yordamchi_hub_background,
    today_iso,
)

router = Router(name="mesta")
log = logging.getLogger(__name__)


def _user(message: Message) -> tuple[int, str]:
    from bot.employee_registry import operator_display_name

    u = message.from_user
    uid = u.id if u else 0
    return uid, operator_display_name(uid, u.full_name if u else None)


def _keyboard_for_open(ws) -> object:
    if ws.status == SessionStatus.paused:
        return worker_paused_kb()
    return worker_active_kb()


def _work_type(ws) -> WorkType:
    return normalize_work_type(ws.work_type)


async def _reply_open_session(
    message: Message,
    ws,
    *,
    bot: Bot | None = None,
    state: FSMContext | None = None,
) -> None:
    wt = _work_type(ws)
    title = work_label_title(wt)

    if ws.status == SessionStatus.awaiting_positions:
        if state:
            await state.set_state(FinishStates.waiting_positions)
            await state.update_data(session_id=ws.id)
        await message.answer(
            f"🏁 <b>{title} — завершение</b>\n\n"
            f"{positions_question(wt)}\n"
            "Отправьте только число или отмените через /start.",
            reply_markup=worker_idle_kb(),
        )
        return

    uid, _ = _user(message)
    kb = _keyboard_for_open(ws)
    if bot and live_timer.is_running(uid):
        await live_timer.refresh(bot, uid)
        status = "⏸ пауза" if ws.status == SessionStatus.paused else "▶️ в работе"
        wt = _work_type(ws)
        await message.answer(
            f"⚠️ <b>Открытая смена: {work_label_title(wt)}</b> ({status}).\n"
            "Секундомер обновлён.",
            reply_markup=kb,
        )
        return

    if bot:
        name = ws.user.full_name if ws.user else "Неизвестно"
        timer_text = live_timer.render_ws(ws, name)
        timer_msg = await message.answer(timer_text, reply_markup=kb)
        await live_timer.attach(
            bot,
            tg_id=uid,
            chat_id=message.chat.id,
            message_id=timer_msg.message_id,
            name=name,
        )
        return

    status = "⏸ пауза" if ws.status == SessionStatus.paused else "▶️ в работе"
    await message.answer(
        f"⚠️ <b>У вас открыта смена: {title}</b> ({status})\n\n"
        f"Начало: <b>{fmt_hm(ws.started_at)}</b>\n\n"
        "Продолжите, нажмите «Завершить» или отправьте /start для новой смены.",
        reply_markup=kb,
    )


async def _push_hub(db: AsyncSession, *, tg_id: int, summary: str, session_id: int | None = None) -> None:
    from bot.services.hub_replay import mark_hub_pushed

    day = today_iso()
    await save_today_push(db, day=day, tg_id=tg_id, summary=summary)
    ok, via = await push_to_yordamchi_hub(tg_id=tg_id, bot_key="inventarizatsiya", summary=summary, day_iso=day)
    if ok:
        if session_id:
            await mark_hub_pushed(db, session_id)
    else:
        log.warning("inventarizatsiya hub push failed uid=%s via=%s", tg_id, via)
        push_to_yordamchi_hub_background(tg_id=tg_id, bot_key="inventarizatsiya", summary=summary, day_iso=day)


async def _start_work(
    message: Message,
    bot: Bot,
    db: AsyncSession,
    state: FSMContext,
    *,
    work_type: WorkType,
) -> None:
    uid, name = _user(message)
    existing = await get_open_session(db, uid)
    if existing:
        return await _reply_open_session(message, existing, bot=bot, state=state)

    ws, err = await start_session(db, uid, name, work_type=work_type)
    if err:
        return await message.answer(f"⚠️ {err}")
    assert ws
    full_name = ws.user.full_name if ws.user else name
    act = work_activity_type(work_type)
    push_session_start_background(
        tg_id=uid,
        bot_key="inventarizatsiya",
        user_name=full_name,
        activity_type=act,
    )
    await send_group(
        bot, group_started_message(name=full_name, work_type=work_type, tg_id=uid)
    )
    timer_text = live_timer.render_ws(ws, full_name)
    timer_msg = await message.answer(timer_text, reply_markup=worker_active_kb())
    await live_timer.attach(
        bot,
        tg_id=uid,
        chat_id=message.chat.id,
        message_id=timer_msg.message_id,
        name=full_name,
    )


@router.message(Command("start_mesta"))
@router.message(F.text.in_(BTN_START_INV_SET))
async def cmd_start_inventarizatsiya(message: Message, bot: Bot, db: AsyncSession, state: FSMContext) -> None:
    await _start_work(message, bot, db, state, work_type=WorkType.inventarizatsiya)


@router.message(Command("start_prihod"))
@router.message(F.text.in_(BTN_START_PRIHOD_SET))
async def cmd_start_prihod(message: Message, bot: Bot, db: AsyncSession, state: FSMContext) -> None:
    await _start_work(message, bot, db, state, work_type=WorkType.prihod)


@router.message(Command("start_proverka"))
@router.message(F.text == BTN_START_PROVERKA)
async def cmd_start_proverka(message: Message, bot: Bot, db: AsyncSession, state: FSMContext) -> None:
    await _start_work(message, bot, db, state, work_type=WorkType.proverka)


@router.message(Command("pause_mesta"))
@router.message(F.text.in_(BTN_PAUSE_SET))
async def cmd_pause(message: Message, bot: Bot, db: AsyncSession) -> None:
    uid, _ = _user(message)
    view, err = await pause_session(db, uid)
    if err:
        return await message.answer(f"⚠️ {err}")
    assert view
    await live_timer.refresh(bot, uid)
    wt = _work_type(view.session)
    act = work_activity_type(wt)
    push_session_update_background(
        tg_id=uid,
        bot_key="inventarizatsiya",
        user_name=view.user.full_name,
        activity_type=act,
        status="paused",
    )
    await message.answer(
        "⏸ <b>Пауза</b>\n\nСекундомер остановлен. Нажмите «Продолжить».",
        reply_markup=worker_paused_kb(),
    )


@router.message(Command("resume_mesta"))
@router.message(F.text.in_(BTN_RESUME_SET))
async def cmd_resume(message: Message, bot: Bot, db: AsyncSession) -> None:
    uid, _ = _user(message)
    view, err = await resume_session(db, uid)
    if err:
        return await message.answer(f"⚠️ {err}")
    assert view
    await live_timer.refresh(bot, uid)
    wt = _work_type(view.session)
    act = work_activity_type(wt)
    push_session_update_background(
        tg_id=uid,
        bot_key="inventarizatsiya",
        user_name=view.user.full_name,
        activity_type=act,
        status="active",
    )
    await message.answer(
        "▶️ <b>Продолжено</b>\n\nСекундомер снова идёт.",
        reply_markup=worker_active_kb(),
    )


@router.message(Command("finish_mesta"))
@router.message(F.text.in_(BTN_FINISH_SET))
async def cmd_finish(message: Message, bot: Bot, state: FSMContext, db: AsyncSession) -> None:
    uid, _ = _user(message)
    ws, err = await request_finish(db, uid)
    if err:
        return await message.answer(f"⚠️ {err}")
    assert ws
    wt = _work_type(ws)
    await live_timer.stop_with_work_time(bot, uid, header="🏁 <b>Секундомер остановлен</b>")
    await state.set_state(FinishStates.waiting_positions)
    await state.update_data(session_id=ws.id)
    await message.answer(
        f"🏁 <b>{work_label_title(wt)} — завершение</b>\n\n"
        f"{positions_question(wt)}\n"
        "Отправьте только число, например: <code>25</code>",
        reply_markup=worker_idle_kb(),
    )


@router.message(FinishStates.waiting_positions, F.text.regexp(r"^\d+$"))
async def finish_positions(message: Message, bot: Bot, db: AsyncSession, state: FSMContext) -> None:
    uid, _ = _user(message)
    count = int((message.text or "0").strip())
    view, err = await complete_finish(db, uid, count)
    if err:
        return await message.answer(f"⚠️ {err}")
    assert view
    await state.clear()

    ws = view.session
    wt = _work_type(ws)
    mpp = minutes_per_position(wt)
    report = finish_message(
        name=view.user.full_name,
        started_at=ws.started_at,
        finished_at=ws.finished_at,
        norm=view.norm,
        minutes_per_position=mpp,
        work_type=wt,
    )
    hub_summary = compact_hub_summary(ws, view.norm)
    await _push_hub(db, tg_id=uid, summary=hub_summary, session_id=ws.id)
    act = work_activity_type(wt)
    push_session_end_background(tg_id=uid, bot_key="inventarizatsiya", activity_type=act)
    await send_group(
        bot, group_finished_message(name=view.user.full_name, work_type=wt, tg_id=uid)
    )
    await message.answer(report, reply_markup=worker_idle_kb())


@router.message(FinishStates.waiting_positions)
async def finish_positions_invalid(message: Message) -> None:
    await message.answer("⚠️ Введите положительное число, например: <code>18</code>")


@router.message(Command("active_mesta"))
async def cmd_active(message: Message, db: AsyncSession) -> None:
    views = await list_active_sessions(db)
    if not views:
        return await message.answer("Сейчас никто не работает.")
    lines = ["<b>Сейчас в работе:</b>\n"]
    for i, v in enumerate(views, 1):
        wt = _work_type(v.session)
        status = "⏸ пауза" if v.session.status == "paused" else "▶️ работа"
        lines.append(
            f"{i}. <b>{v.user.full_name}</b> — {work_label_title(wt)} ({status})\n"
            f"   Начало: {fmt_hm(v.session.started_at)}\n"
            f"   Время работы: {fmt_minutes(v.norm.work_minutes)}"
        )
    await message.answer("\n".join(lines))
