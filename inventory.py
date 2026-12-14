"""
Сеточный инвентарь, схрон и экипировка в стиле Escape from Tarkov.

Предметы занимают ячейки (например, АК-74Н — 4x2). Поддерживаются:
    • поиск свободного места, стакинг и сортировка;
    • перетаскивание мышью между сетками;
    • схрон (личный сейф) с сохранением в JSON;
    • «кукла»: шлем, бронежилет, очки, маска, разгрузка, рюкзак;
    • карманы и внутренняя сетка разгрузки.
"""

from __future__ import annotations

from copy import deepcopy
import json
import os
import tempfile

import pygame

from characters import HEROES

START_ITEMS = [
    "АК-74Н", "Аптечка", "Бинт", "Бинт", "Патроны 5.45x39",
    "Доллары", "Ключ от офиса", "Магазин 5.45",
    "Броня 6Б13", "Шлем 6Б47", "Рюкзак «Беркут»", "ПП-19 «Витязь»",
    "Разгрузка «Смерч»", "Очки «Тактика»", "Маска «Альфа»",
]
START_EQUIPMENT = {"weapon": "АК-74Н", "armor": "Броня 6Б13",
                     "rig": "Разгрузка «Смерч»"}

CELL = 40
STASH_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stash.json")

# name: (ширина, высота, цвет, цена, категория)
BOSS_TROPHY = "Жетон Тагиллы"
ITEM_DB = {
    BOSS_TROPHY: (1, 1, (176, 104, 54), 100000, "valuable"),
    "АК-74Н": (4, 2, (64, 68, 60), 18500, "weapon"),
    "ПП «Шмель»": (2, 2, (80, 76, 66), 7500, "weapon"),
    "Жилет «Смена»": (2, 2, (103, 94, 76), 8800, "armor"),
    "ПП-19 «Витязь»": (3, 2, (70, 74, 62), 16000, "weapon"),
    "Магазин 5.45": (1, 2, (80, 84, 68), 3200, "mag"),
    "Приклад АК": (2, 1, (74, 70, 58), 4100, "mod"),
    "Глушитель": (2, 1, (58, 58, 54), 22000, "mod"),
    "Аптечка": (1, 2, (150, 148, 136), 7800, "med"),
    "Бинт": (1, 1, (168, 164, 152), 900, "med"),
    "Обезболивающее": (1, 1, (140, 150, 168), 6400, "med"),
    "Жгут": (1, 1, (140, 120, 110), 1200, "med"),
    "Шина": (1, 1, (122, 142, 134), 2900, "med"),
    "Морфин": (1, 1, (105, 136, 165), 12500, "med"),
    "Патроны 5.45x39": (1, 1, (126, 112, 70), 1200, "ammo"),
    "Патроны 9x19": (1, 1, (120, 108, 68), 900, "ammo"),
    "Рубли": (1, 1, (120, 132, 96), 1000, "money"),
    "Доллары": (1, 1, (110, 130, 92), 11500, "money"),
    "Золотая цепочка": (1, 1, (168, 140, 64), 24000, "valuable"),
    "Ключ от офиса": (1, 1, (176, 158, 92), 35000, "valuable"),
    "Скотч": (1, 1, (110, 100, 80), 2400, "junk"),
    "Гайка": (1, 1, (100, 100, 96), 600, "junk"),
    "Спички": (1, 1, (140, 100, 70), 1100, "junk"),
    "Сухари": (1, 1, (150, 124, 78), 800, "junk"),
    # экипировка
    "Броня 6Б13": (2, 2, (86, 96, 78), 42000, "armor"),
    "Броня «Заслон»": (2, 2, (78, 88, 74), 64000, "armor"),
    "Шлем 6Б47": (2, 2, (92, 92, 84), 26000, "helmet"),
    "Шлем «Альфа»": (2, 2, (84, 86, 88), 38000, "helmet"),
    "Очки «Тактика»": (1, 1, (86, 96, 104), 5200, "glasses"),
    "Очки «Стрелок»": (1, 1, (78, 88, 96), 3400, "glasses"),
    "Маска «Альфа»": (1, 1, (70, 74, 70), 9800, "mask"),
    "Маска «Лиса»": (1, 1, (96, 86, 74), 6400, "mask"),
    "Разгрузка «Смерч»": (2, 2, (92, 96, 76), 24000, "rig"),
    "Разгрузка «Тарзан»": (2, 2, (84, 90, 72), 33000, "rig"),
    "Рюкзак «Беркут»": (3, 2, (98, 86, 60), 15000, "backpack"),
    "Рюкзак «Сумка»": (2, 2, (104, 92, 66), 6000, "backpack"),
}

