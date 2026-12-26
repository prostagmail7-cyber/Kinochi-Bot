"""Qidiruv FSM holatlari."""

from aiogram.fsm.state import State, StatesGroup


class SearchState(StatesGroup):
    query = State()


class FilterState(StatesGroup):
    choose = State()
