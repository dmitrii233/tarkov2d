"""
Escape from Tarkov 2D — главное меню.

Запуск:
    pip install pygame
    python main.py

Управление:
    Мышь           — выбор пункта
    W / S, ↑ / ↓   — навигация
    Enter / ЛКМ    — подтвердить
    F11            — полноэкранный режим
    Esc            — выход
"""

from __future__ import annotations

from pathlib import Path
import datetime
import math
import random
import sys

try:
    import pygame
except ImportError:  # pragma: no cover
    print("Pygame не установлен. Выполните: pip install pygame")
    raise SystemExit(1)

import inventory
import trading
from factions import BEAR, COMPANIES, PMC, SCAV, USEC
from treatment import MEDS
from characters import ASSETS, HEROES
from factory_layout import ENTRY, GRID_SIZE, LEVEL_NAMES, PLANS, STAIRS


# --------------------------------------------------------------------------- #
#  Палитра и константы
# --------------------------------------------------------------------------- #
BG_TOP = (20, 21, 18)
BG_BOTTOM = (6, 6, 5)

ACCENT = (154, 136, 102)         # фирменный бежево-золотой Tarkov
ACCENT_HI = (212, 193, 150)      # подсветка
TEXT = (206, 204, 195)
TEXT_DIM = (124, 122, 113)
TEXT_FAINT = (86, 85, 78)
LINE = (54, 54, 48)
PANEL = (22, 22, 19)
DANGER = (158, 74, 60)
C_GREEN = (104, 186, 118)
C_RED = (196, 74, 60)
C_DIM = TEXT_DIM
C_FAINT = TEXT_FAINT

START_SIZE = (1280, 720)
FPS = 60


# --------------------------------------------------------------------------- #
#  Вспомогательные функции
# --------------------------------------------------------------------------- #
def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(c1, c2, t: float):
    t = max(0.0, min(1.0, t))
    return (
        int(lerp(c1[0], c2[0], t)),
        int(lerp(c1[1], c2[1], t)),
        int(lerp(c1[2], c2[2], t)),
    )


def load_font(size: int, bold: bool = False) -> "pygame.font.Font":
    """Bahnschrift — максимально близкий к шрифтам EFT на Windows."""
    return pygame.font.SysFont("bahnschrift,segoeui,tahoma,arial", size, bold=bold)


def render_spaced(font, text: str, color, spacing: int = 0):
    """Рендер текста с трекингом (межбуквенным интервалом)."""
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


