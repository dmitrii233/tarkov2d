"""Игровые состояния в рейде. Время указано в секундах игрового таймера."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Medicine:
    duration: float
    description: str


# Порядок соответствует горячим клавишам.
MEDS = {
    "Аптечка": Medicine(3.0, "Восстанавливает до 40 HP"),
    "Бинт": Medicine(1.8, "Лёгкое кровотечение"),
    "Жгут": Medicine(2.2, "Сильное кровотечение"),
    "Шина": Medicine(3.5, "Перелом ноги"),
    "Обезболивающее": Medicine(1.5, "Подавляет боль на 45 с"),
    "Морфин": Medicine(1.0, "Снимает штрафы боли и перелома на 75 с"),
}
KEYS = tuple(MEDS)


class Condition:
    def __init__(self):
        self.bleeding = 0
        self.stagger = 0.0
        self.hit_timer = 0.0
        self.recent_hit = ""
        self.fracture = False
        self.pain = 0.0
        self.relief = 0.0
        self.morphine = 0.0
        self.pending = None
        self.remaining = 0.0

    def injure(self, damage, roll, zone=None):
        if damage <= 0:
            return
        # Тяжесть последствий зависит от фактической потери HP.
        severity = min(1, max(0, (damage - 10) / 25))
        if roll < .06 + .09 * severity and damage >= 4:
            self.bleeding = 2
        elif roll < .22 + .10 * severity:
            self.bleeding = min(2, self.bleeding + 1)
        elif zone in (None, "Нога") and roll < .29 + .24 * severity:
            self.fracture = True
        elif roll < .46 + .28 * severity:
            self.pain = 90.0

    @property
    def limp(self):
        return self.fracture and not self.morphine

    @property
    def hurting(self):
        return self.pain > 0 and not (self.relief or self.morphine)

    @property
    def speed_factor(self):
        factor = .55 if self.limp else 1.0
        if self.hurting:
            factor *= .82
        if self.stagger:
            factor *= .65
        return min(factor, .5) if self.pending else factor

    def labels(self):
        if self.bleeding:
            yield ("Лёгкое кровотечение · 2" if self.bleeding == 1 else "Сильное кровотечение · 3")
        if self.fracture:
            yield "Перелом ноги · 4"
        if self.hurting:
            yield "Боль · 5 / 6"
        if self.morphine:
            yield f"Морфин · {math.ceil(self.morphine)} с"
        elif self.relief:
            yield f"Обезболивание · {math.ceil(self.relief)} с"

    def useful(self, player, name):
        return {
            "Аптечка": player.health < player.max_health,
            "Бинт": self.bleeding == 1,
            "Жгут": self.bleeding == 2,
            "Шина": self.fracture,
            "Обезболивающее": self.hurting,
            "Морфин": self.hurting or self.limp,
        }.get(name, False)

    def begin(self, player, item):
        if self.pending:
            return "Лечение уже начато"
        if not item:
            return "Нет в снаряжении"
        if item["name"] not in MEDS:
            return "Выберите медикамент"
        if not self.useful(player, item["name"]):
            return "Сейчас не требуется"
        self.pending = item
        self.remaining = MEDS[item["name"]].duration
        return ""

    def cancel(self):
        self.pending = None
        self.remaining = 0

    def tick(self, player, dt, consume):
        for attr in ("pain", "relief", "morphine", "stagger", "hit_timer"):
            setattr(self, attr, max(0, getattr(self, attr) - dt))
        player.health = max(0, player.health - (0, .45, 1.65)[self.bleeding] * dt)
        if player.health <= 0:
            player.alive = False
            self.cancel()
            return
        if not self.pending:
            return
        self.remaining -= dt
        if self.remaining > 1e-8:
            return
        item = self.pending
        name = item["name"]
        self.cancel()
        if not self.useful(player, name):
            return "Состояние изменилось. Лечение отменено"
        if not consume(item):
            return "Не удалось списать предмет. Лечение отменено"
        if name == "Аптечка":
            player.health = min(player.max_health, player.health + 40)
        elif name in ("Бинт", "Жгут"):
            self.bleeding = 0
        elif name == "Шина":
            self.fracture = False
        elif name == "Обезболивающее":
            self.relief = 45
        elif name == "Морфин":
            self.morphine = 75
        return "Использовано · " + name


def pack(profile, player):
    """Снаряжение в рейде хранит ссылку на исходную стопку до её списания."""
    for source, target in ((profile.pockets, player.pockets), (profile.rig, player.rig)):
        if target is not None:
            for original in source.items:
                target.items.append(dict(original, origin=(source, original)))


def loot_count(item):
    origin = item.get("origin")
    return item["count"] - (origin[1]["count"] if origin else 0)


def consume(profile, grids, item):
    owner = next((g for g in grids if g and any(it is item for it in g.items)), None)
    if owner is None or item["count"] <= 0:
        return False
    # В смешанной стопке сначала используем найденные в рейде расходники.
    if not loot_count(item):
        source, original = item["origin"]
        index = source.items.index(original)
        original["count"] -= 1
        if not original["count"]:
            source.items.pop(index)
        if not profile.save():
            if not original["count"]:
                source.items.insert(index, original)
            original["count"] += 1
            return False
    item["count"] -= 1
    if not item["count"]:
        owner.remove(item)
    return True
