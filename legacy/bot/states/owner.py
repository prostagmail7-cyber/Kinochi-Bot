"""Owner panel FSM holatlari."""

from aiogram.fsm.state import State, StatesGroup


class AddChannel(StatesGroup):
    chat_id = State()


class AddAdmin(StatesGroup):
    tg_id = State()


class SetPrice(StatesGroup):
    value = State()


class CreatePromo(StatesGroup):
    code = State()
    days = State()
    max_uses = State()


class EditSetting(StatesGroup):
    value = State()
