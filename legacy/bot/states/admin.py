"""Admin panel FSM holatlari."""

from aiogram.fsm.state import State, StatesGroup


class AddMovie(StatesGroup):
    title = State()
    code = State()
    year = State()
    movie_type = State()
    genres = State()
    country = State()
    language = State()
    quality = State()
    duration = State()
    rating = State()
    actors = State()
    director = State()
    description_uz = State()
    description_ru = State()
    poster = State()
    video = State()
    trailer = State()
    premium = State()
    price = State()
    confirm = State()


class AddSerial(StatesGroup):
    title = State()
    code = State()
    year = State()
    genres = State()
    country = State()
    language = State()
    quality = State()
    description_uz = State()
    description_ru = State()
    poster = State()
    premium = State()
    price = State()
    season = State()
    episode_num = State()
    episode_title = State()
    episode_video = State()
    more_episodes = State()
    confirm = State()


class EditMovie(StatesGroup):
    choose_movie = State()
    choose_field = State()
    enter_value = State()
    choose_genres = State()


class AddEpisode(StatesGroup):
    season = State()
    number = State()
    title = State()
    video = State()
    more = State()


class DeleteMovie(StatesGroup):
    enter_code = State()
    confirm = State()


class Broadcast(StatesGroup):
    message = State()
    confirm = State()


class PostMovie(StatesGroup):
    enter_code = State()
