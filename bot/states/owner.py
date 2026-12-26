from aiogram.fsm.state import State, StatesGroup


class AddSponsor(StatesGroup):
    chat = State()
    title = State()
    link = State()
    kind = State()
    min_members = State()
    expiry = State()
    verification = State()


class AddPostChannel(StatesGroup):
    chat = State()


class AddAdmin(StatesGroup):
    user_id = State()


class VipSetting(StatesGroup):
    price = State()
    contact = State()
    grant = State()
    revoke = State()


class Broadcast(StatesGroup):
    content = State()
    confirm = State()
