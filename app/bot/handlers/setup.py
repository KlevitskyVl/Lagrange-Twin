import re

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from app.bot.states import SetupStates
from app.core.contracts import EmailAction
from app.db.repository import Repository
from app.db.session import async_session_factory

router = Router()

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DEFAULT_TONE = "Деловой, краткий, без воды"

TONE_PRESETS: dict[str, str] = {
    "formal": "Деловой, вежливый, структурированный",
    "brief": "Максимально краткий, тезисный, без воды",
    "friendly": "Дружелюбный, живой, но по делу",
}


class SetupMenuCb(CallbackData, prefix="setup_m"):
    action: str


class SetupToneCb(CallbackData, prefix="setup_t"):
    preset: str


def _is_valid_email(value: str) -> bool:
    return bool(EMAIL_RE.match(value)) and ".." not in value


def _back_kb(label: str = "◀️ Назад в меню настроек") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=SetupMenuCb(action="back").pack(),
                )
            ]
        ]
    )


def _skip_kb(skip_action: str, skip_text: str = "⏭ Пропустить") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=skip_text,
                    callback_data=SetupMenuCb(action=skip_action).pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="⚙️ В меню настроек",
                    callback_data=SetupMenuCb(action="back").pack(),
                )
            ],
        ]
    )


def _tone_kb(onboarding: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text="💼 Деловой и структурированный",
                callback_data=SetupToneCb(preset="formal").pack(),
            )
        ],
        [
            InlineKeyboardButton(
                text="⚡ Краткий и тезисный",
                callback_data=SetupToneCb(preset="brief").pack(),
            )
        ],
        [
            InlineKeyboardButton(
                text="🤝 Дружелюбный (для команды)",
                callback_data=SetupToneCb(preset="friendly").pack(),
            )
        ],
        [
            InlineKeyboardButton(
                text="✍️ Свой вариант",
                callback_data=SetupToneCb(preset="custom").pack(),
            )
        ],
    ]
    if onboarding:
        rows.append(
            [
                InlineKeyboardButton(
                    text="⏭ Пропустить (оставить по умолчанию)",
                    callback_data=SetupMenuCb(action="skip_tone").pack(),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text="⚙️ В меню настроек" if onboarding else "◀️ Назад в меню настроек",
                callback_data=SetupMenuCb(action="back").pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👤 Имя / обращение",
                    callback_data=SetupMenuCb(action="name").pack(),
                ),
                InlineKeyboardButton(
                    text="📧 Рабочий email",
                    callback_data=SetupMenuCb(action="email").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🔑 Пароль почты",
                    callback_data=SetupMenuCb(action="mail_password").pack(),
                ),
                InlineKeyboardButton(
                    text="🎭 Стиль общения",
                    callback_data=SetupMenuCb(action="tone").pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🤖 Автоответы",
                    callback_data=SetupMenuCb(action="auto").pack(),
                ),
                InlineKeyboardButton(
                    text="🚨 Эскалация мне",
                    callback_data=SetupMenuCb(action="escalate").pack(),
                ),
            ],
        ]
    )


