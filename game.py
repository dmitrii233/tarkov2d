"""
Завод (Factory) — первая локация Escape from Tarkov 2D.

Вид сверху. Литейный зал, служебный ярус, крановые мостки и техтоннели.
Цель рейда: собрать лут и уйти через один из выходов.

Управление:
    WASD / стрелки — движение
    Мышь           — прицеливание
    ЛКМ            — огонь
    R              — перезарядка
    E              — обыскать контейнер или перейти по лестнице
    Shift          — бег (тратит выносливость)
    Ctrl           — присесть
    TAB            — инвентарь
    Esc            — пауза
"""

from __future__ import annotations

import math
import random

import pygame

import factory_art
from factory_layout import ENTRY, GRID_SIZE, LEVEL_NAMES, PLANS, STAIRS
import inventory
from characters import HEROES, SCAV_LOOKS, raid_names

# --------------------------------------------------------------------------- #
#  Константы мира
# --------------------------------------------------------------------------- #
TILE = 32
GW, GH = GRID_SIZE
WW, WH = GW * TILE, GH * TILE
FPS = 60

C_WALL = (33, 33, 31)
C_WALL_FACE = (47, 47, 43)
C_WALL_TOP = (24, 24, 22)
C_ACCENT = (154, 136, 102)
C_ACCENT_HI = (214, 195, 152)
C_TEXT = (208, 206, 197)
C_DIM = (124, 122, 113)
C_FAINT = (88, 87, 80)
C_RED = (196, 74, 60)
C_GREEN = (104, 186, 118)
C_STAMINA = (196, 168, 84)
C_PANEL = (16, 16, 14)

LOOT_TABLE = {
    "crate": ["Патроны 5.45x39", "Бинт", "Скотч", "Гайка", "Спички", "Сухари", "Рубли"],
    "safe": ["Рубли", "Доллары", "Золотая цепочка", "Ключ от офиса", "Патроны 9x19"],
    "weapon": ["АК-74Н", "Магазин 5.45", "Приклад АК", "Глушитель"],
    "med": ["Аптечка", "Бинт", "Обезболивающее", "Жгут"],
}

LOOT_LABEL = {"crate": "ЯЩИК", "safe": "СЕЙФ", "weapon": "ОРУЖ.", "med": "МЕД."}
LOOT_COLOR = {
    "crate": (118, 90, 54),
    "safe": (96, 98, 102),
    "weapon": (74, 86, 60),
    "med": (150, 148, 138),
}

# --------------------------------------------------------------------------- #
#  Утилиты
# --------------------------------------------------------------------------- #
def load_font(size: int, bold: bool = False) -> "pygame.font.Font":
    return pygame.font.SysFont("bahnschrift,segoeui,tahoma,arial", size, bold=bold)


def render_spaced(font, text, color, spacing=0):
    if spacing == 0:
        return font.render(text, True, color)
    glyphs = [font.render(ch, True, color) for ch in text]
    if not glyphs:
        return pygame.Surface((1, font.get_height()), pygame.SRCALPHA)
    width = sum(g.get_width() for g in glyphs) + spacing * (len(glyphs) - 1)
    surf = pygame.Surface((max(1, width), font.get_height()), pygame.SRCALPHA)
    x = 0
    for g in glyphs:
        surf.blit(g, (x, 0))
        x += g.get_width() + spacing
    return surf


def make_radial(size: int = 192, power: float = 1.8) -> pygame.Surface:
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    half = size / 2.0
    for y in range(size):
        dy = (y - half) / half
        for x in range(size):
            dx = (x - half) / half
            d = math.hypot(dx, dy)
            if d >= 1.0:
                continue
            a = int((1.0 - d) ** power * 255)
            surf.set_at((x, y), (0, 0, 0, a))
    return surf


def draw_bar(surf, rect, value, max_value, color, bg=(38, 38, 34)):
    pygame.draw.rect(surf, bg, rect)
    w = int(rect.w * max(0.0, min(1.0, value / max_value)))
    if w > 0:
        pygame.draw.rect(surf, color, (rect.x, rect.y, w, rect.h))
    pygame.draw.rect(surf, (72, 72, 65), rect, 1)


def panel(surf, rect, alpha=150):
    s = pygame.Surface(rect.size, pygame.SRCALPHA)
    s.fill((C_PANEL[0], C_PANEL[1], C_PANEL[2], alpha))
    surf.blit(s, rect.topleft)
    pygame.draw.rect(surf, (56, 56, 49), rect, 1)


