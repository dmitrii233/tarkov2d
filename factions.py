"""Роли рейда и временное снаряжение Дикого."""
from dataclasses import dataclass
import random

import inventory

PMC = "ЧВК"
SCAV = "Дикий"
BEAR = "BEAR"
USEC = "USEC"


@dataclass(frozen=True)
class Company:
    coat: str
    color: tuple
    armor: str
    accessory: str
    patrol_speed: int
    chase_speed: int
    description: str


COMPANIES = {
    BEAR: Company("bear", (204, 182, 112), "Броня «Заслон»", "Шлем 6Б47",
                  36, 85, "Тяжёлая броня и медленный патруль"),
    USEC: Company("usec", (130, 189, 215), "Броня 6Б13", "Очки «Тактика»",
                  54, 110, "Лёгкий комплект и быстрый патруль"),
}

PMC_PATROLS = {
    "ground": ((26, 33, USEC, "Rook"), (49, 24, BEAR, "Кварц")),
    "mezzanine": ((43, 29, BEAR, "Шторм"), (26, 11, USEC, "Flint")),
    "gantry": ((30, 11, USEC, "Frost"), (49, 22, BEAR, "Иней")),
    "tunnel": ((32, 22, BEAR, "Гранит"), (48, 38, USEC, "Ridge")),
}


def scav_kit():
    kit = inventory.Profile()
    kit.equipment["weapon"] = random.choice(("ПП-19 «Витязь»", "ПП «Шмель»"))
    if random.random() < .45:
        kit.equipment["backpack"] = "Рюкзак «Сумка»"
    if random.random() < .35:
        kit.equipment["armor"] = "Жилет «Смена»"
        kit.equipment_durability["armor"] = random.randint(6, 14)
    kit.pockets.add(random.choice(("Бинт", "Бинт", "Жгут")))
    if random.random() < .5:
        kit.pockets.add(random.choice(("Сухари", "Спички", "Скотч")))
    return kit