async def _ask_wizard_step(message: Message, state: FSMContext, step: str) -> None:
    """Отправляет очередной вопрос анкеты первичной настройки."""
    if step == "name":
        await state.set_state(SetupStates.name)
        await message.answer(
            "Шаг 1/6 · 👤 Как подписывать письма и протоколы от вашего имени?\n\n"
            "На что это влияет:\n"
            "• В письмах партнёрам: «С уважением, Иван Петрович»\n"
            "• В протоколах и ответах команде: «Утвердил: Иван»\n\n"
            "Отправьте желаемое имя ответным сообщением:",
            reply_markup=_back_kb("⚙️ Настроить вручную через меню"),
        )
        return

    if step == "email":
        await state.set_state(SetupStates.email)
        await message.answer(
            "Шаг 2/6 · 📧 Укажите рабочий email (например: ivan.petrov@yandex.ru).\n\n"
            "На что это влияет:\n"
            "• С этого ящика агент будет читать входящие и отправлять письма\n"
            "• На него приходят копии протоколов и .ics-приглашения",
            reply_markup=_back_kb("⚙️ В меню настроек"),
        )
        return

    if step == "mail_password":
        await state.set_state(SetupStates.mail_password)
        await message.answer(
            "Шаг 3/6 · 🔑 Введите пароль приложения от вашей почты.\n\n"
            "Где взять:\n"
            "• Яндекс: id.yandex.ru → Безопасность → Пароли приложений → Почта\n"
            "• Mail.ru / Gmail: Настройки безопасности → Пароли для внешних приложений\n\n"
            "Сообщение с паролем будет сразу удалено из чата. "
            "Если пока не хотите подключать почту — нажмите «Пропустить»:",
            reply_markup=_skip_kb("skip_mail_password"),
        )
        return

    if step == "tone":
        await state.set_state(SetupStates.tone)
        await message.answer(
            "Шаг 4/6 · 🎭 Выберите стиль общения или напишите свой вариант.\n\n"
            "Примеры ответа на письмо о согласовании счёта:\n"
            "• 💼 Деловой: «Добрый день! Счёт проверил и согласовал, передаю в оплату. Прошу прислать подтверждение до 18:00.»\n"
            "• ⚡ Краткий: «Согласовано. В оплату сегодня, статус к 18:00.»\n"
            "• 🤝 Дружелюбный: «Привет! Всё ок, счёт согласовал, запускай в оплату. Маякни, как пройдёт.»",
            reply_markup=_tone_kb(onboarding=True),
        )
        return

    if step == "auto":
        await state.set_state(SetupStates.auto_rule)
        await message.answer(
            "Шаг 5/6 · 🤖 На какие письма отвечать автоматически без вашего участия?\n\n"
            "Примеры правил:\n"
            "• «Запросы статусов от внутренних команд и подтверждения типовых встреч»\n"
            "• «Вопросы по регламентам и стандартным SLA»\n\n"
            "Напишите правило или нажмите «Пропустить»:",
            reply_markup=_skip_kb("skip_auto"),
        )
        return

    if step == "escalate":
        await state.set_state(SetupStates.escalate_rule)
        await message.answer(
            "Шаг 6/6 · 🚨 Какие письма обязательно присылать вам на согласование?\n\n"
            "Примеры правил:\n"
            "• «Договоры, бюджеты, счета и скидки выше 10%»\n"
            "• «Кадровые вопросы, эскалации от партнёров и пометка СРОЧНО»\n\n"
            "Напишите правило или нажмите «Пропустить и завершить»:",
            reply_markup=_skip_kb("skip_escalate", "⏭ Пропустить и завершить"),
        )


async def _activate_from_draft(telegram_id: int, state: FSMContext) -> bool:
    """Создаёт профиль и правила в БД из черновика FSM, если заполнены имя и email."""
    draft = await state.get_data()
    if not (draft.get("name") and draft.get("email")):
        return False

    async with async_session_factory() as session:
        repo = Repository(session)
        new_boss = await repo.upsert_boss(
            telegram_id=telegram_id,
            name=draft["name"],
            email=draft["email"],
            mail_password=draft.get("mail_password", ""),
            tone_of_voice=draft.get("tone") or DEFAULT_TONE,
        )
        for rule in draft.get("auto_rules", []):
            await repo.add_mail_rule(new_boss.id, rule, EmailAction.AUTO_APPROVE)
        for rule in draft.get("escalate_rules", []):
            await repo.add_mail_rule(new_boss.id, rule, EmailAction.ESCALATE_TO_BOSS)

    await state.clear()
    return True


async def _finish_onboarding(message: Message, telegram_id: int, state: FSMContext) -> None:
    activated = await _activate_from_draft(telegram_id, state)
    text, kb = await _render_menu(telegram_id, state)
    if activated:
        prefix = "🎉 Профиль создан и активирован! Можно донастроить пункты ниже или сразу запустить /demo."
    else:
        prefix = "Анкета завершена. Для активации профиля осталось указать имя и email."
    await message.answer(f"{prefix}\n\n{text}", reply_markup=kb)


