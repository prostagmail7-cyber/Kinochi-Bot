from aiogram.fsm.state import State, StatesGroup


class AddMovie(StatesGroup):
    title = State()
    original_title = State()
    year = State()
    country = State()
    genres = State()
    rating = State()
    description = State()
    kind = State()
    vip = State()
    poster = State()
    q480 = State()
    q720 = State()
    q1080 = State()
    confirm = State()


class EditMovie(StatesGroup):
    value = State()
    replace_quality = State()


class AddEpisode(StatesGroup):
    season = State()
    title = State()
    q480 = State()
    q720 = State()
    q1080 = State()
    confirm = State()


class EditEpisode(StatesGroup):
    title = State()
    replace_quality = State()


class FindMovie(StatesGroup):
    query = State()
