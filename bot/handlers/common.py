from __future__ import annotations

from aiogram import Bot, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.keyboards.worker import worker_idle_kb
from bot.services.live_timer import live_timer
from bot.services.mesta import cancel_open_sessions, get_open_session
from bot.handlers.mesta import _reply_open_session

router = Router(name="common")


@router.message(CommandStart())
@router.message(Command("start"))
async def cmd_start(message: Message, bot: Bot, db: AsyncSession, state: FSMContext) -> None:
    uid = message.from_user.id if message.from_user else 0
    ws = await get_open_session(db, uid)

    if ws:
        return await _reply_open_session(message, ws, bot=bot, state=state)

    await live_timer.stop(uid)
    await state.clear()

    mpp = get_settings().minutes_per_position
    mpp_prihod = get_settings().minutes_per_position_prihod
    mpp_proverka = get_settings().minutes_per_position_proverka
    await message.answer(
        "👋 <b>Бот учётчика</b>\n\n"
        f"📦 <b>Инвентаризация</b> — норма: <b>1 поз = {mpp:g} мин</b>\n"
        f"📥 <b>Приход</b> — норма: <b>1 поз = {mpp_prihod:g} мин</b>\n"
        f"🔎 <b>Проверка сборки</b> — норма: <b>1 поз = {mpp_proverka:g} мин</b>\n\n"
        "<b>Как работать:</b>\n"
        "▶️ Инвентаризация / Приход / Проверка сборки\n"
        "⏸ Пауза → таймер останавливается\n"
        "🏁 Завершить → введите, сколько позиций сделали\n\n"
        "За каждую сэкономленную норму времени даётся 1 очко.\n\n"
        "Админ: /stat_today · /stat_week · /stat_month",
        reply_markup=worker_idle_kb(),
    )


@router.message(Command("reset"))
async def cmd_reset(message: Message, bot: Bot, db: AsyncSession, state: FSMContext) -> None:
    uid = message.from_user.id if message.from_user else 0
    await live_timer.stop(uid)
    cleared = await cancel_open_sessions(db, uid)
    await state.clear()
    extra = f" ({cleared} отменено)" if cleared else ""
    await message.answer(
        f"🔄 Открытые смены очищены{extra}. Нажмите «Инвентаризация», «Приход» или «Проверка сборки».",
        reply_markup=worker_idle_kb(),
    )