async def _render_menu(telegram_id: int, state: FSMContext) -> tuple[str, InlineKeyboardMarkup]:
    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(telegram_id)
        rules = await repo.get_mail_rules(boss.id) if boss else []

    if boss:
        name = boss.name
        email = boss.email
        has_pwd = bool(boss.mail_password)
        tone = boss.tone_of_voice
        auto_rules = [r.description for r in rules if r.action == EmailAction.AUTO_APPROVE]
        esc_rules = [r.description for r in rules if r.action == EmailAction.ESCALATE_TO_BOSS]
        status_line = "✅ Профиль активен — выбери пункт, который хочешь изменить:"
    else:
        draft = await state.get_data()
        name = draft.get("name") or "не указано"
        email = draft.get("email") or "не указано"
        has_pwd = bool(draft.get("mail_password"))
        tone = draft.get("tone") or f"{DEFAULT_TONE} (по умолчанию)"
        auto_rules = draft.get("auto_rules", [])
        esc_rules = draft.get("escalate_rules", [])
        status_line = (
            "⚙️ Профиль ещё не активирован.\n"
            "Заполни нужные пункты ниже — профиль сохранится автоматически, как только укажешь имя и email:"
        )

    pwd_text = "задан ✅" if has_pwd else "не задан"
    auto_text = "; ".join(auto_rules) if auto_rules else "не заданы"
    esc_text = "; ".join(esc_rules) if esc_rules else "не заданы"

    text = (
        f"{status_line}\n\n"
        f"👤 Обращение: {name}\n"
        f"📧 Email: {email}\n"
        f"🔑 Пароль почты: {pwd_text}\n"
        f"🎭 Стиль: {tone}\n"
        f"🤖 Автоответы: {auto_text}\n"
        f"🚨 На согласование: {esc_text}"
    )
    return text, _menu_kb()


async def _save_value(
    telegram_id: int,
    state: FSMContext,
    *,
    name: str | None = None,
    email: str | None = None,
    mail_password: str | None = None,
    tone: str | None = None,
    auto_rule: str | None = None,
    escalate_rule: str | None = None,
) -> str:
    async with async_session_factory() as session:
        repo = Repository(session)
        boss = await repo.get_boss_by_tg(telegram_id)

        if boss:
            if (
                name is not None
                or email is not None
                or mail_password is not None
                or tone is not None
            ):
                await repo.upsert_boss(
                    telegram_id=telegram_id,
                    name=name if name is not None else boss.name,
                    email=email if email is not None else boss.email,
                    mail_password=mail_password,
                    tone_of_voice=tone if tone is not None else boss.tone_of_voice,
                    extra_instructions=boss.extra_instructions,
                )
            if auto_rule:
                await repo.add_mail_rule(boss.id, auto_rule, EmailAction.AUTO_APPROVE)
            if escalate_rule:
                await repo.add_mail_rule(boss.id, escalate_rule, EmailAction.ESCALATE_TO_BOSS)
            await state.set_state(None)
            return "Настройка обновлена."

        draft = await state.get_data()
        if name is not None:
            draft["name"] = name
        if email is not None:
            draft["email"] = email
        if mail_password is not None:
            draft["mail_password"] = mail_password
        if tone is not None:
            draft["tone"] = tone
        if auto_rule:
            draft["auto_rules"] = [*draft.get("auto_rules", []), auto_rule]
        if escalate_rule:
            draft["escalate_rules"] = [*draft.get("escalate_rules", []), escalate_rule]

        if draft.get("name") and draft.get("email"):
            new_boss = await repo.upsert_boss(
                telegram_id=telegram_id,
                name=draft["name"],
                email=draft["email"],
                mail_password=draft.get("mail_password", ""),
                tone_of_voice=draft.get("tone") or DEFAULT_TONE,
            )
            for rule in draft.get("auto_rules", []):
                await repo.add_mail_rule(new_boss.id, rule, EmailAction.AUTO_APPROVE)
            for rule in draft.get("escalate_rules", []):
                await repo.add_mail_rule(new_boss.id, rule, EmailAction.ESCALATE_TO_BOSS)
            await state.clear()
            return "🎉 Профиль создан и активирован! Можно донастроить пункты ниже или сразу запустить /demo."

        await state.set_data(draft)
        await state.set_state(None)
        missing = "рабочий email" if not draft.get("email") else "имя / обращение"
        return f"Сохранено в черновик. Для активации профиля осталось указать {missing}."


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
            "/setup — настроить профиль и правила почты\n"
            "/demo — создать тестовые карточки для проверки\n"
            "/focus — защитить слот в календаре (.ics)\n"
            "/brief — сводка по сотруднику перед встречей\n"
            "/stats — отчёт по освобождённым часам за неделю"
        )
    else:
        await message.answer(
            "Профиль руководителя ещё не настроен.\n"
            "Запусти /setup — пройдём быструю анкету из 6 вопросов."
        )


