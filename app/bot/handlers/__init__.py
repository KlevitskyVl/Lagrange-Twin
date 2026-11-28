from aiogram import Router

from app.bot.handlers import (
    approval,
    edits,
    extras,
    incoming,
    morning,
    protocols,
    setup,
    telemost,
)


def get_root_router() -> Router:
    root = Router()
    root.include_router(setup.router)
    root.include_router(edits.router)
    root.include_router(morning.router)
    root.include_router(protocols.router)
    root.include_router(extras.router)
    root.include_router(telemost.router)
    root.include_router(approval.router)
    root.include_router(incoming.router)
    return root