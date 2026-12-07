"""Образы оперативников и имена обитателей завода."""

from dataclasses import dataclass
from pathlib import Path
import random

ASSETS = Path(__file__).with_name("assets")


@dataclass(frozen=True)
class Hero:
    callsign: str
    name: str
    occupation: str
    portrait: str
    coat: str


HEROES = {
    "grach": Hero("ГРАЧ", "Илья Корнев", "Путевой обходчик", "grach.jpg", "olive"),
    "kremen": Hero("КРЕМЕНЬ", "Марк Седов", "Сменный мастер", "kremen.jpg", "slate"),
}
FIRST_NAMES = (
    "Генка",
    "Тихон",
    "Ромка",
    "Костя",
    "Макар",
    "Лёха",
    "Федот",
    "Митяй",
    "Игнат",
    "Павлик",
    "Лёня",
    "Глеб",
    "Яша",
    "Сёмка",
    "Боря",
    "Рустам",
    "Женёк",
    "Вадик",
    "Стас",
    "Мишка",
)
NICKNAMES = (
    "Копоть",
    "Мазут",
    "Рельс",
    "Шкипер",
    "Чугун",
    "Шорох",
    "Молоток",
    "Щербатый",
    "Пломба",
    "Кипяток",
    "Гудок",
    "Шпала",
    "Клещ",
    "Рябой",
    "Сиплый",
    "Хмурый",
    "Аргон",
    "Буксир",
    "Картуз",
    "Флюс",
    "Свисток",
)
SCAV_LOOKS = tuple(
    (coat, headwear, pack)
    for coat in ("rust", "slate", "ochre", "pine", "ash")
    for headwear in ("cap", "helmet", "fur", "goggles")
    for pack in (False, True)
)


def raid_names(count):
    return iter(
        random.sample([f"{first} {nick}" for first in FIRST_NAMES for nick in NICKNAMES], count)
    )