@router.message(Command("setup"))
async def cmd_setup(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return

    async with async_session_factory() as session:
        boss = await Repository(session).get_boss_by_tg(message.from_user.id)

    await state.clear()

    if not boss:
        await state.update_data(onboarding=True)
        await message.answer("👋 Быстрая настройка профиля — 6 коротких вопросов (необязательные можно пропустить).")
        await _ask_wizard_step(message, state, "name")
        return

    text, kb = await _render_menu(message.from_user.id, state)
    await message.answer(text, reply_markup=kb)


@router.callback_query(SetupMenuCb.filter())
async def cb_setup_menu(
    callback: CallbackQuery,
    callback_data: SetupMenuCb,
    state: FSMContext,
) -> None:
    action = callback_data.action

    if action == "skip_mail_password":
        if callback.message:
            await _ask_wizard_step(callback.message, state, "tone")
        await callback.answer("Пропущено")
        return

    if action == "skip_tone":
        await state.update_data(tone=DEFAULT_TONE)
        if callback.message:
            await _ask_wizard_step(callback.message, state, "auto")
        await callback.answer("Оставлен стиль по умолчанию")
        return

    if action == "skip_auto":
        if callback.message:
            await _ask_wizard_step(callback.message, state, "escalate")
        await callback.answer("Пропущено")
        return

    if action == "skip_escalate":
        if callback.message:
            await _finish_onboarding(callback.message, callback.from_user.id, state)
        await callback.answer("Готово")
        return

    if action == "back":
        data = await state.get_data()
        was_onboarding = data.get("onboarding", False)
        await state.update_data(onboarding=False)
        await state.set_state(None)

        activated = False
        if was_onboarding:
            activated = await _activate_from_draft(callback.from_user.id, state)

        text, kb = await _render_menu(callback.from_user.id, state)
        if callback.message:
            if activated:
                await callback.message.answer(f"🎉 Профиль создан и активирован!\n\n{text}", reply_markup=kb)
            else:
                await callback.message.answer(text, reply_markup=kb)
        await callback.answer()
        return

    if action == "name":
        await state.set_state(SetupStates.name)
        prompt = (
            "👤 Как подписывать письма и протоколы от вашего имени?\n\n"
            "На что это влияет:\n"
            "• В письмах партнёрам: «С уважением, Иван Петрович»\n"
            "• В протоколах и ответах команде: «Утвердил: Иван»\n\n"
            "Отправьте желаемое имя ответным сообщением:"
        )
        if callback.message:
            await callback.message.answer(prompt, reply_markup=_back_kb())
        await callback.answer()
        return

    if action == "email":
        await state.set_state(SetupStates.email)
        prompt = (
            "📧 Укажите рабочий email руководителя (например: ivan.petrov@yandex.ru).\n\n"
            "На что это влияет:\n"
            "• Этот ящик агент использует для чтения и отправки писем\n"
            "• На него приходят копии протоколов и .ics-приглашения"
        )
        if callback.message:
            await callback.message.answer(prompt, reply_markup=_back_kb())
        await callback.answer()
        return

    if action == "mail_password":
        await state.set_state(SetupStates.mail_password)
        prompt = (
            "🔑 Отправьте пароль приложения от вашего почтового ящика.\n\n"
            "• Яндекс: id.yandex.ru → Безопасность → Пароли приложений → Почта\n"
            "• Mail.ru / Gmail: Безопасность → Пароли приложений\n\n"
            "Сообщение с паролем будет сразу удалено из чата."
        )
        if callback.message:
            await callback.message.answer(prompt, reply_markup=_back_kb())
        await callback.answer()
        return

    if action == "tone":
        await state.set_state(SetupStates.tone)
        prompt = (
            "🎭 Выберите стиль общения или напишите свой вариант.\n\n"
            "Примеры того, как бот ответит на письмо о согласовании счёта:\n"
            "• 💼 Деловой: «Добрый день! Счёт проверил и согласовал, передаю в оплату. Прошу прислать подтверждение до 18:00.»\n"
            "• ⚡ Краткий: «Согласовано. В оплату сегодня, статус к 18:00.»\n"
            "• 🤝 Дружелюбный: «Привет! Всё ок, счёт согласовал, запускай в оплату. Маякни, как пройдёт.»"
        )
        if callback.message:
            await callback.message.answer(prompt, reply_markup=_tone_kb(onboarding=False))
        await callback.answer()
        return

    if action in ("auto", "escalate"):
        is_auto = action == "auto"
        await state.set_state(SetupStates.auto_rule if is_auto else SetupStates.escalate_rule)

        clear_action = "clear_auto" if is_auto else "clear_escalate"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🗑 Очистить текущие правила этого типа",
                        callback_data=SetupMenuCb(action=clear_action).pack(),
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="◀️ Назад в меню настроек",
                        callback_data=SetupMenuCb(action="back").pack(),
                    )
                ],
            ]
        )
        if is_auto:
            prompt = (
                "🤖 На какие письма отвечать автоматически без вашего участия?\n\n"
                "Примеры правил:\n"
                "• «Запросы статусов от внутренних команд и подтверждения типовых встреч»\n"
                "• «Вопросы по регламентам и стандартным SLA»\n\n"
                "Напишите правило, которое нужно добавить:"
            )
        else:
            prompt = (
                "🚨 Какие письма обязательно присылать вам на согласование?\n\n"
                "Примеры правил:\n"
                "• «Договоры, бюджеты, счета и скидки выше 10%»\n"
                "• «Кадровые вопросы, эскалации от партнёров и пометка СРОЧНО»\n\n"
                "Напишите правило, которое нужно добавить:"
            )
        if callback.message:
            await callback.message.answer(prompt, reply_markup=kb)
        await callback.answer()
        return

    if action in ("clear_auto", "clear_escalate"):
        rule_type = (
            EmailAction.AUTO_APPROVE
            if action == "clear_auto"
            else EmailAction.ESCALATE_TO_BOSS
        )
        async with async_session_factory() as session:
            repo = Repository(session)
            boss = await repo.get_boss_by_tg(callback.from_user.id)
            if boss:
                await repo.clear_mail_rules(boss.id, rule_type)
            else:
                draft = await state.get_data()
                key = "auto_rules" if rule_type == EmailAction.AUTO_APPROVE else "escalate_rules"
                draft[key] = []
                await state.set_data(draft)

        await state.set_state(None)
        text, kb = await _render_menu(callback.from_user.id, state)
        if callback.message:
            await callback.message.answer("Правила очищены.\n\n" + text, reply_markup=kb)
        await callback.answer("Очищено")


