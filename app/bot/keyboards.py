from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


class DecisionCb(CallbackData, prefix="dec"):
    action: str
    decision_id: int


class ProtocolCb(CallbackData, prefix="proto"):
    action: str
    protocol_id: int


def decision_kb(decision_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Утвердить",
                    callback_data=DecisionCb(action="approve", decision_id=decision_id).pack(),
                ),
                InlineKeyboardButton(
                    text="Отклонить",
                    callback_data=DecisionCb(action="reject", decision_id=decision_id).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Править",
                    callback_data=DecisionCb(action="edit", decision_id=decision_id).pack(),
                )
            ],
        ]
    )


def protocol_kb(protocol_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Утвердить и разослать",
                    callback_data=ProtocolCb(action="approve", protocol_id=protocol_id).pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text="Внести правку",
                    callback_data=ProtocolCb(action="edit", protocol_id=protocol_id).pack(),
                )
            ],
        ]
    )

class AgentActionCb(CallbackData, prefix="ag_act"):
    action: str  # "approve" | "reject"
    count: int   # сколько action_requests внутри интеррапта


def agent_confirm_kb(count: int = 1) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Подтвердить",
                    callback_data=AgentActionCb(action="approve", count=count).pack(),
                ),
                InlineKeyboardButton(
                    text="❌ Отклонить",
                    callback_data=AgentActionCb(action="reject", count=count).pack(),
                ),
            ]
        ]
    )