# броня/шлем: класс защиты, прочность, снижение урона
ARMOR_DB = {
    "Жилет «Смена»": (1, 18, 0.15),
    "Броня 6Б13": (3, 40, 0.35),
    "Броня «Заслон»": (4, 55, 0.45),
    "Шлем 6Б47": (2, 30, 0.15),
    "Шлем «Альфа»": (3, 36, 0.22),
}

# разгрузка: размер внутренней сетки (столбцы, строки)
RIG_DB = {
    "Разгрузка «Смерч»": (2, 3),
    "Разгрузка «Тарзан»": (3, 3),
}
DEFAULT_RIG = (2, 3)

# карманы оперативника: 2x2 ячейки
POCKETS = (2, 2)

# слоты «куклы»: ключ, подпись, допустимые категории, размер в ячейках
EQUIP_SLOTS = (
    ("weapon", "ОРУЖИЕ", ("weapon",), (4, 2)),
    ("armor", "БРОНЕЖИЛЕТ", ("armor",), (2, 2)),
    ("helmet", "ШЛЕМ", ("helmet",), (2, 2)),
    ("glasses", "ОЧКИ", ("glasses",), (1, 1)),
    ("mask", "МАСКА", ("mask",), (1, 1)),
    ("rig", "РАЗГРУЗКА", ("rig",), (2, 2)),
    ("backpack", "РЮКЗАК", ("backpack",), (3, 2)),
)
SLOT_SIZES = {key: size for key, _, _, size in EQUIP_SLOTS}
SLOT_LABELS = {key: label for key, label, _, _ in EQUIP_SLOTS}
SLOT_CATEGORIES = {key: cats for key, _, cats, _ in EQUIP_SLOTS}

SLOT_CELL = 28

# категории, которые складываются в стопки
STACKABLE = {"med", "ammo", "junk", "money"}
MAX_STACK = 99


def category_of(name: str) -> str:
    return ITEM_DB.get(name, (1, 1, (0, 0, 0), 0, "junk"))[4]


def make_item(name: str, x: int = 0, y: int = 0) -> dict:
    w, h, color, value, cat = ITEM_DB.get(
        name, (1, 1, (104, 100, 90), 500, "junk"))
    item = {
        "name": name, "x": x, "y": y, "w": w, "h": h,
        "color": color, "value": value, "category": cat,
        "count": 1, "stackable": cat in STACKABLE,
    }
    if name in ARMOR_DB:
        cls, dur, red = ARMOR_DB[name]
        item.update({"armor_class": cls, "durability": dur,
                     "max_durability": dur, "reduction": red})
    return item


def item_info(name: str) -> dict:
    return make_item(name)


def format_money(value: int) -> str:
    return f"{int(value):,} руб.".replace(",", " ")