@router.callback_query(SetupToneCb.filter())
async def cb_setup_tone_preset(
    callback: CallbackQuery,
    callback_data: SetupToneCb,
    state: FSMContext,
) -> None:
    data = await state.get_data()
    onboarding = data.get("onboarding", False)

    if callback_data.preset == "custom":
        await state.set_state(SetupStates.tone)
        kb = _skip_kb("skip_tone", "⏭ Пропустить") if onboarding else _back_kb()
        if callback.message:
            await callback.message.answer(
                "✍️ Опиши свой стиль общения ответным сообщением.\n\n"
                "Пример: «На вы, без канцеляризмов, не длиннее 3 предложений, всегда фиксировать дедлайн»",
                reply_markup=kb,
            )
        await callback.answer()
        return

    tone = TONE_PRESETS.get(callback_data.preset, DEFAULT_TONE)

    if onboarding:
        await state.update_data(tone=tone)
        if callback.message:
            await _ask_wizard_step(callback.message, state, "auto")
        await callback.answer("Стиль сохранён")
        return

    status = await _save_value(callback.from_user.id, state, tone=tone)
    text, kb = await _render_menu(callback.from_user.id, state)
    if callback.message:
        await callback.message.answer(f"{status}\n\n{text}", reply_markup=kb)
    await callback.answer("Стиль сохранён")


