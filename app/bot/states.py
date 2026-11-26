from aiogram.fsm.state import State, StatesGroup


class SetupStates(StatesGroup):
    name = State()
    email = State()
    tone = State()
    auto_rule = State()
    escalate_rule = State()


class EditStates(StatesGroup):
    waiting_comment = State()