# --------------------------------------------------------------------------- #
#  Сетка
# --------------------------------------------------------------------------- #
class Grid:
    def __init__(self, cols: int, rows: int, cell: int = CELL):
        self.cols = cols
        self.rows = rows
        self.cell = cell
        self.items: list[dict] = []
        self.rect = pygame.Rect(0, 0, cols * cell, rows * cell)

    # -------------------------------------------------------------- #
    def resize(self, cols: int, rows: int):
        self.cols = cols
        self.rows = rows
        self.rect.size = (cols * self.cell, rows * self.cell)
        for item in list(self.items):
            if not self.can_place(item, item["x"], item["y"], ignore=item):
                spot = self.find_spot(item)
                if spot is not None:
                    item["x"], item["y"] = spot

    def item_rect(self, item: dict) -> pygame.Rect:
        return pygame.Rect(
            self.rect.x + item["x"] * self.cell,
            self.rect.y + item["y"] * self.cell,
            item["w"] * self.cell,
            item["h"] * self.cell,
        )

    def can_place(self, item: dict, x: int, y: int, ignore=None) -> bool:
        if x < 0 or y < 0 or x + item["w"] > self.cols or y + item["h"] > self.rows:
            return False
        for other in self.items:
            if other is ignore:
                continue
            if self._overlap(other, x, y, item):
                return False
        return True

    @staticmethod
    def _overlap(other: dict, x: int, y: int, item: dict) -> bool:
        return (x < other["x"] + other["w"] and x + item["w"] > other["x"] and
                y < other["y"] + other["h"] and y + item["h"] > other["y"])

    def place(self, item: dict, x: int, y: int, ignore=None) -> bool:
        """Поставить предмет; одинаковые стопки объединяются."""
        if not self.can_place(item, x, y, ignore=ignore):
            return False
        if item.get("stackable"):
            for other in self.items:
                if other is item or other is ignore:
                    continue
                if (other["name"] == item["name"] and other.get("stackable")
                        and self._overlap(other, x, y, item)):
                    other["count"] = min(MAX_STACK,
                                         other.get("count", 1) + item.get("count", 1))
                    if item in self.items:
                        self.items.remove(item)
                    return True
        item["x"], item["y"] = x, y
        if not any(other is item for other in self.items):
            self.items.append(item)
        return True

    def find_spot(self, item: dict):
        for y in range(self.rows):
            for x in range(self.cols):
                if self.can_place(item, x, y):
                    return x, y
        return None

    def add(self, name: str):
        item = make_item(name)
        if item.get("stackable"):
            for other in self.items:
                if (other["name"] == name and other.get("stackable")
                        and other.get("count", 1) < MAX_STACK):
                    other["count"] = other.get("count", 1) + 1
                    return other
        spot = self.find_spot(item)
        if spot is None:
            return None
        item["x"], item["y"] = spot
        self.items.append(item)
        return item

    def remove(self, item: dict):
        if item in self.items:
            self.items.remove(item)

    def item_at(self, pos):
        for item in reversed(self.items):
            if self.item_rect(item).collidepoint(pos):
                return item
        return None

    def sort(self):
        ordered = sorted(self.items, key=lambda it: it["w"] * it["h"], reverse=True)
        self.items = []
        for item in ordered:
            spot = self.find_spot(item)
            if spot is not None:
                item["x"], item["y"] = spot
            self.items.append(item)

    def total_value(self) -> int:
        return sum(it.get("value", 0) * it.get("count", 1) for it in self.items)

    def item_count(self) -> int:
        return sum(item.get("count", 1) for item in self.items)

    # -------------------------------------------------------------- #
    def to_list(self):
        out = []
        for it in self.items:
            entry = {"name": it["name"], "x": it["x"], "y": it["y"]}
            if "durability" in it:
                entry["dur"] = it["durability"]
            if it.get("count", 1) > 1:
                entry["count"] = it["count"]
            out.append(entry)
        return out

    def load(self, data):
        self.items = []
        for entry in data:
            name = entry.get("name")
            if not name:
                continue
            item = make_item(name, entry.get("x", 0), entry.get("y", 0))
            if "dur" in entry and "durability" in item:
                item["durability"] = entry["dur"]
            if "count" in entry:
                item["count"] = max(1, min(MAX_STACK, int(entry["count"])))
            if self.can_place(item, item["x"], item["y"]):
                self.items.append(item)
            else:
                spot = self.find_spot(item)
                if spot is not None:
                    item["x"], item["y"] = spot
                    self.items.append(item)