# --------------------------------------------------------------------------- #
#  Карта завода
# --------------------------------------------------------------------------- #
class FactoryMap:
    def __init__(self, level="ground"):
        self.level = level
        self.stairs = {}
        self.grid = [[1] * GW for _ in range(GH)]
        self.props = []
        self.loot = []
        self.extracts = []
        self.lamps = []
        self.rooms = []
        self.spawn_px = tuple(v * TILE + TILE // 2 for v in ENTRY)
        self._build()

    # -------------------------------------------------------------- #
    def carve(self, x, y, w, h):
        for j in range(max(0, y), min(GH, y + h)):
            for i in range(max(0, x), min(GW, x + w)):
                self.grid[j][i] = 0

    def room(self, x, y, w, h, name):
        self.carve(x, y, w, h)
        self.rooms.append((x, y, w, h, name))

    def add_prop(self, tx, ty, tw, th, kind):
        for j in range(ty, ty + th):
            for i in range(tx, tx + tw):
                if 0 <= i < GW and 0 <= j < GH:
                    self.grid[j][i] = 1
        self.props.append({
            "rect": pygame.Rect(tx * TILE, ty * TILE, tw * TILE, th * TILE),
            "kind": kind,
        })

    def add_loot(self, tx, ty, kind):
        if 0 <= tx < GW and 0 <= ty < GH:
            self.grid[ty][tx] = 1
        self.loot.append({
            "rect": pygame.Rect(tx * TILE + 3, ty * TILE + 3, TILE - 6, TILE - 6),
            "kind": kind,
            "opened": False,
        })

    def lamp(self, tx, ty, radius):
        self.lamps.append((tx * TILE + TILE // 2, ty * TILE + TILE // 2, radius))

    # -------------------------------------------------------------- #
    def _build(self):
        plan = PLANS[self.level]
        for room in plan.rooms:
            self.room(*room)
        for passage in plan.passages:
            self.carve(*passage)
        for lower, upper, x, y in STAIRS:
            if self.level in (lower, upper):
                other = upper if self.level == lower else lower
                self.stairs.setdefault(other, []).append(pygame.Rect(x*TILE, y*TILE, TILE, TILE))

        # Границы стен до добавления оборудования и контейнеров.
        self.structure = [row.copy() for row in self.grid]
        self.wall_edges = []
        for y, row in enumerate(self.grid):
            for x, solid in enumerate(row):
                if solid:
                    continue
                cell = pygame.Rect(x * TILE, y * TILE, TILE, TILE)
                for dx, dy, a, b in ((-1, 0, cell.topleft, cell.bottomleft),
                                     (1, 0, cell.topright, cell.bottomright),
                                     (0, -1, cell.topleft, cell.topright),
                                     (0, 1, cell.bottomleft, cell.bottomright)):
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < GW and 0 <= ny < GH) or self.grid[ny][nx]:
                        self.wall_edges.append((a, b))

        for args in plan.lamps:
            self.lamp(*args)
        for args in plan.equipment:
            self.add_prop(*args)
        for args in plan.loot:
            self.add_loot(*args)
        for x, y, w, h, name in plan.exits:
            self.extracts.append({"name": name, "rect": pygame.Rect(x*TILE, y*TILE, w*TILE, h*TILE)})

    # -------------------------------------------------------------- #
    def patrol_points(self, px, py, count=4):
        pts = []
        tx, ty = int(px // TILE), int(py // TILE)
        tries = 0
        while len(pts) < count and tries < 120:
            tries += 1
            nx = tx + random.randint(-6, 6)
            ny = ty + random.randint(-6, 6)
            if 0 <= nx < GW and 0 <= ny < GH and self.grid[ny][nx] == 0:
                pts.append((nx * TILE + TILE // 2, ny * TILE + TILE // 2))
        if not pts:
            pts = [(px, py)]
        return pts

    # -------------------------------------------------------------- #
    def build_surface(self, lower_view=None) -> pygame.Surface:
        surf = factory_art.concrete((WW, WH), self.props)
        factory_art.draw_floor_details(surf, self.level, self.rooms, TILE)
        factory_art.draw_service_channels(surf, self.props)
        if lower_view is not None:
            lower_view = lower_view.copy()
            lower_view.fill((62, 67, 72), special_flags=pygame.BLEND_RGB_MULT)
            for x, y, w, h in PLANS[self.level].passages:
                deck = pygame.Rect(x*TILE, y*TILE, w*TILE, h*TILE)
                factory_art.draw_grating(surf, lower_view, deck)

        def floor_at(i, j):
            return 0 <= i < GW and 0 <= j < GH and self.structure[j][i] == 0

        for prop in self.props:
            if prop["kind"] in factory_art.EQUIPMENT_ART:
                continue
            r = prop["rect"]
            shade = pygame.Surface((r.w + 10, r.h + 10), pygame.SRCALPHA)
            pygame.draw.rect(shade, (18, 18, 14, 38), shade.get_rect(), border_radius=6)
            pygame.draw.rect(shade, (18, 18, 14, 75), shade.get_rect().inflate(-5, -5),
                             border_radius=4)
            surf.blit(shade, (r.x - 5, r.y - 5))

        # стены
        for j in range(GH):
            for i in range(GW):
                if floor_at(i, j):
                    continue
                rect = pygame.Rect(i * TILE, j * TILE, TILE, TILE)
                if lower_view is not None:
                    surf.blit(lower_view, rect, rect)
                else:
                    pygame.draw.rect(surf, C_WALL, rect)
                if floor_at(i, j + 1):
                    pygame.draw.rect(surf, C_WALL_FACE, (rect.x, rect.bottom - 7, TILE, 7))
                if floor_at(i, j - 1):
                    pygame.draw.line(surf, C_WALL_TOP, (rect.x, rect.y), (rect.right, rect.y))
                if floor_at(i - 1, j):
                    pygame.draw.line(surf, (41, 41, 38), (rect.x, rect.y), (rect.x, rect.bottom))
                if floor_at(i + 1, j):
                    pygame.draw.line(surf, (41, 41, 38),
                                     (rect.right - 1, rect.y), (rect.right - 1, rect.bottom))

        factory_art.draw_wall_trim(surf, self.wall_edges, self.level, TILE, self.structure)
        # статичные объекты
        for prop in self.props:
            self._draw_prop(surf, prop)

        for destination, landings in self.stairs.items():
            for rect in landings:
                factory_art.draw_stairs(surf, rect, LEVEL_NAMES[destination])

        return surf

    # -------------------------------------------------------------- #
    def _draw_prop(self, surf, prop):
        r = prop["rect"]
        kind = prop["kind"]

        def bevel(color, hi=(+28, +28, +24), lo=(-22, -22, -20)):
            pygame.draw.rect(surf, color, r)
            hi_c = tuple(max(0, min(255, c + hi[i])) for i, c in enumerate(color))
            lo_c = tuple(max(0, min(255, c + lo[i])) for i, c in enumerate(color))
            pygame.draw.line(surf, hi_c, (r.x, r.y), (r.right - 1, r.y))
            pygame.draw.line(surf, hi_c, (r.x, r.y), (r.x, r.bottom - 1))
            pygame.draw.line(surf, lo_c, (r.x, r.bottom - 1), (r.right - 1, r.bottom - 1))
            pygame.draw.line(surf, lo_c, (r.right - 1, r.y), (r.right - 1, r.bottom - 1))

        if kind in factory_art.EQUIPMENT_ART:
            factory_art.draw_equipment(surf, kind, r)
        elif kind == "container":
            factory_art.draw_container(surf,r)
        elif kind == "shelf":
            bevel((78, 68, 48))
            for y in range(r.y + 8, r.bottom - 6, 12):
                pygame.draw.rect(surf, (58, 50, 36), (r.x + 3, y, r.w - 6, 6))
                pygame.draw.line(surf, (96, 84, 60), (r.x + 3, y), (r.right - 3, y))
        elif kind == "desk":
            bevel((92, 74, 52))
            pygame.draw.rect(surf, (30, 32, 32), (r.x + 5, r.y + 5, 9, 6))
            pygame.draw.rect(surf, (54, 58, 54), (r.x + 5, r.y + 5, 9, 4))
        elif kind == "pillar":
            pygame.draw.rect(surf, (60, 60, 56), r)
            pygame.draw.rect(surf, (106, 104, 92), r.inflate(-4, -4), border_radius=2)
            pygame.draw.rect(surf, (84, 85, 76), r.inflate(-8, -8))
            for x in (r.left + 3, r.right - 4):
                for y in (r.top + 3, r.bottom - 4):
                    pygame.draw.circle(surf, (49, 51, 46), (x, y), 2)
                    surf.set_at((x - 1, y - 1), (156, 151, 127))
            for x in range(r.x + 4, r.right - 5, 8):
                pygame.draw.line(surf, (162, 133, 74), (x, r.bottom - 3),
                                 (x + 3, r.bottom - 6), 2)
        elif kind == "pipe":
            color = (92, 94, 90)
            if r.w >= r.h:
                pygame.draw.rect(surf, color, (r.x, r.centery - 5, r.w, 10))
                pygame.draw.line(surf, (128, 130, 124), (r.x, r.centery - 4),
                                 (r.right, r.centery - 4))
                pygame.draw.line(surf, (58, 60, 56), (r.x, r.centery + 4),
                                 (r.right, r.centery + 4))
            else:
                pygame.draw.rect(surf, color, (r.centerx - 5, r.y, 10, r.h))
                pygame.draw.line(surf, (128, 130, 124), (r.centerx - 4, r.y),
                                 (r.centerx - 4, r.bottom))
                pygame.draw.line(surf, (58, 60, 56), (r.centerx + 4, r.y),
                                 (r.centerx + 4, r.bottom))
        elif kind == "conveyor":
            pygame.draw.rect(surf, (52, 52, 50), r)
            pygame.draw.rect(surf, (71, 76, 71), r.inflate(-3, -4), 2)
            for x in range(r.x + 4, r.right - 4, 9):
                pygame.draw.line(surf, (35, 39, 37), (x, r.y + 5), (x, r.bottom - 5), 4)
                pygame.draw.line(surf, (108, 112, 101), (x+1, r.y + 5), (x+1, r.bottom - 5))
            pygame.draw.line(surf, (34, 34, 32), (r.x, r.bottom - 1), (r.right, r.bottom - 1))
        elif kind == "crates":
            bevel((112, 86, 52))
            pygame.draw.line(surf, (76, 58, 34), (r.x + 4, r.y + 4), (r.right - 4, r.bottom - 4), 2)
            pygame.draw.line(surf, (76, 58, 34), (r.right - 4, r.y + 4), (r.x + 4, r.bottom - 4), 2)
        else:
            bevel((70, 70, 66))

    # -------------------------------------------------------------- #
    def build_minimap(self, scale=2):
        w, h = GW * scale, GH * scale
        mini = pygame.Surface((w, h))
        mini.fill((10, 10, 10))
        for j in range(GH):
            for i in range(GW):
                if self.grid[j][i] == 0:
                    color = (74, 74, 68) if (i + j) % 2 else (68, 68, 62)
                    mini.fill(color, (i * scale, j * scale, scale, scale))
        for landings in self.stairs.values():
            for r in landings:
                pygame.draw.rect(mini, (91, 189, 213), (r.x // TILE * scale - 1,
                                 r.y // TILE * scale - 1, scale + 2, scale + 2))
        return mini


# --------------------------------------------------------------------------- #
#  Сущности
# --------------------------------------------------------------------------- #
class Player:
    def __init__(self, x, y, rows=4, weapon=None, rig_dims=None):
        self.x = float(x)
        self.y = float(y)
        self.stride = 0.0
        self.walking = False
        self.draw_angle = 0.0
        self.facing = 0
        self.r = 11.0
        self.angle = 0.0
        self.health = 100.0
        self.max_health = 100.0
        self.stamina = 100.0
        self.weapon = weapon
        self.mag = 30 if weapon else 0
        self.mag_size = 30 if weapon else 0
        self.reserve = 120 if weapon else 0
        self.reload_timer = 0.0
        self.fire_timer = 0.0
        self.alive = True
        self.inventory = inventory.Grid(6, rows, 40)
        self.pockets = inventory.Grid(*inventory.POCKETS, cell=40)
        self.rig = (inventory.Grid(rig_dims[0], rig_dims[1], 40)
                    if rig_dims else None)
        self.moving = False
        self.sprinting = False
        self.crouch = False


class Scav:
    def __init__(self, x, y, waypoints, name, look):
        self.name = name
        self.look = look
        self.x = float(x)
        self.y = float(y)
        self.stride = 0.0
        self.walking = False
        self.draw_angle = 0.0
        self.facing = 0
        self.r = 11.0
        self.hp = 60.0
        self.max_hp = 60.0
        self.angle = random.uniform(0, math.tau)
        self.draw_angle = self.angle
        self.facing = round(self.angle * 4/math.pi) % 8
        self.waypoints = waypoints
        self.wp = 0
        self.state = "patrol"
        self.lost = 0.0
        self.fire_timer = random.uniform(0.6, 1.6)
        self.alive = True
        self.hit_flash = 0.0
        self.seen = False
        self.alerted = False
        self.reaction = 0.0


# --------------------------------------------------------------------------- #
#  Рейд
# --------------------------------------------------------------------------- #
class FactoryRaid:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("ЗАВОД — ESCAPE FROM TARKOV 2D")
        self.screen = pygame.display.set_mode((1280, 720), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()

        self.f_big = load_font(36, True)
        self.f_med = load_font(20, True)
        self.f_small = load_font(14)
        self.f_small_bold = load_font(14, True)
        self.f_tiny = load_font(11)
        self.f_mono = pygame.font.SysFont("consolas", 15, bold=True)

        self.light_sprite = make_radial(192, 1.8)
        population = sum(len(plan.patrols) for plan in PLANS.values())
        self.names = raid_names(population)
        self.looks = iter(random.sample(SCAV_LOOKS, population))
        self.scav_sprites = {}
        self.floors = {}
        self._activate_floor("ground")

        # экипировка из схрона
        self.profile = inventory.Profile()
        self.profile.load()
        self.weapon_name = self.profile.equipment.get("weapon")
        self.armor = self.profile.equipped("armor")
        self.helmet = self.profile.equipped("helmet")
        backpack = self.profile.equipment.get("backpack")
        rows = 4 + (1 if backpack else 0)

        self.player = Player(*self.map.spawn_px, rows=rows,
                             weapon=self.weapon_name,
                             rig_dims=self.profile.rig_dims())
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.tracers = []
        self.particles = []
        self.flashes = []
        self.toasts = []

        self.shake = 0.0
        self.damage_flash = 0.0
        self.kills = 0
        self.raid_time = 8 * 60.0
        self.raid_total = 8 * 60.0
        self.extract_progress = 0.0
        self.extract_name = ""
        self.state = "play"
        self.running = True
        self.result = None
        self.time = 0.0
        self.intro = 1.0
        self.show_inventory = False
        self.drag_item = None
        self.drag_off = (0, 0)
        self.drag_owner = None

        hero = HEROES[self.profile.hero_id or "grach"]
        self.player_sprites = factory_art.ActorSprites(
            coat=hero.coat, armed=bool(self.weapon_name), pack=bool(backpack),
            headwear="helmet" if self.helmet else "cap", scarf=self.profile.hero_id == "kremen")
        self._light_cache = {}
        self._layout_inventory()

    # -------------------------------------------------------------- #
    #  Служебное
    # -------------------------------------------------------------- #
    def _activate_floor(self, level):
        if level not in self.floors:
            layout = FactoryMap(level)
            lower = self.floors["ground"][1] if level in ("mezzanine", "gantry") else None
            world = layout.build_surface(lower)
            scavs = []
            for tx, ty in PLANS[level].patrols:
                x, y = (tx + 0.5) * TILE, (ty + 0.5) * TILE
                look = next(self.looks)
                coat, headwear, pack = look
                self.scav_sprites[look] = factory_art.ActorSprites(coat=coat, headwear=headwear, pack=pack)
                scavs.append(Scav(x, y, layout.patrol_points(x, y), next(self.names), look))
            lights = factory_art.build_lightmap((WW, WH), layout.lamps, layout.wall_edges,
                                                layout.props, self.light_sprite)
            self.floors[level] = layout, world, layout.build_minimap(), scavs, lights
        self.map, self.world, self.minimap, self.scavs, self.lamp_shadows = self.floors[level]

    def current_stair(self):
        for destination, landings in self.map.stairs.items():
            for landing in landings:
                if landing.collidepoint(self.player.x, self.player.y):
                    return destination
        return None

    def _light(self, radius):
        key = max(20, int(radius / 20) * 20)
        sprite = self._light_cache.get(key)
        if sprite is None:
            sprite = pygame.transform.smoothscale(self.light_sprite, (key * 2, key * 2))
            self._light_cache[key] = sprite
        return sprite

    def toast(self, text, duration=2.6):
        self.toasts.append({"text": text, "t": duration})
        if len(self.toasts) > 4:
            self.toasts.pop(0)

    def is_solid_px(self, x, y):
        i, j = int(x // TILE), int(y // TILE)
        if not (0 <= i < GW and 0 <= j < GH):
            return True
        return self.map.grid[j][i] == 1

    def collides(self, x, y, r):
        for i in range(int((x - r) // TILE), int((x + r) // TILE) + 1):
            for j in range(int((y - r) // TILE), int((y + r) // TILE) + 1):
                if not (0 <= i < GW and 0 <= j < GH):
                    return True
                if self.map.grid[j][i] == 1:
                    rx, ry = i * TILE, j * TILE
                    cx = max(rx, min(x, rx + TILE))
                    cy = max(ry, min(y, ry + TILE))
                    if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                        return True
        return False

    def move_entity(self, ent, dx, dy):
        old_x, old_y = ent.x, ent.y
        nx = ent.x + dx
        if not self.collides(nx, ent.y, ent.r):
            ent.x = nx
        ny = ent.y + dy
        if not self.collides(ent.x, ny, ent.r):
            ent.y = ny
        dx, dy = ent.x-old_x, ent.y-old_y
        distance = math.hypot(dx, dy)
        ent.walking = distance > 0.01
        backwards = dx*math.cos(ent.angle) + dy*math.sin(ent.angle) < -distance*0.35
        ent.stride += -distance if backwards else distance

    def raycast(self, start, angle, max_d, targets):
        """Возвращает (точка, цель, попал_в_стену)."""
        dx, dy = math.cos(angle), math.sin(angle)
        d = 10.0
        while d < max_d:
            x = start[0] + dx * d
            y = start[1] + dy * d
            if self.is_solid_px(x, y):
                return (x, y), None, True
            for t in targets:
                if t.alive and (t.x - x) ** 2 + (t.y - y) ** 2 <= (t.r + 2) ** 2:
                    return (x, y), t, False
            d += 6.0
        return (start[0] + dx * max_d, start[1] + dy * max_d), None, False

    def add_blood(self, x, y, color=(150, 34, 30)):
        for _ in range(7):
            a = random.uniform(0, math.tau)
            sp = random.uniform(30, 130)
            self.particles.append({
                "x": x, "y": y,
                "vx": math.cos(a) * sp, "vy": math.sin(a) * sp,
                "t": random.uniform(0.25, 0.55),
                "color": color, "r": random.randint(1, 3),
            })

    # -------------------------------------------------------------- #
    #  Игрок
    # -------------------------------------------------------------- #
    def start_reload(self):
        p = self.player
        if p.reload_timer > 0 or p.mag >= p.mag_size or p.reserve <= 0:
            return
        p.reload_timer = 2.0
        self.toast("ПЕРЕЗАРЯДКА...", 1.6)

    def player_shoot(self):
        p = self.player
        if p.weapon is None:
            if random.random() < 0.05:
                self.toast("НЕТ ОРУЖИЯ — ЭКИПИРУЙТЕ В СХРОНЕ", 2.4)
            return
        if p.reload_timer > 0 or p.fire_timer > 0 or not p.alive:
            return
        if p.mag <= 0:
            self.start_reload()
            return
        p.mag -= 1
        p.fire_timer = 0.11

        spread = 0.055
        if p.moving:
            spread += 0.04
        if p.sprinting:
            spread += 0.10
        if p.crouch:
            spread *= 0.55
        ang = p.angle + random.uniform(-spread, spread)

        targets = [s for s in self.scavs if s.alive]
        end, hit, _ = self.raycast((p.x, p.y), ang, 900, targets)
        self.tracers.append({
            "a": (p.x + math.cos(ang) * 16, p.y + math.sin(ang) * 16),
            "b": end, "t": 0.05, "color": (255, 226, 150),
        })
        self.flashes.append({
            "x": p.x + math.cos(ang) * 22, "y": p.y + math.sin(ang) * 22,
            "r": 150, "t": 0.06,
        })
        self.shake = max(self.shake, 2.4)
        if hit is not None:
            dmg = random.randint(24, 34)
            hit.hp -= dmg
            hit.hit_flash = 0.12
            self.add_blood(hit.x, hit.y)
            if hit.hp <= 0:
                hit.alive = False
                self.kills += 1
                self.toast("УСТРАНЁН: " + hit.name, 2.0)

    def player_interact(self):
        destination = self.current_stair()
        if destination:
            self._activate_floor(destination)
            self.tracers.clear()
            self.flashes.clear()
            self.particles.clear()
            self.extract_progress = 0.0
            self.extract_name = ""
            self.toast(LEVEL_NAMES[destination])
            return
        p = self.player
        best = None
        best_d = 1e9
        for c in self.map.loot:
            if c["opened"]:
                continue
            d = math.hypot(c["rect"].centerx - p.x, c["rect"].centery - p.y)
            if d < 52 and d < best_d:
                best_d = d
                best = c
        if best is None:
            return
        best["opened"] = True
        items = random.sample(LOOT_TABLE[best["kind"]], k=random.randint(1, 2))
        grids = [p.inventory, p.rig, p.pockets]
        taken = []
        missed = False
        for name in items:
            placed = False
            for grid in grids:
                if grid is not None and grid.add(name) is not None:
                    placed = True
                    break
            if placed:
                taken.append(name)
            else:
                missed = True
        if taken:
            self.toast("НАЙДЕНО: " + ", ".join(taken), 3.2)
        if missed:
            self.toast("НЕТ МЕСТА В СНАРЯЖЕНИИ", 2.2)

    # -------------------------------------------------------------- #
    #  Дикие
    # -------------------------------------------------------------- #
    def apply_armor(self, dmg):
        """Снижает урон бронёй/шлемом и изнашивает их."""
        reduction = 0.0
        if self.armor is not None:
            reduction += self.armor.get("reduction", 0.0)
        if self.helmet is not None:
            reduction += self.helmet.get("reduction", 0.0)
        reduction = min(0.6, reduction)
        final = max(1, int(round(dmg * (1.0 - reduction))))
        if self.armor is not None and random.random() < 0.7:
            self.armor["durability"] = max(
                0, self.armor["durability"] - max(1, int(dmg * 0.5)))
            if self.armor["durability"] <= 0:
                self.armor = None
                self.toast("БРОНЯ ПРОБИТА", 2.4)
        if self.helmet is not None and random.random() < 0.4:
            self.helmet["durability"] = max(
                0, self.helmet["durability"] - max(1, int(dmg * 0.4)))
            if self.helmet["durability"] <= 0:
                self.helmet = None
                self.toast("ШЛЕМ ПРОБИТ", 2.4)
        return final

    def scav_shoot(self, s, dist):
        p = self.player
        ang = math.atan2(p.y - s.y, p.x - s.x)
        acc = 0.60 if dist < 200 else (0.35 if dist < 330 else 0.18)
        hit = random.random() < acc
        if hit:
            dmg = random.randint(3, 9)
            dmg = self.apply_armor(dmg)
            p.health -= dmg
            self.damage_flash = min(0.45, self.damage_flash + 0.25)
            self.shake = max(self.shake, 5.0)
            self.add_blood(p.x, p.y)
            if p.health <= 0:
                p.health = 0
                p.alive = False
                self.end_raid("dead")
            self.tracers.append({
                "a": (s.x, s.y), "b": (p.x, p.y), "t": 0.06, "color": (255, 150, 110),
            })
        else:
            miss = ang + random.uniform(-0.25, 0.25)
            end = (s.x + math.cos(miss) * dist, s.y + math.sin(miss) * dist)
            self.tracers.append({
                "a": (s.x, s.y), "b": end, "t": 0.06, "color": (255, 170, 120),
            })
        self.flashes.append({"x": s.x, "y": s.y, "r": 120, "t": 0.05})

    def update_scav(self, s, dt):
        if not s.alive:
            return
        p = self.player
        s.hit_flash = max(0.0, s.hit_flash - dt)
        s.fire_timer -= dt

        dist = math.hypot(p.x - s.x, p.y - s.y)
        vision = 350.0
        if p.crouch:
            vision = 210.0
        elif p.sprinting:
            vision = 420.0

        can_see = False
        if p.alive and dist < vision:
            ang = math.atan2(p.y - s.y, p.x - s.x)
            diff = abs((ang - s.angle + math.pi) % math.tau - math.pi)
            if diff < math.radians(72) or dist < 140:
                _, _, wall = self.raycast((s.x, s.y), ang, dist - 6, [])
                can_see = not wall

        if can_see:
            if not s.alerted:
                s.alerted = True
                s.reaction = random.uniform(0.65, 1.15)
                s.fire_timer = max(s.fire_timer, 0.5)
            s.seen = True
            s.state = "chase"
            s.lost = 0.0
            s.angle = math.atan2(p.y - s.y, p.x - s.x)
            s.reaction = max(0.0, s.reaction - dt)

            if s.reaction <= 0:
                if dist > 150:
                    speed = 95.0
                    self.move_entity(s, math.cos(s.angle) * speed * dt,
                                     math.sin(s.angle) * speed * dt)
                if s.fire_timer <= 0 and dist < 480:
                    s.fire_timer = random.uniform(1.1, 2.0)
                    self.scav_shoot(s, dist)
        else:
            if s.state == "chase":
                s.lost += dt
                if s.lost > 4.0:
                    s.state = "patrol"
                    s.alerted = False
            if s.state == "patrol":
                if not s.waypoints:
                    return
                tx, ty = s.waypoints[s.wp]
                dx, dy = tx - s.x, ty - s.y
                d = math.hypot(dx, dy)
                if d < 14:
                    s.wp = (s.wp + 1) % len(s.waypoints)
                else:
                    s.angle = math.atan2(dy, dx)
                    self.move_entity(s, dx / d * 40 * dt, dy / d * 40 * dt)
                    if not s.walking:
                        s.wp = (s.wp + 1) % len(s.waypoints)

    # -------------------------------------------------------------- #
    #  Логика
    # -------------------------------------------------------------- #
    def end_raid(self, state):
        if self.state != "play":
            return
        self.state = state
        self.extract_progress = 0.0
        if state == "extracted":
            inventory.add_to_stash(self.player.inventory.items)

    def update_camera(self):
        vw, vh = self.screen.get_size()
        if vw < WW:
            self.cam_x = max(0.0, min(WW - vw, self.player.x - vw / 2))
        else:
            self.cam_x = (WW - vw) / 2
        if vh < WH:
            self.cam_y = max(0.0, min(WH - vh, self.player.y - vh / 2))
        else:
            self.cam_y = (WH - vh) / 2

    def update(self, dt):
        self.time += dt
        if self.intro > 0:
            self.intro = max(0.0, self.intro - dt / 1.0)

        self._layout_inventory()
        p = self.player
        p.walking = False
        p.fire_timer = max(0.0, p.fire_timer - dt)

        # перезарядка
        if p.reload_timer > 0:
            p.reload_timer -= dt
            if p.reload_timer <= 0:
                need = p.mag_size - p.mag
                take = min(need, p.reserve)
                p.mag += take
                p.reserve -= take

        # движение
        keys = pygame.key.get_pressed()
        dx = dy = 0.0
        if p.alive:
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                dx -= 1
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                dx += 1
            if keys[pygame.K_w] or keys[pygame.K_UP]:
                dy -= 1
            if keys[pygame.K_s] or keys[pygame.K_DOWN]:
                dy += 1

        p.crouch = bool(keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL])
        want_sprint = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        p.moving = bool(dx or dy)

        speed = 168.0
        if p.crouch:
            speed *= 0.55
        p.sprinting = want_sprint and p.moving and p.stamina > 1 and not p.crouch
        if p.sprinting:
            speed *= 1.55
            p.stamina = max(0.0, p.stamina - 26 * dt)
        else:
            p.stamina = min(100.0, p.stamina + 18 * dt)

        if p.moving:
            length = math.hypot(dx, dy)
            dx /= length
            dy /= length
            self.move_entity(p, dx * speed * dt, dy * speed * dt)

        # прицел
        mx, my = pygame.mouse.get_pos()
        wx, wy = mx + self.cam_x, my + self.cam_y
        p.angle = math.atan2(wy - p.y, wx - p.x)

        # огонь
        if p.alive and pygame.mouse.get_pressed()[0] and not self.show_inventory:
            self.player_shoot()

        # дикие
        for s in self.scavs:
            s.walking = False
            self.update_scav(s, dt)
        for actor in (p, *self.scavs):
            delta = (actor.angle - actor.draw_angle + math.pi) % math.tau - math.pi
            turn = (22 if actor is p else 12) * dt
            actor.draw_angle += max(-turn, min(turn, delta))
            # Небольшой запас у границы ракурсов убирает дрожание прицела.
            offset = (actor.draw_angle - actor.facing*math.pi/4 + math.pi) % math.tau - math.pi
            if abs(offset) > math.pi/8 + 0.045:
                actor.facing = round(actor.draw_angle*4/math.pi) % 8

        # эффекты
        for t in self.tracers:
            t["t"] -= dt
        self.tracers = [t for t in self.tracers if t["t"] > 0]

        for f in self.flashes:
            f["t"] -= dt
        self.flashes = [f for f in self.flashes if f["t"] > 0]

        for part in self.particles:
            part["t"] -= dt
            part["x"] += part["vx"] * dt
            part["y"] += part["vy"] * dt
            part["vx"] *= 0.92
            part["vy"] *= 0.92
        self.particles = [q for q in self.particles if q["t"] > 0]

        for toast in self.toasts:
            toast["t"] -= dt
        self.toasts = [t for t in self.toasts if t["t"] > 0]

        self.shake = max(0.0, self.shake - dt * 14)
        self.damage_flash = max(0.0, self.damage_flash - dt)

        # эвакуация
        inside = None
        if p.alive:
            for ex in self.map.extracts:
                if ex["rect"].collidepoint(p.x, p.y):
                    inside = ex
                    break
        if inside is not None:
            self.extract_name = inside["name"]
            self.extract_progress += dt
            if self.extract_progress >= 5.0:
                self.end_raid("extracted")
        else:
            self.extract_progress = max(0.0, self.extract_progress - dt * 2.0)
            if self.extract_progress == 0:
                self.extract_name = ""

        # таймер рейда
        if self.state == "play":
            self.raid_time -= dt
            if self.raid_time <= 0:
                self.raid_time = 0
                self.end_raid("mia")

        self.update_camera()

    # -------------------------------------------------------------- #
    #  Ввод
    # -------------------------------------------------------------- #
    def events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                self.result = "menu"
            elif event.type == pygame.VIDEORESIZE:
                self.screen = pygame.display.set_mode(
                    (max(960, event.w), max(600, event.h)), pygame.RESIZABLE
                )
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.show_inventory and self.state == "play":
                    item, off, grid = inventory.begin_drag_in(
                        self._carry_grids(), event.pos)
                    if item is not None:
                        self.drag_item = item
                        self.drag_off = off
                        self.drag_owner = grid
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                if self.drag_item is not None:
                    inventory.drop_in(self._carry_grids(), self.drag_owner,
                                      self.drag_item, self.drag_off, event.pos)
                    self.drag_item = None
                    self.drag_owner = None
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.state == "play":
                        self.state = "paused"
                    elif self.state == "paused":
                        self.state = "play"
                elif event.key == pygame.K_F11:
                    pygame.display.toggle_fullscreen()
                elif event.key == pygame.K_r:
                    if self.state == "play":
                        self.start_reload()
                elif event.key == pygame.K_e:
                    if self.state == "play":
                        self.player_interact()
                elif event.key == pygame.K_TAB:
                    self.show_inventory = not self.show_inventory
                    self.drag_item = None
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if self.state in ("dead", "extracted", "mia"):
                        self.running = False
                        self.result = "menu"
                    elif self.state == "paused":
                        self.running = False
                        self.result = "menu"
                elif event.key == pygame.K_m:
                    if self.state == "paused":
                        self.running = False
                        self.result = "menu"

    # -------------------------------------------------------------- #
    #  Отрисовка мира
    # -------------------------------------------------------------- #
    def draw_world(self):
        screen = self.screen
        vw, vh = screen.get_size()
        shake_x = random.uniform(-self.shake, self.shake)
        shake_y = random.uniform(-self.shake, self.shake)
        cam_x = int(self.cam_x + shake_x)
        cam_y = int(self.cam_y + shake_y)

        if vw >= WW or vh >= WH:
            screen.fill((6, 6, 6))
            screen.blit(self.world, (0, 0))
            self._draw_offset = (0, 0)
            return

        cam_x = max(0, min(WW - vw, cam_x))
        cam_y = max(0, min(WH - vh, cam_y))
        screen.blit(self.world, (0, 0), pygame.Rect(cam_x, cam_y, vw, vh))
        self._draw_offset = (-cam_x, -cam_y)

    def _sx(self, x):
        return x + self._draw_offset[0]

    def _sy(self, y):
        return y + self._draw_offset[1]

    def draw_extracts(self):
        t = self.time
        for ex in self.map.extracts:
            r = ex["rect"]
            rect = pygame.Rect(self._sx(r.x), self._sy(r.y), r.w, r.h)
            if not rect.colliderect(self.screen.get_rect()):
                continue
            glow = pygame.Surface(rect.size, pygame.SRCALPHA)
            pulse = 0.5 + 0.5 * math.sin(t * 2.5)
            glow.fill((70, 190, 110, int(24 + 22 * pulse)))
            self.screen.blit(glow, rect.topleft)
            pygame.draw.rect(self.screen, C_GREEN, rect, 2)
            label = render_spaced(self.f_small_bold, "ВЫХОД  " + ex["name"], C_GREEN, 1)
            self.screen.blit(label, (rect.centerx - label.get_width() // 2, rect.y + 6))

    def draw_loot(self):
        p = self.player
        near = None
        near_d = 52
        for c in self.map.loot:
            r = c["rect"]
            rect = pygame.Rect(self._sx(r.x), self._sy(r.y), r.w, r.h)
            if not rect.colliderect(self.screen.get_rect()):
                continue
            base = LOOT_COLOR[c["kind"]]
            if c["opened"]:
                base = tuple(max(0, v - 44) for v in base)
            pygame.draw.rect(self.screen, base, rect)
            pygame.draw.rect(self.screen, (24, 24, 22), rect, 1)
            # ручка / символ
            if c["kind"] == "med":
                cx, cy = rect.center
                pygame.draw.rect(self.screen, (188, 62, 54), (cx - 5, cy - 1, 10, 3))
                pygame.draw.rect(self.screen, (188, 62, 54), (cx - 1, cy - 5, 3, 10))
            elif c["kind"] == "safe":
                pygame.draw.circle(self.screen, (150, 152, 156), rect.center, 5, 1)
                pygame.draw.line(self.screen, (150, 152, 156), rect.center,
                                 (rect.centerx + 3, rect.centery - 3), 1)
            else:
                pygame.draw.line(self.screen, (40, 40, 36),
                                 (rect.x + 3, rect.y + 3), (rect.right - 3, rect.bottom - 3), 1)
            if c["opened"]:
                pygame.draw.line(self.screen, (60, 60, 56),
                                 (rect.x + 4, rect.y + 4), (rect.right - 4, rect.bottom - 4), 2)
            d = math.hypot(r.centerx - p.x, r.centery - p.y)
            if not c["opened"] and d < near_d:
                near_d = d
                near = rect
        if near is not None:
            pygame.draw.rect(self.screen, C_ACCENT_HI, near.inflate(6, 6), 1)

    def draw_scavs(self):
        for s in self.scavs:
            x, y = self._sx(s.x), self._sy(s.y)
            if not (-40 < x < self.screen.get_width() + 40 and
                    -40 < y < self.screen.get_height() + 40):
                continue
            self.scav_sprites[s.look].draw(self.screen, s, (x, y))
            if not s.alive:
                continue
            if s.hp < s.max_hp:
                bar = pygame.Rect(x - 14, y - 34, 28, 4)
                pygame.draw.rect(self.screen, (30, 30, 28), bar)
                w = int(28 * max(0, s.hp / s.max_hp))
                pygame.draw.rect(self.screen, C_RED, (bar.x, bar.y, w, 4))
            label = self.f_small_bold.render(s.name, True, (221, 179, 145))
            caption = label.get_rect(midtop=(x, y + 27))
            panel(self.screen, caption.inflate(8, 2), 145)
            self.screen.blit(label, caption)
            if s.alerted:
                mark = self.f_small_bold.render("!", True, (230, 190, 90))
                self.screen.blit(mark, (x - 3, y - 49))

    def draw_player(self):
        p = self.player
        self.player_sprites.draw(self.screen, p, (self._sx(p.x), self._sy(p.y)))

    def draw_effects(self):
        for t in self.tracers:
            pygame.draw.line(self.screen, t["color"],
                             (self._sx(t["a"][0]), self._sy(t["a"][1])),
                             (self._sx(t["b"][0]), self._sy(t["b"][1])), 2)
        for part in self.particles:
            pygame.draw.circle(self.screen, part["color"],
                               (int(self._sx(part["x"])), int(self._sy(part["y"]))),
                               part["r"])

    def draw_darkness(self):
        screen = self.screen
        vw, vh = screen.get_size()
        dark = pygame.Surface((vw, vh), pygame.SRCALPHA)
        dark.fill((14, 18, 23, 141))
        # Копируем готовую маску без повторного смешивания альфа-канала.
        dark.blit(self.lamp_shadows, self._draw_offset, special_flags=pygame.BLEND_RGBA_MIN)
        lights = []
        p = self.player
        if p.alive:
            lights.append((p.x, p.y, 250))
        for f in self.flashes:
            lights.append((f["x"], f["y"], f["r"]))

        for lx, ly, lr in lights:
            sprite = self._light(lr)
            dark.blit(sprite, (self._sx(lx) - lr, self._sy(ly) - lr),
                      special_flags=pygame.BLEND_RGBA_SUB)
        screen.blit(dark, (0, 0))

    # -------------------------------------------------------------- #
    #  HUD
    # -------------------------------------------------------------- #
    def draw_hud(self):
        screen = self.screen
        vw, vh = screen.get_size()
        p = self.player

        # ---- верх: локация и таймер -----------------------------------
        panel(screen, pygame.Rect(24, 20, 210, 62), 140)
        loc = render_spaced(self.f_small_bold, "ЗАВОД", C_ACCENT_HI, 2)
        screen.blit(loc, (36, 30))
        sub = self.f_tiny.render(LEVEL_NAMES[self.map.level], True, C_FAINT)
        screen.blit(sub, (36, 52))
        kills = self.f_tiny.render(f"УСТРАНЕНО: {self.kills}", True, C_DIM)
        screen.blit(kills, (36, 64))

        secs = int(self.raid_time)
        timer_rect = pygame.Rect(vw // 2 - 78, 20, 156, 54)
        panel(screen, timer_rect, 150)
        timer_text = f"{secs // 60:02d}:{secs % 60:02d}"
        color = C_RED if secs < 60 else C_TEXT
        timer = self.f_mono.render(timer_text, True, color)
        screen.blit(timer, (timer_rect.centerx - timer.get_width() // 2, 27))
        cap = render_spaced(self.f_tiny, "ДО ЭВАКУАЦИИ", C_FAINT, 1)
        screen.blit(cap, (timer_rect.centerx - cap.get_width() // 2, 48))
        # полоса времени
        pygame.draw.rect(screen, (36, 36, 32),
                         (timer_rect.x + 8, timer_rect.bottom - 7, timer_rect.w - 16, 3))
        w = int((timer_rect.w - 16) * max(0.0, self.raid_time / self.raid_total))
        pygame.draw.rect(screen, C_ACCENT,
                         (timer_rect.x + 8, timer_rect.bottom - 7, w, 3))

        # ---- миникарта ------------------------------------------------
        mm = self.minimap
        mm_rect = pygame.Rect(vw - 24 - mm.get_width() - 10,
                              20, mm.get_width() + 10, mm.get_height() + 10)
        panel(screen, mm_rect, 150)
        screen.blit(mm, (mm_rect.x + 5, mm_rect.y + 5))
        # отметки
        scale = 2
        for s in self.scavs:
            if s.alive:
                col = (200, 90, 74) if s.seen else (120, 76, 64)
                px = mm_rect.x + 5 + int(s.x / TILE * scale)
                py = mm_rect.y + 5 + int(s.y / TILE * scale)
                pygame.draw.circle(screen, col, (px, py), 2)
        for ex in self.map.extracts:
            ex_r = ex["rect"]
            px = mm_rect.x + 5 + int(ex_r.centerx / TILE * scale)
            py = mm_rect.y + 5 + int(ex_r.centery / TILE * scale)
            pygame.draw.circle(screen, C_GREEN, (px, py), 3)
        if p.alive:
            px = mm_rect.x + 5 + int(p.x / TILE * scale)
            py = mm_rect.y + 5 + int(p.y / TILE * scale)
            pygame.draw.circle(screen, C_ACCENT_HI, (px, py), 3)

        # ---- здоровье / выносливость ---------------------------------
        hp_rect = pygame.Rect(24, vh - 92, 262, 68)
        panel(screen, hp_rect, 160)
        screen.blit(self.f_tiny.render("СОСТОЯНИЕ", True, C_FAINT), (36, hp_rect.y + 8))
        armor_bits = []
        if self.armor is not None:
            armor_bits.append(
                f"БРОНЯ {self.armor['durability']}/{self.armor['max_durability']}")
        if self.helmet is not None:
            armor_bits.append(
                f"ШЛЕМ {self.helmet['durability']}/{self.helmet['max_durability']}")
        if armor_bits:
            armor_text = self.f_tiny.render("   ".join(armor_bits), True, C_DIM)
            screen.blit(armor_text,
                        (hp_rect.right - 12 - armor_text.get_width(), hp_rect.y + 8))
        draw_bar(screen, pygame.Rect(36, hp_rect.y + 24, 238, 12),
                 p.health, p.max_health, C_RED)
        hp_text = self.f_tiny.render(f"HP {int(p.health)}/{int(p.max_health)}", True, C_TEXT)
        screen.blit(hp_text, (36, hp_rect.y + 40))
        draw_bar(screen, pygame.Rect(36, hp_rect.y + 52, 238, 5),
                 p.stamina, 100, C_STAMINA)

        # ---- оружие / патроны -----------------------------------------
        ammo_rect = pygame.Rect(vw - 24 - 236, vh - 100, 236, 76)
        panel(screen, ammo_rect, 160)
        weapon_label = p.weapon if p.weapon else "БЕЗ ОРУЖИЯ"
        name = render_spaced(self.f_small_bold, weapon_label,
                             C_ACCENT_HI if p.weapon else C_RED, 1)
        screen.blit(name, (ammo_rect.x + 14, ammo_rect.y + 10))
        if p.weapon is None:
            status = "НЕТ ОРУЖИЯ"
            status_color = C_RED
        elif p.reload_timer > 0:
            status = "ПЕРЕЗАРЯДКА"
            status_color = C_STAMINA
        elif p.mag == 0:
            status = "НЕТ ПАТРОНОВ"
            status_color = C_RED
        else:
            status = "ГОТОВ"
            status_color = C_GREEN
        st = self.f_tiny.render(status, True, status_color)
        screen.blit(st, (ammo_rect.right - 14 - st.get_width(), ammo_rect.y + 12))

        ammo = self.f_big.render(f"{p.mag}", True, C_TEXT)
        screen.blit(ammo, (ammo_rect.x + 14, ammo_rect.y + 28))
        res = self.f_med.render(f"/ {p.reserve}", True, C_DIM)
        screen.blit(res, (ammo_rect.x + 20 + ammo.get_width(), ammo_rect.y + 42))

        # ---- подсказки / тосты ----------------------------------------
        y = vh - 116
        for toast in reversed(self.toasts):
            alpha = 255 if toast["t"] > 0.5 else int(255 * toast["t"] / 0.5)
            surf = render_spaced(self.f_small_bold, ">> " + toast["text"], C_ACCENT_HI, 1)
            surf.set_alpha(alpha)
            screen.blit(surf, (24, y))
            y -= 20

        # подсказка взаимодействия
        destination = self.current_stair()
        if destination:
            prompt = self.f_small_bold.render("E — ПЕРЕЙТИ: " + LEVEL_NAMES[destination], True, C_ACCENT_HI)
            screen.blit(prompt, prompt.get_rect(center=(vw // 2, vh - 144)))
        for c in (() if destination else self.map.loot):
            if c["opened"]:
                continue
            if math.hypot(c["rect"].centerx - p.x, c["rect"].centery - p.y) < 52:
                prompt = render_spaced(self.f_small_bold, "E — ОБЫСКАТЬ " +
                                       LOOT_LABEL[c["kind"]], C_ACCENT_HI, 1)
                screen.blit(prompt, (vw // 2 - prompt.get_width() // 2, vh - 150))
                break

        # эвакуация
        if self.extract_progress > 0:
            cap = render_spaced(self.f_med, "ЭВАКУАЦИЯ: " + self.extract_name,
                                C_GREEN, 2)
            screen.blit(cap, (vw // 2 - cap.get_width() // 2, vh - 210))
            bar = pygame.Rect(vw // 2 - 130, vh - 178, 260, 10)
            pygame.draw.rect(screen, (30, 44, 34), bar)
            w = int(bar.w * min(1.0, self.extract_progress / 5.0))
            pygame.draw.rect(screen, C_GREEN, (bar.x, bar.y, w, bar.h))
            pygame.draw.rect(screen, (110, 150, 120), bar, 1)
            note = self.f_tiny.render("ОСТАВАЙТЕСЬ В ЗОНЕ", True, C_DIM)
            screen.blit(note, (vw // 2 - note.get_width() // 2, bar.bottom + 6))

        # управление
        hint = render_spaced(
            self.f_tiny,
            "WASD ДВИЖЕНИЕ   ЛКМ ОГОНЬ   R ПЕРЕЗАРЯДКА   E ЛУТ / ЛЕСТНИЦА   "
            "SHIFT БЕГ   CTRL ПРИСЕСТЬ   TAB ИНВЕНТАРЬ   ESC ПАУЗА",
            C_FAINT, 1)
        screen.blit(hint, (vw // 2 - hint.get_width() // 2, vh - 26))

        # инвентарь
        if self.show_inventory:
            self.draw_inventory()

        # вспышка урона
        if self.damage_flash > 0:
            overlay = pygame.Surface((vw, vh), pygame.SRCALPHA)
            overlay.fill((150, 20, 16, int(110 * min(1.0, self.damage_flash / 0.35))))
            screen.blit(overlay, (0, 0))

    def _carry_grids(self):
        p = self.player
        return [p.inventory, p.rig, p.pockets]

    def _layout_inventory(self):
        vw, vh = self.screen.get_size()
        p = self.player
        self.inv_panel = pygame.Rect(vw // 2 - 330, vh // 2 - 190, 660, 380)
        x, y = self.inv_panel.x, self.inv_panel.y
        cell = 24

        def slot(key, sx, sy):
            sw, sh = inventory.SLOT_SIZES[key]
            return pygame.Rect(x + sx, y + sy, sw * cell, sh * cell)

        self.eq_cells = {
            "weapon": slot("weapon", 20, 56),
            "helmet": slot("helmet", 20, 112),
            "armor": slot("armor", 74, 112),
            "glasses": slot("glasses", 20, 168),
            "mask": slot("mask", 50, 168),
            "rig": slot("rig", 20, 200),
            "backpack": slot("backpack", 74, 200),
        }
        p.pockets.rect.topleft = (x + 180, y + 56)
        self.pocket_rect = pygame.Rect(p.pockets.rect)
        if p.rig is not None:
            p.rig.rect.topleft = (x + 180, y + 150)
            self.rig_rect = pygame.Rect(p.rig.rect)
        else:
            self.rig_rect = pygame.Rect(x + 180, y + 150, 80, 80)
        p.inventory.rect.topleft = (x + 300, y + 56)

    def draw_inventory(self):
        screen = self.screen
        self._layout_inventory()
        p = self.player
        panel_rect = self.inv_panel

        panel(screen, panel_rect, 228)
        title = render_spaced(self.f_med, "СНАРЯЖЕНИЕ", C_ACCENT_HI, 2)
        screen.blit(title, (panel_rect.x + 20, panel_rect.y + 14))
        pygame.draw.line(screen, C_ACCENT, (panel_rect.x + 20, panel_rect.y + 46),
                         (panel_rect.right - 20, panel_rect.y + 46), 1)

        mouse = pygame.mouse.get_pos()
        hover = None
        for grid in self._carry_grids():
            if grid is not None and grid.rect.collidepoint(mouse):
                hover = grid.item_at(mouse)
                break

        # ---- экипировка ---------------------------------------------
        for key in inventory.SLOT_SIZES:
            rect = self.eq_cells[key]
            pygame.draw.rect(screen, (26, 26, 22), rect)
            pygame.draw.rect(screen, (56, 56, 49), rect, 1)
            name = self.profile.equipment.get(key)
            if name:
                inventory.draw_item(screen, inventory.make_item(name),
                                    rect, self.f_tiny)
            label = self.f_tiny.render(inventory.SLOT_LABELS[key], True, C_FAINT)
            screen.blit(label, (rect.x, rect.y - 12))

        # ---- карманы, разгрузка, рюкзак -----------------------------
        inventory.draw_grid(screen, p.pockets, self.f_tiny,
                            drag_item=self.drag_item, hover_item=hover,
                            label="КАРМАНЫ")
        if p.rig is not None:
            inventory.draw_grid(screen, p.rig, self.f_tiny,
                                drag_item=self.drag_item, hover_item=hover,
                                label="РАЗГРУЗКА")
        else:
            r = self.rig_rect
            pygame.draw.rect(screen, (20, 20, 18), r)
            pygame.draw.rect(screen, (56, 56, 49), r, 1)
            screen.blit(self.f_tiny.render("НЕТ РАЗГРУЗКИ", True, C_FAINT),
                        (r.x, r.y - 12))
        inventory.draw_grid(screen, p.inventory, self.f_tiny,
                            drag_item=self.drag_item, hover_item=hover,
                            label="РЮКЗАК")

        # ---- информация ---------------------------------------------
        info_x = panel_rect.x + 20
        top = panel_rect.bottom - 96
        pygame.draw.line(screen, (56, 56, 49), (info_x, top - 8),
                         (panel_rect.right - 20, top - 8), 1)
        screen.blit(self.f_tiny.render(
            "ОРУЖИЕ: " + (self.weapon_name or "НЕТ") +
            f"    ПАТРОНЫ: {p.mag} / {p.reserve}", True, C_DIM), (info_x, top))
        if hover is not None:
            screen.blit(self.f_small_bold.render(hover["name"], True, C_TEXT),
                        (info_x, top + 18))
            screen.blit(self.f_tiny.render(
                f"РАЗМЕР: {hover['w']}x{hover['h']}    ЦЕНА: " +
                inventory.format_money(hover["value"]), True, C_ACCENT_HI),
                (info_x + 220, top + 20))
        else:
            screen.blit(self.f_tiny.render(
                "ПЕРЕТАСКИВАЙТЕ ПРЕДМЕТЫ МЕЖДУ КАРМАНАМИ, РАЗГРУЗКОЙ И РЮКЗАКОМ",
                True, C_FAINT), (info_x, top + 20))

        hint = self.f_tiny.render("TAB — ЗАКРЫТЬ", True, C_FAINT)
        screen.blit(hint, (panel_rect.right - 20 - hint.get_width(),
                           panel_rect.bottom - 20))

        if self.drag_item is not None:
            mx, my = pygame.mouse.get_pos()
            inventory.draw_ghost(screen, self.drag_item,
                                 (mx - self.drag_off[0], my - self.drag_off[1]),
                                 40, self.f_tiny)

    # -------------------------------------------------------------- #
    #  Оверлеи
    # -------------------------------------------------------------- #
    def draw_overlay(self):
        if self.state == "play":
            return
        screen = self.screen
        vw, vh = screen.get_size()
        overlay = pygame.Surface((vw, vh), pygame.SRCALPHA)
        overlay.fill((4, 4, 5, 200))
        screen.blit(overlay, (0, 0))

        if self.state == "paused":
            title = "ПАУЗА"
            color = C_ACCENT_HI
            lines = [
                "ESC — ПРОДОЛЖИТЬ",
                "M или ENTER — В МЕНЮ",
                "",
                "WASD — движение      ЛКМ — огонь",
                "R — перезарядка      E — обыскать",
                "SHIFT — бег          CTRL — присесть",
                "TAB — инвентарь",
            ]
        elif self.state == "dead":
            title = "ВЫ ПОГИБЛИ"
            color = C_RED
            lines = [
                f"Устранено диких: {self.kills}",
                f"Собрано предметов: {self.player.inventory.item_count()}",
                "",
                "ENTER — В МЕНЮ",
            ]
        elif self.state == "extracted":
            title = "РЕЙД ЗАВЕРШЁН"
            color = C_GREEN
            lines = [
                f"Выход: {self.extract_name}",
                f"Устранено диких: {self.kills}",
                f"Собрано предметов: {self.player.inventory.item_count()}",
                f"Время в рейде: {int(self.raid_total - self.raid_time)} сек.",
                "",
                "ENTER — В МЕНЮ",
            ]
        else:  # mia
            title = "ВРЕМЯ ВЫШЛО"
            color = C_STAMINA
            lines = [
                "СТАТУС: ПРОПАЛ БЕЗ ВЕСТИ",
                f"Устранено диких: {self.kills}",
                "",
                "ENTER — В МЕНЮ",
            ]

        head = render_spaced(self.f_big, title, color, 4)
        screen.blit(head, (vw // 2 - head.get_width() // 2, vh // 2 - 150))
        pygame.draw.line(screen, color, (vw // 2 - 160, vh // 2 - 100),
                         (vw // 2 + 160, vh // 2 - 100), 1)
        y = vh // 2 - 76
        for line in lines:
            surf = self.f_small.render(line, True, C_TEXT if line else C_DIM)
            screen.blit(surf, (vw // 2 - surf.get_width() // 2, y))
            y += 24

    # -------------------------------------------------------------- #
    def draw(self):
        self.draw_world()
        self.draw_extracts()
        self.draw_loot()
        self.draw_scavs()
        self.draw_player()
        self.draw_effects()
        self.draw_darkness()
        self.draw_hud()
        self.draw_overlay()

        if self.intro > 0:
            fade = pygame.Surface(self.screen.get_size())
            fade.fill((0, 0, 0))
            fade.set_alpha(int(255 * self.intro))
            self.screen.blit(fade, (0, 0))

        pygame.display.flip()

    # -------------------------------------------------------------- #
    def run(self):
        self.update_camera()
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            self.events()
            if self.state == "play":
                self.update(dt)
            self.draw()
        return self.result