@router.message(SetupStates.name, F.text, ~F.text.startswith("/"))
async def setup_name(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("Имя слишком короткое. Укажите, как к вам обращаться:")
        return

    data = await state.get_data()
    if data.get("onboarding"):
        await state.update_data(name=name)
        await _ask_wizard_step(message, state, "email")
        return

    status = await _save_value(message.from_user.id, state, name=name)
    text, kb = await _render_menu(message.from_user.id, state)
    await message.answer(f"{status}\n\n{text}", reply_markup=kb)


@router.message(SetupStates.email, F.text, ~F.text.startswith("/"))
async def setup_email(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    email = (message.text or "").strip()
    if not _is_valid_email(email):
        await message.answer(
            "Похоже, это не email. Проверь, что есть «@» и домен (например, boss@yandex.ru), и отправь ещё раз:",
            reply_markup=_back_kb(),
        )
        return

    data = await state.get_data()
    if data.get("onboarding"):
        await state.update_data(email=email)
        await _ask_wizard_step(message, state, "mail_password")
        return

    status = await _save_value(message.from_user.id, state, email=email)
    text, kb = await _render_menu(message.from_user.id, state)
    await message.answer(f"{status}\n\n{text}", reply_markup=kb)


@router.message(SetupStates.mail_password, F.text, ~F.text.startswith("/"))
async def setup_mail_password(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    pwd = (message.text or "").strip()

    # Сразу удаляем сообщение пользователя, чтобы пароль не остался в истории чата
    try:
        await message.delete()
    except Exception:
        pass

    if len(pwd) < 4 or not pwd.isascii():
        await message.answer(
            "Пароль приложения должен содержать только латинские символы/цифры. Попробуйте ещё раз:",
            reply_markup=_skip_kb("skip_mail_password")
            if (await state.get_data()).get("onboarding")
            else _back_kb(),
        )
        return

    data = await state.get_data()
    if data.get("onboarding"):
        await state.update_data(mail_password=pwd)
        await message.answer("🔒 Пароль почты сохранён (сообщение удалено из чата).")
        await _ask_wizard_step(message, state, "tone")
        return

    status = await _save_value(message.from_user.id, state, mail_password=pwd)
    text, kb = await _render_menu(message.from_user.id, state)
    await message.answer(f"🔒 {status} Сообщение с паролем удалено.\n\n{text}", reply_markup=kb)


@router.message(SetupStates.tone, F.text, ~F.text.startswith("/"))
async def setup_tone(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    tone = (message.text or "").strip()
    if len(tone) < 3:
        await message.answer("Опиши стиль чуть подробнее или выбери один из пресетов выше:")
        return

    data = await state.get_data()
    if data.get("onboarding"):
        await state.update_data(tone=tone)
        await _ask_wizard_step(message, state, "auto")
        return

    status = await _save_value(message.from_user.id, state, tone=tone)
    text, kb = await _render_menu(message.from_user.id, state)
    await message.answer(f"{status}\n\n{text}", reply_markup=kb)


@router.message(SetupStates.auto_rule, F.text, ~F.text.startswith("/"))
async def setup_auto_rule(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    rule = (message.text or "").strip()
    if not rule:
        return

    data = await state.get_data()
    if data.get("onboarding"):
        rules = [*data.get("auto_rules", []), rule]
        await state.update_data(auto_rules=rules)
        await _ask_wizard_step(message, state, "escalate")
        return

    status = await _save_value(message.from_user.id, state, auto_rule=rule)
    text, kb = await _render_menu(message.from_user.id, state)
    await message.answer(f"{status}\n\n{text}", reply_markup=kb)


@router.message(SetupStates.escalate_rule, F.text, ~F.text.startswith("/"))
async def setup_escalate_rule(message: Message, state: FSMContext) -> None:
    if not message.from_user:
        return
    rule = (message.text or "").strip()
    if not rule:
        return

    data = await state.get_data()
    if data.get("onboarding"):
        rules = [*data.get("escalate_rules", []), rule]
        await state.update_data(escalate_rules=rules)
        await _finish_onboarding(message, message.from_user.id, state)
        return

    status = await _save_value(message.from_user.id, state, escalate_rule=rule)
    text, kb = await _render_menu(message.from_user.id, state)
    await message.answer(f"{status}\n\n{text}", reply_markup=kb)