# --------------------------------------------------------------------------- #
#  Отрисовка
# --------------------------------------------------------------------------- #
def _paint_item(surface, item, rect, font, alpha):
    tmp = pygame.Surface(rect.size, pygame.SRCALPHA)
    color = item["color"]
    tmp.fill((color[0], color[1], color[2], alpha))

    hi = (min(255, color[0] + 26), min(255, color[1] + 26),
          min(255, color[2] + 24), alpha)
    lo = (max(0, color[0] - 32), max(0, color[1] - 32),
          max(0, color[2] - 30), alpha)
    pygame.draw.line(tmp, hi, (1, 1), (rect.w - 2, 1))
    pygame.draw.line(tmp, hi, (1, 1), (1, rect.h - 2))
    pygame.draw.line(tmp, lo, (1, rect.h - 2), (rect.w - 2, rect.h - 2))
    pygame.draw.line(tmp, lo, (rect.w - 2, 1), (rect.w - 2, rect.h - 2))
    pygame.draw.rect(tmp, (20, 20, 18, alpha), (0, 0, rect.w, rect.h), 1)

    # значок класса брони
    if "armor_class" in item:
        tag = font.render(f"К{item['armor_class']}", True, (232, 230, 220))
        tag.set_alpha(alpha)
        tmp.blit(tag, (4, 3))

    label = item["name"]
    text = font.render(label, True, (232, 230, 220))
    if text.get_width() > rect.w - 8:
        while label and font.size(label)[0] > rect.w - 10:
            label = label[:-1]
        text = font.render(label or "", True, (232, 230, 220))
    text.set_alpha(alpha)
    tmp.blit(text, (rect.w // 2 - text.get_width() // 2,
                    rect.h // 2 - text.get_height() // 2))

    # количество в стопке
    if item.get("count", 1) > 1:
        cnt = font.render(f"x{item['count']}", True, (250, 240, 210))
        cnt.set_alpha(alpha)
        tmp.blit(cnt, (rect.w - cnt.get_width() - 3,
                       rect.h - cnt.get_height() - 1))

    surface.blit(tmp, rect.topleft)


def draw_item(surface, item, rect, font, alpha=255):
    _paint_item(surface, item, rect, font, alpha)


def draw_grid(surface, grid: Grid, font, drag_item=None, hover_item=None,
              label=None, dim=False):
    pygame.draw.rect(surface, (16, 16, 14), grid.rect)
    cell = grid.cell
    for j in range(grid.rows):
        for i in range(grid.cols):
            r = pygame.Rect(grid.rect.x + i * cell, grid.rect.y + j * cell, cell, cell)
            pygame.draw.rect(surface, (30, 30, 27), r)
            pygame.draw.rect(surface, (47, 47, 42), r, 1)

    if not dim:
        for item in grid.items:
            if item is drag_item:
                continue
            rect = grid.item_rect(item)
            draw_item(surface, item, rect, font)
            if item is hover_item:
                pygame.draw.rect(surface, (214, 195, 152), rect, 1)

    pygame.draw.rect(surface, (92, 88, 76), grid.rect, 2)
    if label:
        text = font.render(label, True, (124, 122, 113))
        surface.blit(text, (grid.rect.x, grid.rect.y - 14))


def draw_ghost(surface, item, topleft, cell, font):
    rect = pygame.Rect(topleft[0], topleft[1], item["w"] * cell, item["h"] * cell)
    draw_item(surface, item, rect, font, alpha=190)


# --------------------------------------------------------------------------- #
#  Перетаскивание
# --------------------------------------------------------------------------- #
def begin_drag(grid: Grid, pos):
    item = grid.item_at(pos)
    if item is None:
        return None, None
    rect = grid.item_rect(item)
    return item, (pos[0] - rect.x, pos[1] - rect.y)


def finish_drag(grid: Grid, item, offset, pos) -> bool:
    top_x = pos[0] - offset[0]
    top_y = pos[1] - offset[1]
    cx = int(round((top_x - grid.rect.x) / grid.cell))
    cy = int(round((top_y - grid.rect.y) / grid.cell))
    return grid.place(item, cx, cy, ignore=item)


def begin_drag_in(grids, pos):
    """Ищет предмет во всех сетках. Возвращает (предмет, смещение, сетка)."""
    for grid in grids:
        if grid is None:
            continue
        item = grid.item_at(pos)
        if item is not None:
            rect = grid.item_rect(item)
            return item, (pos[0] - rect.x, pos[1] - rect.y), grid
    return None, None, None


def drop_in(grids, owner, item, offset, pos) -> bool:
    """Переносит предмет в первую подходящую сетку из списка."""
    top_x = pos[0] - offset[0]
    top_y = pos[1] - offset[1]
    for grid in grids:
        if grid is None:
            continue
        cx = int(round((top_x - grid.rect.x) / grid.cell))
        cy = int(round((top_y - grid.rect.y) / grid.cell))
        if not (0 <= cx < grid.cols and 0 <= cy < grid.rows):
            continue
        if not grid.can_place(item, cx, cy, ignore=item):
            continue
        if owner is not grid:
            owner.remove(item)
        return grid.place(item, cx, cy, ignore=item)
    return False


def drop_centered(grid: Grid, item, pos) -> bool:
    """Кладёт предмет в сетку так, чтобы он был под курсором по центру."""
    cx = int(round((pos[0] - item["w"] * grid.cell / 2 - grid.rect.x) / grid.cell))
    cy = int(round((pos[1] - item["h"] * grid.cell / 2 - grid.rect.y) / grid.cell))
    return grid.place(item, cx, cy, ignore=item)


# --------------------------------------------------------------------------- #
#  Профиль: схрон + экипировка + карманы + разгрузка
# --------------------------------------------------------------------------- #
class Profile:
    START_MONEY = 350000

    def __init__(self, cols: int = 10, rows: int = 10, cell: int = CELL):
        self.load_failed = False
        self.equipment_durability = {}
        self.hero_id = None
        self.money = self.START_MONEY
        self.stash = Grid(cols, rows, cell)
        self.pockets = Grid(*POCKETS, cell=cell)
        self.rig = Grid(*DEFAULT_RIG, cell=cell)
        self.equipment = {key: None for key in SLOT_SIZES}

    # -------------------------------------------------------------- #
    def rig_dims(self):
        name = self.equipment.get("rig")
        return RIG_DB.get(name) if name else None

    def set_rig(self, name):
        self.equipment["rig"] = name
        dims = RIG_DB.get(name, DEFAULT_RIG) if name else DEFAULT_RIG
        self.rig.resize(*dims)
        for item in list(self.rig.items):
            if not self.rig.can_place(item, item["x"], item["y"], ignore=item):
                spot = self.rig.find_spot(item)
                if spot is not None:
                    item["x"], item["y"] = spot
                else:
                    self.rig.remove(item)
                    self.stash.add(item["name"])

    def clear_rig(self, pos=None) -> bool:
        """Сначала проверить, что в схрон войдут и разгрузка, и всё содержимое."""
        rig = self.equipped("rig")
        if not rig:
            return False
        stash = deepcopy(self.stash)
        if pos is None:
            if stash.add(rig["name"]) is None:
                return False
        elif not drop_centered(stash, rig, pos):
            return False
        for item in self.rig.items:
            for _ in range(item["count"]):
                added = stash.add(item["name"])
                if added is None:
                    return False
                if "durability" in item:
                    added["durability"] = item["durability"]
        self.stash.items = stash.items
        self.rig.items.clear()
        self.equipment["rig"] = None
        return True

    # -------------------------------------------------------------- #
    def load(self, defaults_items=(), defaults_equipment=None):
        self.load_failed = False
        try:
            with open(STASH_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("Invalid profile")
        except FileNotFoundError:
            data = {}
        except (OSError, ValueError):
            self.load_failed = True
            data = {}

        hero = data.get("hero")
        self.hero_id = hero if isinstance(hero, str) and hero in HEROES else None
        try:
            self.money = max(0, int(data.get("money", self.START_MONEY)))
        except (TypeError, ValueError):
            self.money = self.START_MONEY
        # Старые сохранения могут содержать пачки рублей прямо в схроне.
        stored = []
        for entry in data.get("items", []):
            if entry.get("name") == "Рубли":
                self.money += ITEM_DB["Рубли"][3] * int(entry.get("count", 1))
            else:
                stored.append(entry)
        self.stash.load(stored)
        self.pockets.load(data.get("pockets", []))

        raw_eq = data.get("equipment") or {}
        for key, cats in SLOT_CATEGORIES.items():
            name = raw_eq.get(key)
            if name and category_of(name) in cats:
                self.equipment[key] = name

        had_equipment = bool(raw_eq)
        self.equipment_durability = {
            key: max(0, min(ARMOR_DB[name][1], int(value)))
            for key, value in data.get("equipment_durability", {}).items()
            if (name := self.equipment.get(key)) in ARMOR_DB
        }
        if "equipment" not in data and defaults_equipment:
            for key, name in defaults_equipment.items():
                if self.equipment.get(key) is None:
                    self.equipment[key] = name
        if "items" not in data and not had_equipment:
            for name in defaults_items:
                self.stash.add(name)

        self.rig.resize(*(RIG_DB.get(self.equipment.get("rig")) or DEFAULT_RIG))
        self.rig.load(data.get("rig", []))

    def save(self):
        if self.load_failed:
            return False
        data = {
            "items": self.stash.to_list(),
            "equipment": {k: v for k, v in self.equipment.items() if v},
            "pockets": self.pockets.to_list(),
            "rig": self.rig.to_list(),
            "money": self.money,
        }
        if self.equipment_durability:
            data["equipment_durability"] = self.equipment_durability
        if self.hero_id:
            data["hero"] = self.hero_id
        temporary = None
        try:
            with tempfile.NamedTemporaryFile("w", dir=os.path.dirname(STASH_PATH),
                                             encoding="utf-8", delete=False) as f:
                temporary = f.name
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(temporary, STASH_PATH)
        except OSError:
            if temporary:
                try:
                    os.unlink(temporary)
                except OSError:
                    pass
            return False
        return True

    def equipped(self, key):
        name = self.equipment.get(key)
        if not name:
            return None
        item = make_item(name)
        if key in self.equipment_durability:
            item["durability"] = self.equipment_durability[key]
        return item


# --------------------------------------------------------------------------- #
#  Совместимые обёртки
# --------------------------------------------------------------------------- #
def load_stash(grid: Grid, defaults=()):
    profile = Profile()
    profile.load(defaults_items=defaults)
    grid.load(profile.stash.to_list())


def save_stash(grid: Grid):
    profile = Profile()
    profile.load()
    profile.stash = grid
    profile.save()


def add_to_stash(items, profile=None, overflow=None):
    """Зачислить добычу и сохранить состояние экипировки одним действием."""
    if profile is None:
        profile = Profile()
        profile.load()
    for item in items:
        if isinstance(item, dict):
            name = item["name"]
            count = item.get("count", 1)
        else:
            name, count = str(item), 1
        if name == "Рубли":
            profile.money += ITEM_DB[name][3] * count
            continue
        for i in range(count):
            added = profile.stash.add(name)
            if added is None:
                if overflow is not None:
                    overflow.append(count - i)
                break
            if isinstance(item, dict) and "durability" in item:
                added["durability"] = item["durability"]
    return profile.save()