def make_gradient(size):
    w, h = size
    strip = pygame.Surface((1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        t = t ** 0.85
        strip.set_at((0, y), lerp_color(BG_TOP, BG_BOTTOM, t))
    return pygame.transform.smoothscale(strip, (w, h))


def make_radial(size: int = 256, power: float = 2.2) -> pygame.Surface:
    """Мягкое белое свечение (для тумана и бликов)."""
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
            surf.set_at((x, y), (255, 255, 255, a))
    return surf


def make_vignette(size, inner: float = 0.30, strength: int = 215) -> pygame.Surface:
    w, h = size
    sw, sh = 96, 54
    small = pygame.Surface((sw, sh), pygame.SRCALPHA)
    for y in range(sh):
        ny = (y / (sh - 1) - 0.5) * 2.0
        for x in range(sw):
            nx = (x / (sw - 1) - 0.5) * 2.0
            d = min(1.0, math.hypot(nx, ny) / 1.30)
            a = int(max(0.0, (d - inner) / (1.0 - inner)) ** 1.7 * strength)
            small.set_at((x, y), (0, 0, 0, a))
    return pygame.transform.smoothscale(small, (w, h))


def make_scanlines(size) -> pygame.Surface:
    w, h = size
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(0, h, 3):
        pygame.draw.line(surf, (0, 0, 0, 22), (0, y), (w, y))
    return surf


def make_grain(size: int = 192, alpha: int = 22) -> pygame.Surface:
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    count = size * size // 5
    for _ in range(count):
        v = random.randrange(120, 255)
        surf.set_at((random.randrange(size), random.randrange(size)), (v, v, v, alpha))
    return surf


def tint(surface: pygame.Surface, color) -> pygame.Surface:
    out = surface.copy()
    out.fill((color[0], color[1], color[2], 255), special_flags=pygame.BLEND_RGBA_MULT)
    return out


# --------------------------------------------------------------------------- #
#  Пыль и туман
# --------------------------------------------------------------------------- #
class Dust:
    __slots__ = ("x", "y", "vx", "vy", "size", "alpha", "phase")

    def __init__(self, w, h):
        self.x = random.uniform(0, w)
        self.y = random.uniform(0, h)
        self.vx = random.uniform(-6, 6)
        self.vy = random.uniform(-22, -6)
        self.size = random.choice((1, 1, 1, 2))
        self.alpha = random.randint(30, 110)
        self.phase = random.uniform(0, math.tau)

    def update(self, dt, w, h, t):
        self.x += (self.vx + math.sin(t * 0.7 + self.phase) * 5) * dt
        self.y += self.vy * dt
        if self.y < -6:
            self.y = h + 6
            self.x = random.uniform(0, w)
        if self.x < -6:
            self.x = w + 6
        elif self.x > w + 6:
            self.x = -6


class FogBlob:
    __slots__ = ("bx", "by", "radius", "speed", "phase", "color", "alpha", "_sprite")

    def __init__(self, w, h, glow: pygame.Surface):
        self.bx = random.uniform(0.1, 0.9) * w
        self.by = random.uniform(0.1, 0.95) * h
        self.radius = random.randint(240, 520)
        self.speed = random.uniform(0.06, 0.20)
        self.phase = random.uniform(0, math.tau)
        self.color = random.choice(
            ((70, 68, 52), (48, 52, 46), (62, 54, 44), (40, 44, 42))
        )
        self.alpha = random.randint(28, 60)
        self._sprite = pygame.transform.smoothscale(glow, (self.radius, self.radius))
        self._sprite = tint(self._sprite, self.color)
        self._sprite.set_alpha(self.alpha)

    def draw(self, screen, t):
        ox = math.sin(t * self.speed + self.phase) * 46
        oy = math.cos(t * self.speed * 0.8 + self.phase) * 26
        screen.blit(
            self._sprite,
            (self.bx + ox - self.radius / 2, self.by + oy - self.radius / 2),
        )


# --------------------------------------------------------------------------- #
#  Кнопка меню
# --------------------------------------------------------------------------- #
class MenuButton:
    def __init__(self, label: str, action: str, hint: str):
        self.label = label
        self.action = action
        self.hint = hint
        self.progress = 0.0
        self.rect = pygame.Rect(0, 0, 0, 0)


# --------------------------------------------------------------------------- #
#  Главное меню
# --------------------------------------------------------------------------- #
class MainMenu:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("ESCAPE FROM TARKOV 2D")
        self.screen = pygame.display.set_mode(START_SIZE, pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.fullscreen = False

        self.font_logo = load_font(30, bold=True)
        self.font_title = load_font(23, bold=True)
        self.font_btn = load_font(21, bold=True)
        self.font_small = load_font(14)
        self.font_small_bold = load_font(14, bold=True)
        self.font_tiny = load_font(11)
        self.font_mono = pygame.font.SysFont("consolas", 13)

        self.buttons = [
            MenuButton("ИГРАТЬ", "play", "ВЫБОР КАРТЫ И РЕЖИМА"),
            MenuButton("СХРОН", "stash", "ЛИЧНЫЕ ВЕЩИ И СНАРЯЖЕНИЕ"),
            MenuButton("ПЕРСОНАЖ", "character", "ВЫБОР ОПЕРАТИВНИКА"),
            MenuButton("ТОРГОВЛЯ", "trader", "КУПИТЬ И ПРОДАТЬ ЛУТ"),
            MenuButton("КАРТЫ", "maps", "ПЛАНИРОВАНИЕ РЕЙДА"),
            MenuButton("НАСТРОЙКИ", "settings", "ГРАФИКА, ЗВУК, УПРАВЛЕНИЕ"),
            MenuButton("ВЫХОД", "quit", "ЗАВЕРШИТЬ СЕАНС"),
        ]
        self.selected = 0
        self.running = True
        self.result = None

        # профиль
        self.profile = inventory.Profile()
        self.profile.load()
        hero = HEROES.get(self.profile.hero_id)
        self.nickname = hero.callsign if hero else "ПОЗЫВНОЙ"
        self.faction = hero.name if hero else "Выберите героя"
        self.avatar = None
        if hero:
            portrait = pygame.image.load(ASSETS / hero.portrait).convert()
            w, h = portrait.get_size()
            side = min(w, round(h * .60))
            crop = portrait.subsurface(((w-side)//2, 0, side, side))
            self.avatar = pygame.transform.smoothscale(crop, (76, 76))
        self.level = 42
        self.xp = 0.62

        # «сервер»
        self.online = 12480.0
        self.ping = 23
        self.ping_timer = 0.0

        # событие
        self.event_seconds = 2 * 3600 + 14 * 60 + 7

        # анимация
        self.time = 0.0
        self.intro = 1.0
        self.toast_text = ""
        self.toast_timer = 0.0

        self.glow = make_radial(256)
        self.dust = []
        self.fog = []
        self._build_layers()
        self._spawn_particles()
        self._layout()

    # ------------------------------------------------------------------ #
    def _build_layers(self):
        size = self.screen.get_size()
        self.background = make_gradient(size)
        self.vignette = make_vignette(size)
        self.scanlines = make_scanlines(size)
        self.grain = make_grain()
        self.grain_offset = (0, 0)

    def _spawn_particles(self):
        w, h = self.screen.get_size()
        self.dust = [Dust(w, h) for _ in range(85)]
        self.fog = [FogBlob(w, h, self.glow) for _ in range(7)]

    # ------------------------------------------------------------------ #
    def _layout(self):
        w, h = self.screen.get_size()
        pad = 56
        top_h = 66
        bottom_h = 46

        self.profile_rect = pygame.Rect(pad, top_h + 38, 300, 128)

        menu_x = pad
        menu_y = self.profile_rect.bottom + 44
        btn_w, btn_h, gap = 300, 46, 4
        for i, btn in enumerate(self.buttons):
            btn.rect = pygame.Rect(menu_x, menu_y + i * (btn_h + gap), btn_w, btn_h)

        card_w = 360
        self.card_rect = pygame.Rect(w - pad - card_w, top_h + 90, card_w, 176)

        self.top_h = top_h
        self.bottom_h = bottom_h
        self.pad = pad

    # ------------------------------------------------------------------ #
    def _activate(self):
        action = self.buttons[self.selected].action
        if action == "quit":
            self.result = "quit"
            self.running = False
            return
        if action in ("play", "stash", "character", "trader"):
            self.result = action
            self.running = False
            return
        messages = {
            "hideout": "ПЕРЕХОД В УБЕЖИЩЕ...",
            "maps": "ЗАГРУЗКА КАРТ...",
            "settings": "ОТКРЫТИЕ НАСТРОЕК...",
        }
        self.toast_text = messages.get(action, "")
        self.toast_timer = 2.6
        print(f"[MENU] {action}")

    # ------------------------------------------------------------------ #
    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            self.result = "quit"
            return

        if event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode(
                (max(960, event.w), max(600, event.h)), pygame.RESIZABLE
            )
            self._build_layers()
            self._spawn_particles()
            self._layout()
            return

        if event.type == pygame.MOUSEMOTION:
            for i, btn in enumerate(self.buttons):
                if btn.rect.collidepoint(event.pos):
                    self.selected = i
                    break

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for i, btn in enumerate(self.buttons):
                if btn.rect.collidepoint(event.pos):
                    self.selected = i
                    self._activate()
                    break

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % len(self.buttons)
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % len(self.buttons)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._activate()
            elif event.key == pygame.K_ESCAPE:
                self.result = "quit"
                self.running = False
            elif event.key == pygame.K_F11:
                self._toggle_fullscreen()

    def _toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode(START_SIZE, pygame.RESIZABLE)
        self._build_layers()
        self._spawn_particles()
        self._layout()

    # ------------------------------------------------------------------ #
    def update(self, dt):
        self.time += dt
        if self.intro > 0:
            self.intro = max(0.0, self.intro - dt / 1.1)
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)

        w, h = self.screen.get_size()
        for d in self.dust:
            d.update(dt, w, h, self.time)

        # «онлайн» и пинг живут своей жизнью
        self.online += random.uniform(-8, 8) * dt
        self.online = max(9000, min(15000, self.online))
        self.ping_timer -= dt
        if self.ping_timer <= 0:
            self.ping_timer = random.uniform(1.5, 3.5)
            self.ping = max(12, min(60, self.ping + random.randint(-4, 4)))

        self.event_seconds = max(0, self.event_seconds - dt)

        for i, btn in enumerate(self.buttons):
            target = 1.0 if i == self.selected else 0.0
            btn.progress += (target - btn.progress) * min(1.0, dt * 16.0)

        self.grain_offset = (random.randrange(0, 192), random.randrange(0, 192))

    # ------------------------------------------------------------------ #
    def draw_background(self):
        screen = self.screen
        w, h = screen.get_size()
        screen.blit(self.background, (0, 0))

        for blob in self.fog:
            blob.draw(screen, self.time)

        # тонкая техническая сетка
        grid = pygame.Surface((w, h), pygame.SRCALPHA)
        step = 64
        for x in range(0, w, step):
            pygame.draw.line(grid, (255, 255, 255, 6), (x, 0), (x, h))
        for y in range(0, h, step):
            pygame.draw.line(grid, (255, 255, 255, 6), (0, y), (w, y))
        screen.blit(grid, (0, 0))

        # большие концентрические окружности — намёк на схему карты
        rings = pygame.Surface((w, h), pygame.SRCALPHA)
        cx, cy = int(w * 0.72), int(h * 0.56)
        for r in range(180, 620, 110):
            pygame.draw.circle(rings, (255, 255, 255, 8), (cx, cy), r, 1)
        screen.blit(rings, (0, 0))

        # пыль
        dust_layer = pygame.Surface((w, h), pygame.SRCALPHA)
        for d in self.dust:
            pygame.draw.circle(
                dust_layer, (210, 205, 190, d.alpha), (int(d.x), int(d.y)), d.size
            )
        screen.blit(dust_layer, (0, 0))

        # зерно
        ox, oy = self.grain_offset
        gw, gh = self.grain.get_size()
        for ty in range(-oy, h, gh):
            for tx in range(-ox, w, gw):
                screen.blit(self.grain, (tx, ty))

        screen.blit(self.scanlines, (0, 0))
        screen.blit(self.vignette, (0, 0))

    # ------------------------------------------------------------------ #
    def draw_header(self):
        screen = self.screen
        w, _ = screen.get_size()
        pad = self.pad
        cy = self.top_h // 2

        logo = render_spaced(self.font_logo, "ESCAPE FROM TARKOV", ACCENT_HI, 4)
        screen.blit(logo, (pad, cy - logo.get_height() // 2))

        tag_x = pad + logo.get_width() + 14
        tag_rect = pygame.Rect(tag_x, cy - 13, 40, 26)
        pygame.draw.rect(screen, ACCENT, tag_rect, border_radius=2)
        tag = render_spaced(self.font_small_bold, "2D", (18, 18, 16), 1)
        screen.blit(tag, (tag_rect.centerx - tag.get_width() // 2,
                          tag_rect.centery - tag.get_height() // 2))

        # правая часть шапки
        clock = datetime.datetime.now().strftime("%H:%M:%S")
        right_items = [
            (f"ОНЛАЙН {int(self.online):,}".replace(",", " "), TEXT_DIM),
            (f"СЕРВЕР EU-1", TEXT_DIM),
            (clock, ACCENT),
        ]
        x = w - pad
        for text, color in right_items:
            surf = self.font_mono.render(text, True, color)
            x -= surf.get_width()
            screen.blit(surf, (x, cy - surf.get_height() // 2))
            x -= 26

        # индикатор соединения
        blink = 0.55 + 0.45 * math.sin(self.time * 3.0)
        dot_color = lerp_color((60, 90, 60), (120, 200, 120), blink)
        pygame.draw.circle(screen, dot_color, (x - 4, cy), 4)
        ping = self.font_mono.render(f"{self.ping} МС", True, TEXT_DIM)
        screen.blit(ping, (x - 4 - 14 - ping.get_width(), cy - ping.get_height() // 2))

        pygame.draw.line(screen, LINE, (pad, self.top_h), (w - pad, self.top_h), 1)

    # ------------------------------------------------------------------ #
    def draw_profile(self):
        screen = self.screen
        r = self.profile_rect

        panel = pygame.Surface(r.size, pygame.SRCALPHA)
        panel.fill((20, 20, 17, 130))
        screen.blit(panel, r.topleft)
        pygame.draw.rect(screen, LINE, r, 1)
        pygame.draw.rect(screen, ACCENT, (r.x, r.y, 3, r.h))

        # аватар
        av = pygame.Rect(r.x + 16, r.y + 16, 76, 76)
        pygame.draw.rect(screen, (28, 28, 24), av)
        pygame.draw.rect(screen, ACCENT, av, 1)
        if self.avatar:
            screen.blit(self.avatar, av)
        else:
            mono = self.font_logo.render("—", True, ACCENT_HI)
            screen.blit(mono, mono.get_rect(center=av.center))

        # бейдж уровня
        badge = pygame.Rect(av.right - 18, av.bottom - 14, 34, 20)
        pygame.draw.rect(screen, (14, 14, 12), badge)
        pygame.draw.rect(screen, ACCENT, badge, 1)
        lvl = self.font_small_bold.render(str(self.level), True, ACCENT_HI)
        screen.blit(lvl, (badge.centerx - lvl.get_width() // 2,
                          badge.centery - lvl.get_height() // 2))

        tx = av.right + 16
        name = render_spaced(self.font_title, self.nickname, TEXT, 1)
        screen.blit(name, (tx, r.y + 18))

        faction = self.font_small_bold.render(self.faction, True, ACCENT)
        screen.blit(faction, (tx, r.y + 46))

        # опыт
        bar = pygame.Rect(tx, r.y + 76, r.width - (tx - r.x) - 18, 5)
        pygame.draw.rect(screen, (40, 40, 35), bar)
        fill = bar.copy()
        fill.width = max(1, int(bar.width * self.xp))
        pygame.draw.rect(screen, ACCENT, fill)
        xp_text = self.font_tiny.render(
            f"ОПЫТ  {int(self.xp * 100)}%", True, TEXT_DIM
        )
        screen.blit(xp_text, (tx, bar.bottom + 6))

    # ------------------------------------------------------------------ #
    def draw_buttons(self):
        screen = self.screen
        for i, btn in enumerate(self.buttons):
            p = btn.progress
            r = btn.rect
            is_quit = btn.action == "quit"

            panel = pygame.Surface(r.size, pygame.SRCALPHA)
            panel.fill((24, 24, 20, int(26 + 74 * p)))
            screen.blit(panel, r.topleft)

            # левая акцентная полоса
            bar_h = int(r.h * (0.30 + 0.70 * p))
            bar_rect = pygame.Rect(
                r.x, r.y + (r.h - bar_h) // 2, int(3 + 3 * p), bar_h
            )
            bar_color = lerp_color(LINE, DANGER if is_quit else ACCENT_HI, p)
            pygame.draw.rect(screen, bar_color, bar_rect)

            # подсветка строки
            if p > 0.01:
                hl = pygame.Surface((r.w, r.h), pygame.SRCALPHA)
                hl.fill((255, 240, 200, int(14 * p)))
                screen.blit(hl, r.topleft)

            label_color = lerp_color(TEXT_DIM, ACCENT_HI if not is_quit else (214, 132, 116), p)
            label = render_spaced(self.font_btn, btn.label, label_color, 2)
            lx = r.x + 22 + int(10 * p)
            screen.blit(label, (lx, r.centery - label.get_height() // 2))

            # маркер выбора
            if p > 0.02:
                chx = r.x + 22 + int(10 * p) + label.get_width() + 14
                alpha = int(200 * p)
                chev = self.font_small_bold.render(">>", True, ACCENT_HI)
                chev.set_alpha(alpha)
                screen.blit(chev, (chx, r.centery - chev.get_height() // 2))

            # подсказка справа от кнопки
            if p > 0.02:
                hint = render_spaced(self.font_tiny, btn.hint, TEXT_FAINT, 1)
                hint.set_alpha(int(190 * p))
                screen.blit(hint, (r.right + 18, r.centery - hint.get_height() // 2))

            pygame.draw.line(screen, (30, 30, 26), (r.x, r.bottom), (r.right, r.bottom), 1)

    # ------------------------------------------------------------------ #
    def draw_card(self):
        screen = self.screen
        r = self.card_rect

        panel = pygame.Surface(r.size, pygame.SRCALPHA)
        panel.fill((18, 18, 15, 150))
        screen.blit(panel, r.topleft)
        pygame.draw.rect(screen, LINE, r, 1)
        pygame.draw.rect(screen, ACCENT, (r.x, r.y, r.w, 2))

        x = r.x + 20
        y = r.y + 18

        title = render_spaced(self.font_tiny, "СПЕЦОПЕРАЦИЯ", ACCENT, 3)
        screen.blit(title, (x, y))

        big = render_spaced(self.font_title, "ТАРКОВ 2D", TEXT, 2)
        screen.blit(big, (x, y + 20))

        desc = self.font_small.render(
            "Событие: рейд на рассвете", True, TEXT_DIM
        )
        screen.blit(desc, (x, y + 54))

        # таймер
        secs = int(self.event_seconds)
        timer_text = f"{secs // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
        timer = render_spaced(self.font_title, timer_text, ACCENT_HI, 2)
        screen.blit(timer, (x, y + 80))

        # прогресс события
        bar = pygame.Rect(x, r.bottom - 30, r.w - 40, 5)
        pygame.draw.rect(screen, (40, 40, 35), bar)
        fill = bar.copy()
        fill.width = max(1, int(bar.width * 0.37))
        pygame.draw.rect(screen, ACCENT, fill)

        note = self.font_tiny.render("ДО КОНЦА СОБЫТИЯ", True, TEXT_FAINT)
        screen.blit(note, (x, bar.y - 16))

        # декоративный угол
        pygame.draw.line(screen, ACCENT, (r.right - 26, r.bottom - 12),
                         (r.right - 12, r.bottom - 12), 1)
        pygame.draw.line(screen, ACCENT, (r.right - 12, r.bottom - 26),
                         (r.right - 12, r.bottom - 12), 1)

    # ------------------------------------------------------------------ #
    def draw_footer(self):
        screen = self.screen
        w, h = screen.get_size()
        pad = self.pad
        y = h - self.bottom_h

        pygame.draw.line(screen, LINE, (pad, y), (w - pad, y), 1)

        cy = y + self.bottom_h // 2
        left = self.font_tiny.render(
            "ВЕРСИЯ 0.1.0   |   СБОРКА 2D", True, TEXT_FAINT
        )
        screen.blit(left, (pad, cy - left.get_height() // 2))

        hint_text = "W/S  ВЫБОР    ENTER  ПОДТВЕРДИТЬ    F11  ЭКРАН    ESC  ВЫХОД"
        hint = render_spaced(self.font_tiny, hint_text, TEXT_FAINT, 1)
        screen.blit(hint, (w - pad - hint.get_width(), cy - hint.get_height() // 2))

        # тост
        if self.toast_timer > 0 and self.toast_text:
            alpha = 255 if self.toast_timer > 0.5 else int(255 * (self.toast_timer / 0.5))
            toast = render_spaced(self.font_small_bold, ">> " + self.toast_text, ACCENT_HI, 1)
            toast.set_alpha(alpha)
            screen.blit(toast, (pad, y - 34))

    # ------------------------------------------------------------------ #
    def draw(self):
        self.draw_background()
        self.draw_header()
        self.draw_profile()
        self.draw_buttons()
        self.draw_card()
        self.draw_footer()

        if self.intro > 0:
            fade = pygame.Surface(self.screen.get_size())
            fade.fill((0, 0, 0))
            fade.set_alpha(int(255 * (self.intro ** 1.5)))
            self.screen.blit(fade, (0, 0))

        pygame.display.flip()

    # ------------------------------------------------------------------ #
    def run(self):
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)

            for event in pygame.event.get():
                self.handle_event(event)

            self.update(dt)
            self.draw()

        return self.result


# --------------------------------------------------------------------------- #
#  Экран выбора локации
# --------------------------------------------------------------------------- #
class CharacterSelect:
    def __init__(self):
        self.screen = pygame.display.get_surface()
        self.profile = inventory.Profile()
        if Path(inventory.STASH_PATH).is_file():
            self.profile.load()
        else:
            self.profile.load(StashScreen.DEFAULTS, StashScreen.DEFAULT_EQUIPMENT)
        self.ids = tuple(HEROES)
        self.selected = self.ids.index(self.profile.hero_id) if self.profile.hero_id else 0
        self.portraits = [pygame.image.load(ASSETS / HEROES[key].portrait).convert() for key in self.ids]
        self.title = load_font(34, True)
        self.heading = load_font(28, True)
        self.body = load_font(17)
        self.small = load_font(14, True)
        self.clock = pygame.time.Clock()
        self.running = True
        self.result = None
        self.error = ""
        self.layout()

    def layout(self):
        w, h = self.screen.get_size()
        width = min(w-96, 1060)
        left = (w-width)//2
        gap = 22
        card_w = (width-gap)//2
        self.cards = [pygame.Rect(left+i*(card_w+gap), 116, card_w, h-222) for i in range(2)]
        self.confirm = pygame.Rect(left+width-220, h-78, 220, 47)
        self.back = pygame.Rect(left, h-78, 130, 47)
        self.photos = []
        for rect, portrait in zip(self.cards, self.portraits):
            target = (rect.w-4, rect.h-84)
            # Кадрируем по верхней части портрета, сохраняя лицо при изменении окна.
            factor = max(target[0]/portrait.get_width(), target[1]/portrait.get_height())
            size = (round(portrait.get_width()*factor), round(portrait.get_height()*factor))
            photo = pygame.transform.smoothscale(portrait, size)
            self.photos.append(photo.subsurface(((size[0]-target[0])//2, 0, *target)))

    def accept(self):
        self.profile.hero_id = self.ids[self.selected]
        if self.profile.save():
            self.result = self.profile.hero_id
            self.running = False
        else:
            self.error = "Не удалось записать профиль"

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.result = "quit"
            self.running = False
        elif event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode((max(960,event.w), max(600,event.h)), pygame.RESIZABLE)
            self.layout()
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.running = False
            elif event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d, pygame.K_TAB):
                self.selected = 1-self.selected
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.accept()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for index, card in enumerate(self.cards):
                if card.collidepoint(event.pos):
                    self.selected = index
            if self.confirm.collidepoint(event.pos):
                self.accept()
            elif self.back.collidepoint(event.pos):
                self.running = False

    def draw(self):
        self.screen.fill((21, 23, 21))
        left = self.cards[0].left
        self.screen.blit(self.small.render("ЛИЧНОЕ ДЕЛО", True, ACCENT), (left, 25))
        self.screen.blit(self.title.render("Выбор оперативника", True, TEXT), (left, 50))
        for i, (rect, photo, key) in enumerate(zip(self.cards, self.photos, self.ids)):
            hero = HEROES[key]
            selected = i == self.selected
            pygame.draw.rect(self.screen, (34, 36, 31), rect)
            self.screen.blit(photo, (rect.x+2, rect.y+2))
            pygame.draw.rect(self.screen, ACCENT_HI if selected else LINE, rect, 2)
            self.screen.blit(self.heading.render(hero.callsign, True, TEXT), (rect.x+18, rect.bottom-72))
            subtitle = self.body.render(hero.name + "   /   " + hero.occupation, True, TEXT_DIM)
            self.screen.blit(subtitle, (rect.x+18, rect.bottom-36))
            if selected:
                pygame.draw.rect(self.screen, ACCENT_HI, (rect.right-30,rect.bottom-54,14,14))
                pygame.draw.lines(self.screen, PANEL, False,
                                  [(rect.right-28,rect.bottom-47),(rect.right-24,rect.bottom-43),
                                   (rect.right-18,rect.bottom-51)], 2)
        for rect, label, color in ((self.confirm,"ВЫБРАТЬ   [ENTER]",ACCENT_HI),(self.back,"НАЗАД",PANEL)):
            pygame.draw.rect(self.screen,color,rect)
            pygame.draw.rect(self.screen,ACCENT,rect,1)
            text = self.small.render(label,True,PANEL if rect == self.confirm else TEXT)
            self.screen.blit(text,text.get_rect(center=rect.center))
        if self.error:
            self.screen.blit(self.small.render(self.error,True,C_RED),(self.back.right+16,self.back.y+14))
        pygame.display.flip()

    def run(self):
        while self.running:
            self.clock.tick(FPS)
            for event in pygame.event.get():
                self.handle_event(event)
            self.draw()
        return self.result


class LocationSelect:
    """Выбор локации перед рейдом (в стиле карты Tarkov)."""

    LOCATIONS = [
        {"name": "ЗАВОД", "sub": "ЦЕХ • АНТРЕСОЛЬ • МОСТКИ • ТОННЕЛИ",
         "threat": "ВЫСОКАЯ", "available": True},
        {"name": "ТАМОЖНЯ", "sub": "ПОСТ • ОБЩЕЖИТИЕ • САРАИ",
         "threat": "СРЕДНЯЯ", "available": False},
        {"name": "ЛЕС", "sub": "ЛЕСОПИЛКА • СТРОЙКА • ГОРА",
         "threat": "СРЕДНЯЯ", "available": False},
        {"name": "УЛИЦЫ ТАРКОВА", "sub": "ЦЕНТР ГОРОДА",
         "threat": "КРИТИЧЕСКАЯ", "available": False},
    ]

    def __init__(self):
        pygame.init()
        pygame.display.set_caption("ESCAPE FROM TARKOV 2D — ВЫБОР ЛОКАЦИИ")
        self.screen = pygame.display.set_mode(START_SIZE, pygame.RESIZABLE)
        self.clock = pygame.time.Clock()

        self.font_logo = load_font(26, bold=True)
        self.font_title = load_font(24, bold=True)
        self.font_card = load_font(21, bold=True)
        self.font_small = load_font(14)
        self.font_small_bold = load_font(14, bold=True)
        self.font_tiny = load_font(11)
        self.font_mono = pygame.font.SysFont("consolas", 13)

        self.preview_level = "ground"
        self.role = PMC
        self.side = BEAR
        self.selected = 0
        self.progress = [0.0] * len(self.LOCATIONS)
        self.running = True
        self.result = None
        self.time = 0.0
        self.intro = 1.0
        self.toast_text = ""
        self.toast_timer = 0.0

        self.glow = make_radial(256)
        self._build_layers()
        self._spawn_particles()
        self._layout()

    # ------------------------------------------------------------------ #
    def _build_layers(self):
        size = self.screen.get_size()
        self.background = make_gradient(size)
        self.vignette = make_vignette(size)
        self.scanlines = make_scanlines(size)
        self.grain = make_grain()
        self.grain_offset = (0, 0)

    def _spawn_particles(self):
        w, h = self.screen.get_size()
        self.dust = [Dust(w, h) for _ in range(70)]
        self.fog = [FogBlob(w, h, self.glow) for _ in range(6)]

    # ------------------------------------------------------------------ #
    def _layout(self):
        w, h = self.screen.get_size()
        self.pad = 56
        self.top_h = 66
        self.bottom_h = 46

        self.role_rects = {
            PMC: pygame.Rect(w - self.pad - 372, 90, 180, 36),
            SCAV: pygame.Rect(w - self.pad - 184, 90, 184, 36),
        }
        self.side_rects = {side: rect.move(0, 43)
                           for side, rect in zip(COMPANIES, self.role_rects.values())}
        self.card_rects = []
        cw, ch, gap = 380, 74, 10
        start_y = self.top_h + 126
        for i in range(len(self.LOCATIONS)):
            self.card_rects.append(
                pygame.Rect(self.pad, start_y + i * (ch + gap), cw, ch)
            )

        px = self.pad + cw + 40
        self.preview_rect = pygame.Rect(
            px, start_y, max(300, w - px - self.pad), 4 * (ch + gap) - gap
        )

    # ------------------------------------------------------------------ #
    def _select_location(self):
        loc = self.LOCATIONS[self.selected]
        if not loc["available"]:
            self.toast_text = f"ЛОКАЦИЯ «{loc['name']}» НЕДОСТУПНА"
            self.toast_timer = 2.4
            return
        self.result = "factory"
        self.running = False

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            self.result = None
        elif event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode(
                (max(960, event.w), max(600, event.h)), pygame.RESIZABLE
            )
            self._build_layers()
            self._spawn_particles()
            self._layout()
        elif event.type == pygame.MOUSEMOTION:
            for i, rect in enumerate(self.card_rects):
                if rect.collidepoint(event.pos):
                    self.selected = i
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.role == PMC:
                for side, rect in self.side_rects.items():
                    if rect.collidepoint(event.pos):
                        self.side = side
                        return
            for role, rect in self.role_rects.items():
                if rect.collidepoint(event.pos):
                    self.role = role
                    return
            for i, rect in enumerate(self.card_rects):
                if rect.collidepoint(event.pos):
                    self.selected = i
                    self._select_location()
                    break
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_1, pygame.K_2):
                self.role = PMC if event.key == pygame.K_1 else SCAV
            elif event.key in (pygame.K_a, pygame.K_d, pygame.K_LEFT, pygame.K_RIGHT):
                self.role = PMC
                self.side = BEAR if event.key in (pygame.K_a, pygame.K_LEFT) else USEC
            elif event.key == pygame.K_TAB:
                levels = tuple(PLANS)
                self.preview_level = levels[(levels.index(self.preview_level) + 1) % len(levels)]
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % len(self.LOCATIONS)
            elif event.key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % len(self.LOCATIONS)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._select_location()
            elif event.key == pygame.K_ESCAPE:
                self.result = None
                self.running = False

    # ------------------------------------------------------------------ #
    def update(self, dt):
        self.time += dt
        if self.intro > 0:
            self.intro = max(0.0, self.intro - dt / 1.0)
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)

        w, h = self.screen.get_size()
        for d in self.dust:
            d.update(dt, w, h, self.time)

        for i in range(len(self.progress)):
            target = 1.0 if i == self.selected else 0.0
            self.progress[i] += (target - self.progress[i]) * min(1.0, dt * 16.0)

        self.grain_offset = (random.randrange(0, 192), random.randrange(0, 192))

    # ------------------------------------------------------------------ #
    def draw_background(self):
        screen = self.screen
        w, h = screen.get_size()
        screen.blit(self.background, (0, 0))
        for blob in self.fog:
            blob.draw(screen, self.time)

        dust_layer = pygame.Surface((w, h), pygame.SRCALPHA)
        for d in self.dust:
            pygame.draw.circle(dust_layer, (210, 205, 190, d.alpha),
                               (int(d.x), int(d.y)), d.size)
        screen.blit(dust_layer, (0, 0))

        ox, oy = self.grain_offset
        gw, gh = self.grain.get_size()
        for ty in range(-oy, h, gh):
            for tx in range(-ox, w, gw):
                screen.blit(self.grain, (tx, ty))

        screen.blit(self.scanlines, (0, 0))
        screen.blit(self.vignette, (0, 0))

    def draw_header(self):
        screen = self.screen
        w, _ = screen.get_size()
        pad = self.pad
        cy = self.top_h // 2

        logo = render_spaced(self.font_logo, "ESCAPE FROM TARKOV", ACCENT_HI, 4)
        screen.blit(logo, (pad, cy - logo.get_height() // 2))
        tag_rect = pygame.Rect(pad + logo.get_width() + 14, cy - 12, 40, 24)
        pygame.draw.rect(screen, ACCENT, tag_rect, border_radius=2)
        tag = render_spaced(self.font_small_bold, "2D", (18, 18, 16), 1)
        screen.blit(tag, (tag_rect.centerx - tag.get_width() // 2,
                          tag_rect.centery - tag.get_height() // 2))

        back = render_spaced(self.font_tiny, "ESC — НАЗАД В МЕНЮ", TEXT_DIM, 1)
        screen.blit(back, (w - pad - back.get_width(), cy - back.get_height() // 2))
        pygame.draw.line(screen, LINE, (pad, self.top_h), (w - pad, self.top_h), 1)

    # ------------------------------------------------------------------ #
    def draw_cards(self):
        screen = self.screen
        title = render_spaced(self.font_title, "ВЫБОР ЛОКАЦИИ", ACCENT_HI, 3)
        screen.blit(title, (self.pad, self.top_h + 34))
        for number, (role, rect) in enumerate(self.role_rects.items(), 1):
            active = self.role == role
            pygame.draw.rect(screen, ACCENT_HI if active else PANEL, rect)
            pygame.draw.rect(screen, ACCENT if rect.collidepoint(pygame.mouse.get_pos()) else LINE, rect, 1)
            label = self.font_small_bold.render(f"[{number}]   {role.upper()}", True, PANEL if active else TEXT)
            screen.blit(label, label.get_rect(center=rect.center))
        if self.role == PMC:
            for key, (side, rect) in zip(("A", "D"), self.side_rects.items()):
                color = COMPANIES[side].color
                active = side == self.side
                hot = rect.collidepoint(pygame.mouse.get_pos())
                pygame.draw.rect(screen, color if active else PANEL, rect)
                pygame.draw.rect(screen, color if hot or active else LINE, rect, 1)
                text = self.font_small_bold.render(f"[{key}]   {side}", True, PANEL if active else color)
                screen.blit(text, text.get_rect(center=rect.center))
            desc = f"Личный схрон   /   Свои {self.side} нейтральны до первого попадания"
            detail = f"Боты {self.side}   •   {COMPANIES[self.side].description}"
            color = COMPANIES[self.side].color
        else:
            desc = "Случайное снаряжение   /   Свои нейтральны до первого попадания"
            detail = "Обе ЧВК враждебны. Личные вещи останутся в схроне."
            color = ACCENT_HI
        screen.blit(self.font_small.render(desc, True, color), (self.pad, 136))
        screen.blit(self.font_small.render(detail, True, TEXT_DIM), (self.pad, 157))

        for i, (loc, rect) in enumerate(zip(self.LOCATIONS, self.card_rects)):
            p = self.progress[i]
            available = loc["available"]

            panel_s = pygame.Surface(rect.size, pygame.SRCALPHA)
            panel_s.fill((22, 22, 19, int(120 + 70 * p)))
            screen.blit(panel_s, rect.topleft)
            pygame.draw.rect(screen, LINE, rect, 1)

            bar_h = int(rect.h * (0.35 + 0.65 * p))
            bar = pygame.Rect(rect.x, rect.y + (rect.h - bar_h) // 2,
                              int(3 + 3 * p), bar_h)
            bar_color = lerp_color(LINE, ACCENT_HI if available else (110, 106, 96), p)
            pygame.draw.rect(screen, bar_color, bar)

            if p > 0.01:
                hl = pygame.Surface(rect.size, pygame.SRCALPHA)
                hl.fill((255, 240, 200, int(12 * p)))
                screen.blit(hl, rect.topleft)

            name_color = lerp_color(TEXT_DIM if available else TEXT_FAINT,
                                    ACCENT_HI if available else TEXT_DIM, p)
            name = render_spaced(self.font_card, loc["name"], name_color, 2)
            screen.blit(name, (rect.x + 22, rect.y + 12))

            sub_line = self.font_tiny.render(loc["sub"], True, TEXT_FAINT)
            screen.blit(sub_line, (rect.x + 22, rect.y + 40))

            threat = self.font_tiny.render("УГРОЗА: " + loc["threat"], True,
                                           TEXT_DIM if available else TEXT_FAINT)
            screen.blit(threat, (rect.x + 22, rect.y + 55))

            status_text = "ДОСТУПНО" if available else "ЗАКРЫТО"
            status_color = C_GREEN if available else TEXT_FAINT
            status = render_spaced(self.font_small_bold, status_text, status_color, 1)
            screen.blit(status, (rect.right - 18 - status.get_width(), rect.y + 14))

            if available:
                players = self.font_tiny.render("ОДИН ИГРОК", True, TEXT_FAINT)
                screen.blit(players, (rect.right - 18 - players.get_width(),
                                      rect.y + 44))

    # ------------------------------------------------------------------ #
    def draw_preview(self):
        screen = self.screen
        r = self.preview_rect
        panel_s = pygame.Surface(r.size, pygame.SRCALPHA)
        panel_s.fill((22, 22, 19, 150))
        screen.blit(panel_s, r.topleft)
        pygame.draw.rect(screen, LINE, r, 1)

        title = render_spaced(self.font_tiny, "СХЕМА ЛОКАЦИИ", ACCENT, 3)
        screen.blit(title, (r.x + 18, r.y + 14))
        name = render_spaced(self.font_title, "ЗАВОД", TEXT, 3)
        screen.blit(name, (r.x + 18, r.y + 32))

        if self.preview_level == "ground":
            boss = self.font_small_bold.render("БОСС  /  ТАГИЛЛА", True, (223, 135, 99))
            screen.blit(boss, (r.right - 18 - boss.get_width(), r.y + 39))
        plan = PLANS[self.preview_level]
        caption = self.font_tiny.render(LEVEL_NAMES[self.preview_level] + "    [TAB] ЯРУС", True, ACCENT_HI)
        screen.blit(caption, (r.x + 18, r.y + 65))
        gw, gh = GRID_SIZE
        scale = min((r.w - 40) / gw, (r.h - 118) / gh)
        ox = r.centerx - gw * scale / 2
        oy = r.y + 81

        def scaled(x, y, w, h):
            return pygame.Rect(round(ox+x*scale), round(oy+y*scale),
                               max(1, round(w*scale)), max(1, round(h*scale)))

        for x, y, w, h in plan.passages:
            pygame.draw.rect(screen, (88, 86, 76), scaled(x,y,w,h))
        for x,y,w,h,_ in plan.rooms:
            room = scaled(x,y,w,h)
            pygame.draw.rect(screen, (86, 88, 77), room)
            pygame.draw.rect(screen, (128, 125, 105), room, 1)
        for x,y,w,h,_ in plan.equipment:
            pygame.draw.rect(screen, (43, 47, 42), scaled(x,y,w,h))
        for x,y,w,h,_ in plan.exits:
            pygame.draw.rect(screen, C_GREEN, scaled(x,y,w,h))
        for lower, upper, x, y in STAIRS:
            if self.preview_level in (lower, upper):
                pygame.draw.circle(screen, (111, 201, 213), scaled(x,y,1,1).center, 3)
        if self.preview_level == "ground":
            pygame.draw.circle(screen, ACCENT_HI, scaled(*ENTRY,1,1).center, 4)

        legend = self.font_tiny.render("БИРЮЗОВЫЙ — ЛЕСТНИЦА     ЗЕЛЁНЫЙ — ВЫХОД", True, TEXT_DIM)
        screen.blit(legend, (r.x + 18, r.bottom - 21))

    # ------------------------------------------------------------------ #
    def draw_footer(self):
        screen = self.screen
        w, h = screen.get_size()
        y = h - self.bottom_h
        pygame.draw.line(screen, LINE, (self.pad, y), (w - self.pad, y), 1)

        cy = y + self.bottom_h // 2
        left = self.font_tiny.render("ВЕРСИЯ 0.1.0   |   СБОРКА 2D", True, TEXT_FAINT)
        screen.blit(left, (self.pad, cy - left.get_height() // 2))

        hint = render_spaced(
            self.font_tiny,
            "W/S  ВЫБОР    ENTER  НАЧАТЬ РЕЙД    ESC  НАЗАД",
            TEXT_FAINT, 1)
        screen.blit(hint, (w - self.pad - hint.get_width(), cy - hint.get_height() // 2))

        if self.toast_timer > 0 and self.toast_text:
            alpha = 255 if self.toast_timer > 0.5 else int(255 * (self.toast_timer / 0.5))
            toast = render_spaced(self.font_small_bold, ">> " + self.toast_text,
                                  ACCENT_HI, 1)
            toast.set_alpha(alpha)
            screen.blit(toast, (self.pad, y - 34))

    # ------------------------------------------------------------------ #
    def draw(self):
        self.draw_background()
        self.draw_header()
        self.draw_cards()
        self.draw_preview()
        self.draw_footer()

        if self.intro > 0:
            fade = pygame.Surface(self.screen.get_size())
            fade.fill((0, 0, 0))
            fade.set_alpha(int(255 * (self.intro ** 1.5)))
            self.screen.blit(fade, (0, 0))

        pygame.display.flip()

    # ------------------------------------------------------------------ #
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
        return self.result


# --------------------------------------------------------------------------- #
#  Экран схрона (личный сейф с сеточным инвентарём)
# --------------------------------------------------------------------------- #
class StashScreen:
    """Схрон в стиле Tarkov: сетка ячеек, перетаскивание, сохранение в JSON."""

    DEFAULTS = inventory.START_ITEMS
    DEFAULT_EQUIPMENT = inventory.START_EQUIPMENT

    def __init__(self):
        pygame.init()
        pygame.display.set_caption("ESCAPE FROM TARKOV 2D — СХРОН")
        self.screen = pygame.display.set_mode(START_SIZE, pygame.RESIZABLE)
        self.clock = pygame.time.Clock()

        self.font_logo = load_font(26, bold=True)
        self.font_title = load_font(24, bold=True)
        self.font_med = load_font(20, bold=True)
        self.font_small = load_font(14)
        self.font_small_bold = load_font(14, bold=True)
        self.font_tiny = load_font(11)
        self.font_mono = pygame.font.SysFont("consolas", 13)

        self.profile = inventory.Profile(cell=40)
        self.profile.load(defaults_items=self.DEFAULTS,
                          defaults_equipment=self.DEFAULT_EQUIPMENT)
        self.grid = self.profile.stash
        self.pockets = self.profile.pockets
        self.rig = self.profile.rig
        self.equipment = self.profile.equipment
        self.slot_cells = {}
        self.pocket_rect = pygame.Rect(0, 0, 0, 0)
        self.rig_rect = pygame.Rect(0, 0, 0, 0)

        self.drag_item = None
        self.drag_off = (0, 0)
        self.drag_source = None
        self.drag_cell = inventory.SLOT_CELL
        self.hover = None
        self.running = True
        self.time = 0.0
        self.intro = 1.0
        self.toast_text = ""
        self.toast_timer = 0.0

        self.glow = make_radial(256)
        self._build_layers()
        self._spawn_particles()
        self._layout()

    # ------------------------------------------------------------------ #
    def _build_layers(self):
        size = self.screen.get_size()
        self.background = make_gradient(size)
        self.vignette = make_vignette(size)
        self.scanlines = make_scanlines(size)
        self.grain = make_grain()
        self.grain_offset = (0, 0)

    def _spawn_particles(self):
        w, h = self.screen.get_size()
        self.dust = [Dust(w, h) for _ in range(70)]
        self.fog = [FogBlob(w, h, self.glow) for _ in range(6)]

    def _toast(self, text, duration=2.0):
        self.toast_text = text
        self.toast_timer = duration

    # ------------------------------------------------------------------ #
    def _layout(self):
        w, h = self.screen.get_size()
        self.pad = 40
        self.top_h = 66
        self.bottom_h = 46
        top = self.top_h + 100

        self.grid.rect.topleft = (self.pad, top)

        cell = inventory.SLOT_CELL
        self.doll_rect = pygame.Rect(self.grid.rect.right + 18, top, 226,
                                     self.grid.rect.h)
        bx, by = self.doll_rect.x + 14, self.doll_rect.y + 44

        def slot(key, x, y):
            sw, sh = inventory.SLOT_SIZES[key]
            return pygame.Rect(x, y, sw * cell, sh * cell)

        self.slot_cells = {
            "weapon": slot("weapon", bx, by),
            "armor": slot("armor", bx, by + 2 * cell + 22),
            "helmet": slot("helmet", bx + 2 * cell + 16, by + 2 * cell + 22),
            "glasses": slot("glasses", bx, by + 4 * cell + 40),
            "mask": slot("mask", bx + cell + 10, by + 4 * cell + 40),
            "rig": slot("rig", bx + 2 * cell + 16, by + 4 * cell + 40),
            "backpack": slot("backpack", bx, by + 6 * cell + 58),
        }

        mid_x = self.doll_rect.right + 18
        self.pocket_rect = pygame.Rect(mid_x, top + 44,
                                       self.pockets.cols * self.pockets.cell,
                                       self.pockets.rows * self.pockets.cell)
        self.pockets.rect.topleft = self.pocket_rect.topleft
        self.rig_rect = pygame.Rect(mid_x, self.pocket_rect.bottom + 44,
                                    self.rig.cols * self.rig.cell,
                                    self.rig.rows * self.rig.cell)
        self.rig.rect.topleft = self.rig_rect.topleft

        gx = mid_x + max(self.pocket_rect.w, self.rig_rect.w) + 18
        self.info_rect = pygame.Rect(gx, top, max(260, w - gx - self.pad),
                                     self.grid.rect.h)
        self.btn_sort = pygame.Rect(self.info_rect.x + 20,
                                    self.info_rect.bottom - 104,
                                    self.info_rect.w - 40, 38)
        self.btn_back = pygame.Rect(self.info_rect.x + 20,
                                    self.info_rect.bottom - 56,
                                    self.info_rect.w - 40, 38)

    # ------------------------------------------------------------------ #
    def _sort(self):
        self.grid.sort()
        self.profile.save()
        self._toast("СХРОН ОТСОРТИРОВАН")

    # ------------------------------------------------------------------ #
    def _grids(self):
        grids = [self.grid, self.pockets]
        if self.profile.rig_dims():
            grids.append(self.rig)
        return grids

    def _pick(self, pos):
        for key, rect in self.slot_cells.items():
            if rect.collidepoint(pos) and self.equipment.get(key):
                item = self.profile.equipped(key)
                return (item, (pos[0] - rect.x, pos[1] - rect.y),
                        ("slot", key), inventory.SLOT_CELL)
        item, off, grid = inventory.begin_drag_in(self._grids(), pos)
        if item is not None:
            return item, off, ("grid", grid), grid.cell
        return None, None, None, 0

    def _drop(self, pos):
        item = self.drag_item
        source = self.drag_source
        cats = inventory.SLOT_CATEGORIES

        # ---- в слот экипировки --------------------------------------
        for key, rect in self.slot_cells.items():
            if not rect.collidepoint(pos):
                continue
            if item["category"] not in cats[key]:
                self._toast("НЕПОДХОДЯЩИЙ СЛОТ")
                return
            if source[0] == "slot" and source[1] == key:
                return  # тот же слот — ничего не меняем
            old = self.equipment.get(key)
            if key == "rig" and source == ("grid", self.rig):
                self._toast("СНАЧАЛА ПЕРЕМЕСТИТЕ ВЕЩЬ В СХРОН")
                return
            if old and key == "rig":
                if not self.profile.clear_rig():
                    self._toast("НЕТ МЕСТА В СХРОНЕ")
                    return
            elif old:
                returned = self.grid.add(old)
                if returned is None:
                    self._toast("НЕТ МЕСТА В СХРОНЕ")
                    return
                if key in self.profile.equipment_durability:
                    returned["durability"] = self.profile.equipment_durability.pop(key)
            if "durability" in item:
                self.profile.equipment_durability[key] = item["durability"]
            if source[0] == "grid":
                source[1].remove(item)
            else:
                self.equipment[source[1]] = None
            if key == "rig":
                self.profile.set_rig(item["name"])
            else:
                self.equipment[key] = item["name"]
            self.profile.save()
            self._toast("ЭКИПИРОВАНО: " + item["name"])
            return

        grids = self._grids()

        # ---- снять из слота в одну из сеток -------------------------
        if source[0] == "slot":
            key = source[1]
            target = next((g for g in grids if g.rect.collidepoint(pos)), None)
            if target is None:
                return
            if key == "rig":
                if target is not self.grid or not self.profile.clear_rig(pos):
                    self._toast("НУЖНО МЕСТО В СХРОНЕ")
                    return
            else:
                if not inventory.drop_centered(target, item, pos):
                    self._toast("НЕТ МЕСТА")
                    return
                self.equipment[key] = None
                self.profile.equipment_durability.pop(key, None)
            self.profile.save()
            self._toast("СНЯТО: " + item["name"])
            return

        # ---- перенос между сетками ----------------------------------
        if inventory.drop_in(grids, source[1], item, self.drag_off, pos):
            self.profile.save()

    def _pack_med(self, pos):
        if self.drag_item:
            return
        for source in self._grids():
            item = source.item_at(pos)
            if not item or item["name"] not in MEDS:
                continue
            targets = self._grids()[1:] if source is self.grid else [self.grid]
            for target in targets:
                added = target.add(item["name"])
                if added is None:
                    continue
                index = source.items.index(item)
                item["count"] -= 1
                if not item["count"]:
                    source.remove(item)
                if not self.profile.save():
                    if not item["count"]:
                        source.items.insert(index, item)
                    item["count"] += 1
                    added["count"] -= 1
                    if not added["count"]:
                        target.remove(added)
                    self._toast("НЕ УДАЛОСЬ СОХРАНИТЬ")
                    return
                prefix = "В РЕЙД" if source is self.grid else "В СХРОН"
                self._toast(f"{prefix}  •  {item['name']} × 1")
                self.hover = None
                return
            self._toast("НЕТ СВОБОДНОГО МЕСТА")
            return

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode(
                (max(960, event.w), max(600, event.h)), pygame.RESIZABLE
            )
            self._build_layers()
            self._spawn_particles()
            self._layout()
        elif event.type == pygame.MOUSEMOTION:
            self.hover = None
            for grid in self._grids():
                if grid.rect.collidepoint(event.pos):
                    self.hover = grid.item_at(event.pos)
                    break
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self._pack_med(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.btn_sort.collidepoint(event.pos):
                self._sort()
            elif self.btn_back.collidepoint(event.pos):
                self.running = False
            else:
                item, off, source, cell = self._pick(event.pos)
                if item is not None:
                    self.drag_item = item
                    self.drag_off = off
                    self.drag_source = source
                    self.drag_cell = cell
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.drag_item is not None:
                self._drop(event.pos)
                self.drag_item = None
                self.drag_source = None
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.running = False
            elif event.key == pygame.K_s:
                self._sort()

    # ------------------------------------------------------------------ #
    def update(self, dt):
        self.time += dt
        if self.intro > 0:
            self.intro = max(0.0, self.intro - dt / 1.0)
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)

        w, h = self.screen.get_size()
        for d in self.dust:
            d.update(dt, w, h, self.time)
        self.grain_offset = (random.randrange(0, 192), random.randrange(0, 192))

    # ------------------------------------------------------------------ #
    def draw_background(self):
        screen = self.screen
        w, h = screen.get_size()
        screen.blit(self.background, (0, 0))
        for blob in self.fog:
            blob.draw(screen, self.time)

        dust_layer = pygame.Surface((w, h), pygame.SRCALPHA)
        for d in self.dust:
            pygame.draw.circle(dust_layer, (210, 205, 190, d.alpha),
                               (int(d.x), int(d.y)), d.size)
        screen.blit(dust_layer, (0, 0))

        ox, oy = self.grain_offset
        gw, gh = self.grain.get_size()
        for ty in range(-oy, h, gh):
            for tx in range(-ox, w, gw):
                screen.blit(self.grain, (tx, ty))

        screen.blit(self.scanlines, (0, 0))
        screen.blit(self.vignette, (0, 0))

    def draw_header(self):
        screen = self.screen
        w, _ = screen.get_size()
        cy = self.top_h // 2
        logo = render_spaced(self.font_logo, "ESCAPE FROM TARKOV", ACCENT_HI, 4)
        screen.blit(logo, (self.pad, cy - logo.get_height() // 2))
        tag_rect = pygame.Rect(self.pad + logo.get_width() + 14, cy - 12, 40, 24)
        pygame.draw.rect(screen, ACCENT, tag_rect, border_radius=2)
        tag = render_spaced(self.font_small_bold, "2D", (18, 18, 16), 1)
        screen.blit(tag, (tag_rect.centerx - tag.get_width() // 2,
                          tag_rect.centery - tag.get_height() // 2))
        back = render_spaced(self.font_tiny, "ESC — В МЕНЮ", TEXT_DIM, 1)
        screen.blit(back, (w - self.pad - back.get_width(),
                           cy - back.get_height() // 2))
        pygame.draw.line(screen, LINE, (self.pad, self.top_h), (w - self.pad, self.top_h), 1)

    # ------------------------------------------------------------------ #
    def draw_stash(self):
        screen = self.screen
        title = render_spaced(self.font_title, "СХРОН", ACCENT_HI, 3)
        screen.blit(title, (self.pad, self.top_h + 30))
        sub = render_spaced(self.font_tiny,
                            f"ЛИЧНЫЙ СЕЙФ • {self.grid.item_count()} ПРЕДМЕТОВ",
                            TEXT_FAINT, 2)
        screen.blit(sub, (self.pad, self.top_h + 64))

        inventory.draw_grid(screen, self.grid, self.font_tiny,
                            drag_item=self.drag_item, hover_item=self.hover)

        self._draw_doll()

        # карманы
        inventory.draw_grid(screen, self.pockets, self.font_tiny,
                            drag_item=self.drag_item, hover_item=self.hover,
                            label="КАРМАНЫ")
        # разгрузка
        if self.profile.rig_dims():
            inventory.draw_grid(screen, self.rig, self.font_tiny,
                                drag_item=self.drag_item, hover_item=self.hover,
                                label="РАЗГРУЗКА")
        else:
            r = self.rig_rect
            pygame.draw.rect(screen, (20, 20, 18), r)
            pygame.draw.rect(screen, LINE, r, 1)
            screen.blit(self.font_tiny.render("НЕТ РАЗГРУЗКИ", True, C_FAINT),
                        (r.x, r.y - 14))

        # панель информации
        r = self.info_rect
        panel_s = pygame.Surface(r.size, pygame.SRCALPHA)
        panel_s.fill((22, 22, 19, 160))
        screen.blit(panel_s, r.topleft)
        pygame.draw.rect(screen, LINE, r, 1)
        pygame.draw.rect(screen, ACCENT, (r.x, r.y, 3, r.h))

        screen.blit(render_spaced(self.font_small_bold, "ИНФОРМАЦИЯ", ACCENT, 2),
                    (r.x + 20, r.y + 18))

        total = inventory.format_money(self.grid.total_value())
        screen.blit(self.font_tiny.render("СТОИМОСТЬ СХРОНА", True, C_FAINT),
                    (r.x + 20, r.y + 46))
        screen.blit(self.font_med.render(total, True, ACCENT_HI), (r.x + 20, r.y + 62))

        pygame.draw.line(screen, LINE, (r.x + 20, r.y + 100), (r.right - 20, r.y + 100), 1)

        if self.hover is not None:
            item = self.hover
            screen.blit(self.font_small_bold.render(item["name"], True, TEXT),
                        (r.x + 20, r.y + 116))
            screen.blit(self.font_tiny.render(
                f"РАЗМЕР: {item['w']}x{item['h']}", True, C_DIM), (r.x + 20, r.y + 140))
            price = inventory.format_money(item["value"])
            screen.blit(self.font_tiny.render("ЦЕНА: " + price, True, ACCENT_HI),
                        (r.x + 20, r.y + 156))
            screen.blit(self.font_tiny.render(
                f"ЗАНИМАЕТ {item['w'] * item['h']} ЯЧЕЕК", True, C_FAINT),
                (r.x + 20, r.y + 172))
        else:
            screen.blit(self.font_tiny.render("НАВЕДИТЕ НА ПРЕДМЕТ", True, C_FAINT),
                        (r.x + 20, r.y + 120))
            screen.blit(self.font_tiny.render("ЧТОБЫ УВИДЕТЬ ДАННЫЕ", True, C_FAINT),
                        (r.x + 20, r.y + 136))

        # кнопки
        self._draw_button(self.btn_sort, "СОРТИРОВАТЬ", "S")
        self._draw_button(self.btn_back, "В МЕНЮ", "ESC")

        if self.drag_item is not None:
            mx, my = pygame.mouse.get_pos()
            inventory.draw_ghost(screen, self.drag_item,
                                 (mx - self.drag_off[0], my - self.drag_off[1]),
                                 self.drag_cell, self.font_tiny)

    # ------------------------------------------------------------------ #
    def _draw_doll(self):
        screen = self.screen
        r = self.doll_rect
        panel_s = pygame.Surface(r.size, pygame.SRCALPHA)
        panel_s.fill((20, 20, 17, 165))
        screen.blit(panel_s, r.topleft)
        pygame.draw.rect(screen, LINE, r, 1)
        screen.blit(render_spaced(self.font_small_bold, "ПЕРСОНАЖ", ACCENT, 2),
                    (r.x + 16, r.y + 14))

        # силуэт оперативника
        body = pygame.Surface(r.size, pygame.SRCALPHA)
        cx = r.w // 2
        pygame.draw.circle(body, (46, 46, 42, 120), (cx, 116), 22)
        pygame.draw.rect(body, (46, 46, 42, 120), (cx - 26, 142, 52, 100))
        pygame.draw.rect(body, (46, 46, 42, 120), (cx - 40, 146, 14, 76))
        pygame.draw.rect(body, (46, 46, 42, 120), (cx + 26, 146, 14, 76))
        screen.blit(body, r.topleft)

        cats = inventory.SLOT_CATEGORIES
        mouse = pygame.mouse.get_pos()
        dragging_slot = (self.drag_source[1]
                         if self.drag_source and self.drag_source[0] == "slot"
                         else None)

        for key in inventory.SLOT_SIZES:
            rect = self.slot_cells[key]
            pygame.draw.rect(screen, (26, 26, 22), rect)
            compatible = (self.drag_item is not None
                          and self.drag_item["category"] in cats[key]
                          and rect.collidepoint(mouse))
            pygame.draw.rect(screen, C_GREEN if compatible else LINE, rect, 1)
            lbl = self.font_tiny.render(inventory.SLOT_LABELS[key], True, C_FAINT)
            screen.blit(lbl, (rect.x, rect.y - 13))

            name = self.equipment.get(key)
            if name and key != dragging_slot:
                inventory.draw_item(screen, self.profile.equipped(key),
                                    rect, self.font_tiny)

    def _draw_button(self, rect, label, key):
        screen = self.screen
        mouse = pygame.mouse.get_pos()
        hot = rect.collidepoint(mouse)
        pygame.draw.rect(screen, (30, 30, 26) if not hot else (44, 42, 34), rect)
        pygame.draw.rect(screen, ACCENT_HI if hot else LINE, rect, 1)
        text = render_spaced(self.font_small_bold, label, ACCENT_HI if hot else TEXT, 2)
        screen.blit(text, (rect.centerx - text.get_width() // 2,
                           rect.centery - text.get_height() // 2))
        hint = self.font_tiny.render(key, True, C_FAINT)
        screen.blit(hint, (rect.right - 12 - hint.get_width(),
                           rect.centery - hint.get_height() // 2))

    def draw_footer(self):
        screen = self.screen
        w, h = screen.get_size()
        y = h - self.bottom_h
        pygame.draw.line(screen, LINE, (self.pad, y), (w - self.pad, y), 1)
        cy = y + self.bottom_h // 2
        left = render_spaced(
            self.font_tiny,
            "БАЛАНС: " + inventory.format_money(self.profile.money),
            ACCENT, 1)
        screen.blit(left, (self.pad, cy - left.get_height() // 2))
        hint = render_spaced(self.font_tiny,
                             "ПКМ — 1 МЕДИКАМЕНТ В РЕЙД / ОБРАТНО    ЛКМ — ПЕРЕТАЩИТЬ    S — СОРТИРОВАТЬ    ESC — В МЕНЮ",
                             TEXT_FAINT, 1)
        screen.blit(hint, (w - self.pad - hint.get_width(),
                           cy - hint.get_height() // 2))

        if self.toast_timer > 0 and self.toast_text:
            alpha = 255 if self.toast_timer > 0.5 else int(255 * (self.toast_timer / 0.5))
            toast = render_spaced(self.font_small_bold, ">> " + self.toast_text,
                                  ACCENT_HI, 1)
            toast.set_alpha(alpha)
            screen.blit(toast, (self.pad, y - 34))

    # ------------------------------------------------------------------ #
    def draw(self):
        self.draw_background()
        self.draw_header()
        self.draw_stash()
        self.draw_footer()

        if self.intro > 0:
            fade = pygame.Surface(self.screen.get_size())
            fade.fill((0, 0, 0))
            fade.set_alpha(int(255 * (self.intro ** 1.5)))
            self.screen.blit(fade, (0, 0))

        pygame.display.flip()

    # ------------------------------------------------------------------ #
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
        self.profile.save()


# --------------------------------------------------------------------------- #
#  Торговец: покупка и продажа за рубли
# --------------------------------------------------------------------------- #
class TraderScreen:
    """Скупщик: слева витрина (покупка), справа лут игрока (продажа)."""

    ROW_H = 48
    FILTERS = (
        ("Все", ()),
        ("Оружие", ("weapon", "mod", "mag")),
        ("Патроны", ("ammo",)),
        ("Снаряжение", ("armor", "helmet", "glasses", "mask", "rig", "backpack")),
        ("Медицина", ("med",)),
        ("Ценности", ("money", "valuable")),
        ("Прочее", ("junk",)),
    )

    def __init__(self):
        pygame.init()
        pygame.display.set_caption("ESCAPE FROM TARKOV 2D — ТОРГОВЛЯ")
        self.screen = pygame.display.set_mode(START_SIZE, pygame.RESIZABLE)
        self.clock = pygame.time.Clock()

        self.font_logo = load_font(26, bold=True)
        self.font_title = load_font(24, bold=True)
        self.font_med = load_font(18, bold=True)
        self.font_small = load_font(14)
        self.font_small_bold = load_font(14, bold=True)
        self.font_tiny = load_font(11)

        self.profile = inventory.Profile()
        self.profile.load(StashScreen.DEFAULTS, StashScreen.DEFAULT_EQUIPMENT)
        self.stock = sorted(
            (inventory.make_item(name) for name in inventory.ITEM_DB
             if name not in ("Рубли", inventory.BOSS_TROPHY)),
            key=lambda item: item["value"], reverse=True)
        self.column = 0
        self.scroll = [0, 0]
        self.rows = [[], []]
        self.index = None
        self.searching = False
        self.unavailable = {}

        self.running = True
        self.time = 0.0
        self.toast_text = ""
        self.toast_timer = 0.0

        self.glow = make_radial(256)
        self._build_layers()
        self._spawn_particles()
        self._layout()
        self._filter(0, "")

    # ------------------------------------------------------------------ #
    def _build_layers(self):
        size = self.screen.get_size()
        self.background = make_gradient(size)
        self.vignette = make_vignette(size)
        self.scanlines = make_scanlines(size)
        self.grain = make_grain()
        self.grain_offset = (0, 0)

    def _spawn_particles(self):
        w, h = self.screen.get_size()
        self.dust = [Dust(w, h) for _ in range(70)]
        self.fog = [FogBlob(w, h, self.glow) for _ in range(6)]

    def _toast(self, text, duration=2.0):
        self.toast_text = text
        self.toast_timer = duration

    def _layout(self):
        w, h = self.screen.get_size()
        self.pad = min(60, w // 32)
        self.top_h = 54
        width = w - 2 * self.pad
        self.search = pygame.Rect(self.pad, 112, min(340, width // 4), 34)
        self.clear = pygame.Rect(self.search.right - 32, 112, 32, 34)
        start = self.search.right + 10
        tab_width = (w - self.pad - start + 4) // len(self.FILTERS)
        self.tabs = [pygame.Rect(start + i * tab_width, 112, tab_width - 4, 34)
                     for i in range(len(self.FILTERS))]
        pw = (width - 16) // 2
        self.panels = [pygame.Rect(x, 160, pw, h - 310)
                       for x in (self.pad, w - self.pad - pw)]
        self.visible = (self.panels[0].h - 46) // self.ROW_H
        self.summary = pygame.Rect(self.pad, h - 138, width, 98)
        self.confirm = pygame.Rect(0, h - 112, 200, 46)
        self.confirm.right = self.summary.right - 16
        x = self.confirm.left - 330
        self.minus = pygame.Rect(x, h - 106, 34, 34)
        self.plus = self.minus.move(88, 0)
        self.maximum = pygame.Rect(x + 128, h - 106, 58, 34)
        self._clamp_scroll()

    def _clamp_scroll(self):
        for col in range(2):
            self.scroll[col] = max(0, min(self.scroll[col], len(self.rows[col]) - self.visible))
        if self.index is not None:
            first = self.scroll[self.column]
            if not first <= self.index < first + self.visible:
                self._select(self.column, None)

    def _refresh(self):
        categories = self.FILTERS[self.category][1]
        query = self.query.strip().casefold()
        self.rows = [[item for item in source
                      if (not categories or item["category"] in categories)
                      and query in item["name"].casefold()]
                     for source in (self.stock, self.profile.stash.items)]
        self._select(self.column, None)
        self._clamp_scroll()

    def _filter(self, category, query):
        self.category, self.query = category, query
        self.scroll = [0, 0]
        self._refresh()

    def _row_rect(self, col, i):
        panel = self.panels[col]
        return pygame.Rect(panel.x + 8, panel.y + 44 + (i - self.scroll[col]) * self.ROW_H,
                           panel.w - 16, self.ROW_H - 4)

    def _visible_indices(self, col):
        return range(self.scroll[col], min(len(self.rows[col]), self.scroll[col] + self.visible))

    def _select(self, col, index):
        self.column, self.index = col, index
        self.quantity = 1
        self.toast_timer = 0
        self.item = None if index is None else self.rows[col][index]
        self.error = self._error_for(1)

    def _error_for(self, quantity):
        if self.profile.load_failed:
            return "Не удалось прочитать сохранение"
        if self.item is None:
            return "Выберите предмет"
        return trading.prepare(self.profile, self.item, self.column == 0, quantity)[1]

    def _quantity(self, delta):
        if not self.item:
            return
        limit = self.item["count"] if self.column else inventory.MAX_STACK
        if delta is None:
            # Максимальная партия с учётом места и баланса.
            low, high = 1, limit
            while low < high:
                mid = (low + high + 1) // 2
                if self._error_for(mid):
                    high = mid - 1
                else:
                    low = mid
            self.quantity = low
        else:
            self.quantity = max(1, min(limit, self.quantity + delta))
        self.error = self._error_for(self.quantity)
        self.toast_timer = 0

    def _activate(self):
        if self.error or self.item is None:
            return
        buying = self.column == 0
        total = trading.unit_price(self.item, buying) * self.quantity
        error = trading.commit(self.profile, self.item, buying, self.quantity)
        if error:
            self._toast(error, 4)
            return
        action = "Куплено" if buying else "Продано"
        message = f"{action}  •  {self.item['name']} × {self.quantity}  •  {inventory.format_money(total)}"
        self.unavailable.clear()
        self._refresh()
        self._toast(message, 3)

    def _click(self, pos):
        self.searching = self.search.collidepoint(pos)
        if self.searching:
            if self.clear.collidepoint(pos):
                self._filter(self.category, "")
            return
        for i, tab in enumerate(self.tabs):
            if tab.collidepoint(pos):
                self._filter(i, self.query)
                return
        for col in range(2):
            for i in self._visible_indices(col):
                if self._row_rect(col, i).collidepoint(pos):
                    self._select(col, i)
                    return
        if self.confirm.collidepoint(pos):
            self._activate()
        elif self.minus.collidepoint(pos):
            self._quantity(-1)
        elif self.plus.collidepoint(pos):
            self._quantity(1)
        elif self.maximum.collidepoint(pos):
            self._quantity(None)

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode(
                (max(960, event.w), max(600, event.h)), pygame.RESIZABLE)
            self._build_layers()
            self._spawn_particles()
            self._layout()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._click(event.pos)
        elif event.type == pygame.MOUSEWHEEL:
            for col, panel in enumerate(self.panels):
                if panel.collidepoint(pygame.mouse.get_pos()):
                    self.scroll[col] -= event.y
                    self._clamp_scroll()
        elif event.type == pygame.TEXTINPUT and self.searching:
            self._filter(self.category, (self.query + event.text)[:40])
        elif event.type == pygame.KEYDOWN:
            key = event.key
            if self.searching:
                if key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.searching = False
                elif key == pygame.K_BACKSPACE:
                    self._filter(self.category, self.query[:-1])
                return
            if key == pygame.K_ESCAPE:
                self.running = False
            elif key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                col = int(key in (pygame.K_RIGHT, pygame.K_d))
                self._select(col, self.scroll[col] if self.rows[col] else None)
            elif key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
                col = self.column
                if self.rows[col]:
                    step = -1 if key in (pygame.K_UP, pygame.K_w) else 1
                    i = self.scroll[col] if self.index is None else self.index + step
                    i = max(0, min(len(self.rows[col]) - 1, i))
                    self.scroll[col] = max(i - self.visible + 1, min(i, self.scroll[col]))
                    self._select(col, i)
            elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self._quantity(-1)
            elif key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                self._quantity(1)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self._activate()

    def update(self, dt):
        self.time += dt
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
        w, h = self.screen.get_size()
        for d in self.dust:
            d.update(dt, w, h, self.time)
        self.grain_offset = (random.randrange(0, 192), random.randrange(0, 192))

    # ------------------------------------------------------------------ #
    def draw_background(self):
        screen = self.screen
        w, h = screen.get_size()
        screen.blit(self.background, (0, 0))
        for blob in self.fog:
            blob.draw(screen, self.time)
        dust_layer = pygame.Surface((w, h), pygame.SRCALPHA)
        for d in self.dust:
            pygame.draw.circle(dust_layer, (210, 205, 190, d.alpha),
                               (int(d.x), int(d.y)), d.size)
        screen.blit(dust_layer, (0, 0))
        ox, oy = self.grain_offset
        gw, gh = self.grain.get_size()
        for ty in range(-oy, h, gh):
            for tx in range(-ox, w, gw):
                screen.blit(self.grain, (tx, ty))
        screen.blit(self.scanlines, (0, 0))
        screen.blit(self.vignette, (0, 0))

    def draw_header(self):
        screen = self.screen
        w, _ = screen.get_size()
        cy = self.top_h // 2
        logo = render_spaced(self.font_logo, "ESCAPE FROM TARKOV", ACCENT_HI, 4)
        screen.blit(logo, (self.pad, cy - logo.get_height() // 2))
        tag_rect = pygame.Rect(self.pad + logo.get_width() + 14, cy - 12, 40, 24)
        pygame.draw.rect(screen, ACCENT, tag_rect, border_radius=2)
        tag = render_spaced(self.font_small_bold, "2D", (18, 18, 16), 1)
        screen.blit(tag, (tag_rect.centerx - tag.get_width() // 2,
                          tag_rect.centery - tag.get_height() // 2))
        back = render_spaced(self.font_tiny, "ESC — В МЕНЮ", TEXT_DIM, 1)
        screen.blit(back, (w - self.pad - back.get_width(), cy - back.get_height() // 2))
        pygame.draw.line(screen, LINE, (self.pad, self.top_h), (w - self.pad, self.top_h), 1)

    # ------------------------------------------------------------------ #
    def _draw_panel(self, rect, title, subtitle):
        screen = self.screen
        panel_s = pygame.Surface(rect.size, pygame.SRCALPHA)
        panel_s.fill((20, 20, 17, 165))
        screen.blit(panel_s, rect.topleft)
        pygame.draw.rect(screen, LINE, rect, 1)
        pygame.draw.rect(screen, ACCENT, (rect.x, rect.y, rect.w, 2))
        screen.blit(render_spaced(self.font_med, title, ACCENT_HI, 2),
                    (rect.x + 14, rect.y + 12))
        sub = self.font_tiny.render(subtitle, True, TEXT_DIM)
        screen.blit(sub, (rect.right - 14 - sub.get_width(), rect.y + 18))

    def _label(self, text, x, y, color=TEXT, font=None, align="midleft"):
        surface = (font or self.font_small).render(text, True, color)
        self.screen.blit(surface, surface.get_rect(**{align: (x, y)}))

    def _button(self, rect, text, active=False, enabled=True):
        hot = enabled and rect.collidepoint(pygame.mouse.get_pos())
        fill = ACCENT_HI if active else (51, 48, 39) if hot else PANEL
        pygame.draw.rect(self.screen, fill, rect)
        pygame.draw.rect(self.screen, ACCENT_HI if hot else LINE, rect, 1)
        color = BG_BOTTOM if active else TEXT if enabled else TEXT_FAINT
        self._label(text, *rect.center, color, self.font_small_bold, "center")

    def _draw_rows(self, col):
        panel = self.panels[col]
        rows = self.rows[col]
        title = "КУПИТЬ" if not col else "ПРОДАТЬ"
        subtitle = "Цена за шт." if not col else f"Выкуп {trading.SELL_PERCENT}% с учётом износа  •  за шт."
        self._draw_panel(panel, f"{title}   /   {len(rows)}", subtitle)
        for i in self._visible_indices(col):
            item = rows[i]
            rect = self._row_rect(col, i)
            selected = self.column == col and self.index == i
            hot = rect.collidepoint(pygame.mouse.get_pos())
            bg = (53, 48, 36) if selected else (38, 38, 33) if hot else (27, 27, 24)
            pygame.draw.rect(self.screen, bg, rect)
            pygame.draw.rect(self.screen, ACCENT_HI if selected else LINE, rect, 1)
            if selected:
                pygame.draw.rect(self.screen, ACCENT_HI, (rect.x, rect.y, 4, rect.h))
            name = item["name"]
            error = ""
            if not col:
                if name not in self.unavailable:
                    self.unavailable[name] = trading.prepare(self.profile, item, True, 1)[1]
                error = self.unavailable[name]
            icon = pygame.Rect(rect.x + 8, rect.y + 5, 40, 34)
            # Миниатюра показывает, сколько клеток займёт предмет.
            cell = min(14, icon.w // item["w"], icon.h // item["h"])
            left = icon.centerx - cell * item["w"] // 2
            top = icon.centery - cell * item["h"] // 2
            for row in range(item["h"]):
                for column in range(item["w"]):
                    tile = (left + column * cell, top + row * cell, cell - 1, cell - 1)
                    pygame.draw.rect(self.screen, item["color"], tile)
            count = f"  × {item['count']}" if item["count"] > 1 else ""
            self._label(name + count, rect.x + 60, rect.y + 14,
                        TEXT_DIM if error else TEXT, self.font_small_bold)
            meta = f"{item['w']} × {item['h']}"
            if "durability" in item:
                meta += f"    Прочность {item['durability']}/{item['max_durability']}"
            self._label(meta, rect.x + 60, rect.y + 31, TEXT_DIM, self.font_tiny)
            price = inventory.format_money(trading.unit_price(item, col == 0))
            self._label(price, rect.right - 12, rect.y + (14 if error else 22),
                        C_RED if error else ACCENT_HI, self.font_small_bold, "midright")
            if error:
                self._label(error, rect.right - 12, rect.y + 31, C_RED, self.font_tiny, "midright")
        if len(rows) > self.visible:
            track = pygame.Rect(panel.right - 6, panel.y + 44, 3, self.visible * self.ROW_H - 4)
            height = max(16, track.h * self.visible // len(rows))
            y = track.y + (track.h - height) * self.scroll[col] // (len(rows) - self.visible)
            pygame.draw.rect(self.screen, LINE, track)
            pygame.draw.rect(self.screen, ACCENT, (track.x, y, track.w, height))
        if not rows:
            self._label("Ничего не найдено" if self.query or self.category else "Схрон пуст",
                        *panel.center, TEXT_DIM, self.font_small, "center")

    def _draw_summary(self):
        r = self.summary
        pygame.draw.rect(self.screen, PANEL, r)
        pygame.draw.rect(self.screen, LINE, r, 1)
        x = r.x + 18
        item = self.item
        if item is None:
            prompt = self.error if self.profile.load_failed else "Выберите предмет для покупки или продажи"
            self._label(prompt, x, r.centery, C_RED if self.profile.load_failed else TEXT_DIM)
        else:
            price = trading.unit_price(item, self.column == 0)
            total = price * self.quantity
            action = "ПРОДАЖА" if self.column else "ПОКУПКА"
            self._label(action + "   /   " + item["name"], x, r.y + 22, ACCENT_HI, self.font_med)
            details = f"Размер {item['w']} × {item['h']}"
            if "durability" in item:
                details += f"    Класс {item['armor_class']}    Прочность {item['durability']}/{item['max_durability']}"
            elif item["name"] in inventory.RIG_DB:
                cols, rows = inventory.RIG_DB[item["name"]]
                details += f"    Внутри {cols} × {rows}"
            elif item["name"] in MEDS:
                med = MEDS[item["name"]]
                details = f"{med.description}  •  {med.duration:g} с"
            elif item["stackable"]:
                details += f"    В стопке до {inventory.MAX_STACK} шт."
            self._label(details, x, r.y + 49, TEXT)
            balance = self.profile.money + (total if self.column else -total)
            forecast = f"{inventory.format_money(price)} × {self.quantity}    •    Остаток {inventory.format_money(balance)}"
            self._label(self.error or forecast, x, r.y + 74, C_RED if self.error else TEXT_DIM)
            self._label(str(self.quantity), self.minus.right + 27, r.centery, TEXT, self.font_med, "center")
            self._label("ИТОГО", self.confirm.left - 16, r.y + 35, TEXT_DIM, self.font_tiny, "midright")
            self._label(inventory.format_money(total), self.confirm.left - 16, r.y + 59,
                        ACCENT_HI, self.font_med, "midright")
        self._button(self.minus, "−", enabled=self.quantity > 1)
        limit = item["count"] if item and self.column else inventory.MAX_STACK
        self._button(self.plus, "+", enabled=item is not None and self.quantity < limit)
        self._button(self.maximum, "Макс.", enabled=item is not None)
        self._button(self.confirm, "СОВЕРШИТЬ СДЕЛКУ", active=not self.error, enabled=not self.error)

    def draw(self):
        self.draw_background()
        self.draw_header()
        w, h = self.screen.get_size()
        self._label("ТОРГОВЕЦ", self.pad, 83, ACCENT_HI, self.font_title)
        self._label("БАЛАНС    " + inventory.format_money(self.profile.money),
                    w - self.pad, 83, ACCENT_HI, self.font_med, "midright")
        pygame.draw.rect(self.screen, PANEL, self.search)
        pygame.draw.rect(self.screen, ACCENT_HI if self.searching else LINE, self.search, 1)
        query = self.query + ("|" if self.searching else "")
        while query and self.font_small.size(query)[0] > self.search.w - 44:
            query = query[1:]
        self._label(query or "Поиск по названию", self.search.x + 10, self.search.centery,
                    TEXT if query else TEXT_DIM)
        if self.query:
            self._label("×", *self.clear.center, ACCENT_HI, self.font_med, "center")
        for i, tab in enumerate(self.tabs):
            self._button(tab, self.FILTERS[i][0], active=self.category == i)
        self._draw_rows(0)
        self._draw_rows(1)
        self._draw_summary()
        hint = "W/S — выбор     A/D — колонка     Колесо — прокрутка     −/+ — количество     Enter — совершить сделку"
        if self.searching:
            hint = "Введите название предмета. Enter или Esc — завершить ввод"
        if self.toast_timer > 0:
            self._label(self.toast_text, self.pad, h - 20, C_RED if self.item else C_GREEN,
                        self.font_small_bold)
        else:
            self._label(hint, self.pad, h - 20, TEXT_DIM)
        pygame.display.flip()

    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            for event in pygame.event.get():
                self.handle_event(event)
                if not self.running:
                    break
            self.update(dt)
            self.draw()


def main():
    while True:
        menu = MainMenu()
        action = menu.run()
        if action not in ("play", "stash", "character", "trader"):
            break

        if action == "stash":
            StashScreen().run()
            continue

        if action == "trader":
            TraderScreen().run()
            continue

        if action == "character":
            if CharacterSelect().run() == "quit":
                break
            continue
        selector = LocationSelect()
        location = selector.run()
        if location == "factory":
            if selector.role == PMC and menu.profile.hero_id is None:
                selection = CharacterSelect().run()
                if selection == "quit":
                    break
                if selection is None:
                    continue
            from game import FactoryRaid
            FactoryRaid(role=selector.role, side=selector.side).run()

    pygame.quit()


if __name__ == "__main__":
    main()
