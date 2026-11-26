from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot.states import SetupStates
from app.core.contracts import EmailAction
from app.db.repository import Repository
from app.db.session import async_session_factory

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        boss = await Repository(session).get_boss_by_tg(message.from_user.id)

    if boss:
        await message.answer(
            f"Привет, {boss.name}. Профиль активен ({boss.email}).\n\n"
            "Команды:\n"
            "/morning — план дня и очередь решений\n"
            "/setup — перенастроить профиль и правила\n"
            "/demo — создать тестовые карточки для проверки"
        )
    else:
        await message.answer(
            "Профиль руководителя ещё не настроен.\n"
            "Запусти /setup, чтобы указать почту, стиль ответов и правила разбора писем."
        )


@router.message(Command("setup"))
async def cmd_setup(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(SetupStates.name)
    await message.answer("Шаг 1/5. Как к вам обращаться в письмах и протоколах?")


@router.message(SetupStates.name)
async def setup_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=(message.text or "").strip())
    await state.set_state(SetupStates.email)
    await message.answer("Шаг 2/5. Укажите рабочий email руководителя:")


@router.message(SetupStates.email)
async def setup_email(message: Message, state: FSMContext) -> None:
    await state.update_data(email=(message.text or "").strip())
    await state.set_state(SetupStates.tone)
    await message.answer(
        "Шаг 3/5. Опишите желаемый стиль общения (например: «Деловой, краткий, без воды»):"
    )


@router.message(SetupStates.tone)
async def setup_tone(message: Message, state: FSMContext) -> None:
    await state.update_data(tone=(message.text or "").strip())
    await state.set_state(SetupStates.auto_rule)
    await message.answer(
        "Шаг 4/5. На какие письма отвечать автоматически без вашего участия?\n"
        "Например: «Запросы статусов от внутренних команд и подтверждения встреч»"
    )


@router.message(SetupStates.auto_rule)
async def setup_auto_rule(message: Message, state: FSMContext) -> None:
    await state.update_data(auto_rule=(message.text or "").strip())
    await state.set_state(SetupStates.escalate_rule)
    await message.answer(
        "Шаг 5/5. Какие письма обязательно передавать вам на согласование?\n"
        "Например: «Договоры, бюджеты, счета и вопросы с пометкой срочно»"
    )


@router.message(SetupStates.escalate_rule)
async def setup_finish(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return

    data = await state.get_data()
    escalate_rule = (message.text or "").strip()

    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.upsert_boss(
            telegram_id=message.from_user.id,
            name=data["name"],
            email=data["email"],
            tone_of_voice=data["tone"],
        )
        if data.get("auto_rule"):
            await repo.add_mail_rule(boss.id, data["auto_rule"], EmailAction.AUTO_APPROVE)
        if escalate_rule:
            await repo.add_mail_rule(boss.id, escalate_rule, EmailAction.ESCALATE_TO_BOSS)

    await state.clear()
    await message.answer(
        f"Готово! Профиль «{boss.name}» сохранён.\n"
        "Теперь можно запустить /morning или /demo для проверки сценариев."
    )