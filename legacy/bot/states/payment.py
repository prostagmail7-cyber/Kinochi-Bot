"""To'lov va promo FSM holatlari."""

from aiogram.fsm.state import State, StatesGroup


class PromoState(StatesGroup):
    enter_code = State()


class PaymentWait(StatesGroup):
    waiting = State()
