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
            "trading": "ПОДКЛЮЧЕНИЕ К БАРАХОЛКЕ...",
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

        self.card_rects = []
        cw, ch, gap = 380, 74, 10
        start_y = self.top_h + 96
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
            for i, rect in enumerate(self.card_rects):
                if rect.collidepoint(event.pos):
                    self.selected = i
                    self._select_location()
                    break
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_TAB:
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
        sub = render_spaced(self.font_tiny, "ПЕРВЫЙ РЕЙД • СЕКТОР ТАРКОВ", TEXT_FAINT, 2)
        screen.blit(sub, (self.pad, self.top_h + 66))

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
                players = self.font_tiny.render("ИГРОКОВ: 1-4", True, TEXT_FAINT)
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

    DEFAULTS = [
        "АК-74Н", "Аптечка", "Бинт", "Бинт", "Патроны 5.45x39",
        "Доллары", "Ключ от офиса", "Магазин 5.45",
        "Броня 6Б13", "Шлем 6Б47", "Рюкзак «Беркут»", "ПП-19 «Витязь»",
        "Разгрузка «Смерч»", "Очки «Тактика»", "Маска «Альфа»",
    ]
    DEFAULT_EQUIPMENT = {"weapon": "АК-74Н", "armor": "Броня 6Б13",
                         "rig": "Разгрузка «Смерч»"}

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
                item = inventory.make_item(self.equipment[key])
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
            if old:
                if key == "rig" and not self.profile.clear_rig():
                    self._toast("НЕТ МЕСТА В СХРОНЕ")
                    return
                if self.grid.add(old) is None:
                    self._toast("НЕТ МЕСТА В СХРОНЕ")
                    return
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
            if key == "rig" and not self.profile.clear_rig():
                self._toast("НЕТ МЕСТА В СХРОНЕ")
                return
            if not inventory.drop_centered(target, item, pos):
                if key == "rig":
                    self.profile.set_rig(item["name"])
                self._toast("НЕТ МЕСТА")
                return
            if key != "rig":
                self.equipment[key] = None
            self.profile.save()
            self._toast("СНЯТО: " + item["name"])
            return

        # ---- перенос между сетками ----------------------------------
        if inventory.drop_in(grids, source[1], item, self.drag_off, pos):
            self.profile.save()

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

        total = f"{self.grid.total_value():,} ₽".replace(",", " ")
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
            price = f"{item['value']:,} ₽".replace(",", " ")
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
                inventory.draw_item(screen, inventory.make_item(name),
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
                             "ЛКМ — ПЕРЕТАЩИТЬ    S — СОРТИРОВАТЬ    ESC — В МЕНЮ",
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

    SELL_RATE = 0.55
    ROW_H = 52
    VISIBLE = 7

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
        self.font_mono = pygame.font.SysFont("consolas", 14, bold=True)

        self.profile = inventory.Profile()
        self.profile.load()
        self.stock = sorted(
            (name for name in inventory.ITEM_DB if name != "Рубли"),
            key=lambda n: inventory.ITEM_DB[n][3], reverse=True)

        self.column = 0          # 0 — покупка, 1 — продажа
        self.buy_index = 0
        self.sell_index = 0
        self.scroll_buy = 0
        self.scroll_sell = 0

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

    def _layout(self):
        w, h = self.screen.get_size()
        self.pad = 40
        self.top_h = 66
        self.bottom_h = 46
        top = self.top_h + 112
        pw = 560
        self.buy_rect = pygame.Rect(self.pad, top, pw, 452)
        self.sell_rect = pygame.Rect(w - self.pad - pw, top, pw, 452)
        self.balance_rect = pygame.Rect(w - self.pad - 300, self.top_h + 34, 300, 50)

    # ------------------------------------------------------------------ #
    def _buy_rows(self):
        return [(name, int(inventory.ITEM_DB[name][3])) for name in self.stock]

    def _sell_rows(self):
        rows = []
        for item in self.profile.stash.items:
            unit = max(1, int(item.get("value", 0) * self.SELL_RATE))
            rows.append((item, unit * item.get("count", 1)))
        return rows

    def _row_rect(self, panel, index, scroll):
        return pygame.Rect(panel.x + 8, panel.y + 46 + (index - scroll) * self.ROW_H,
                           panel.w - 16, self.ROW_H - 6)

    def _index_at(self, panel, pos, scroll, count):
        if not panel.collidepoint(pos):
            return None
        rel = pos[1] - (panel.y + 46)
        if rel < 0:
            return None
        index = scroll + rel // self.ROW_H
        return index if 0 <= index < count else None

    def _clamp(self, index, count):
        return max(0, min(count - 1, index)) if count else 0

    def _scroll_for(self, index, scroll):
        if index < scroll:
            scroll = index
        elif index >= scroll + self.VISIBLE:
            scroll = index - self.VISIBLE + 1
        return max(0, scroll)

    # ------------------------------------------------------------------ #
    def _buy(self):
        rows = self._buy_rows()
        if not rows:
            return
        name, price = rows[self.buy_index]
        if self.profile.money < price:
            self._toast("НЕДОСТАТОЧНО РУБЛЕЙ")
            return
        if self.profile.stash.add(name) is None:
            self._toast("НЕТ МЕСТА В СХРОНЕ")
            return
        self.profile.money -= price
        self.profile.save()
        self._toast("КУПЛЕНО: " + name)

    def _sell(self):
        rows = self._sell_rows()
        if not rows:
            self._toast("НЕЧЕГО ПРОДАВАТЬ")
            return
        self.sell_index = self._clamp(self.sell_index, len(rows))
        item, price = rows[self.sell_index]
        name = item["name"]
        self.profile.stash.remove(item)
        self.profile.money += price
        self.profile.save()
        self._toast(f"ПРОДАНО: {name} за {inventory.format_money(price)}")
        self.sell_index = self._clamp(self.sell_index, len(self._sell_rows()))
        self.scroll_sell = self._scroll_for(self.sell_index, self.scroll_sell)

    def _activate(self):
        if self.column == 0:
            self._buy()
        else:
            self._sell()

    # ------------------------------------------------------------------ #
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
            buy_rows = self._buy_rows()
            sell_rows = self._sell_rows()
            index = self._index_at(self.buy_rect, event.pos, self.scroll_buy, len(buy_rows))
            if index is not None:
                self.column = 0
                self.buy_index = index
                self._buy()
                return
            index = self._index_at(self.sell_rect, event.pos, self.scroll_sell, len(sell_rows))
            if index is not None:
                self.column = 1
                self.sell_index = index
                self._sell()
        elif event.type == pygame.MOUSEWHEEL:
            if self.buy_rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_buy = max(0, min(len(self._buy_rows()) - self.VISIBLE,
                                             self.scroll_buy - event.y))
            elif self.sell_rect.collidepoint(pygame.mouse.get_pos()):
                self.scroll_sell = max(0, min(len(self._sell_rows()) - self.VISIBLE,
                                              self.scroll_sell - event.y))
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.running = False
            elif event.key in (pygame.K_LEFT, pygame.K_a):
                self.column = 0
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self.column = 1
            elif event.key in (pygame.K_UP, pygame.K_w):
                if self.column == 0:
                    self.buy_index = self._clamp(self.buy_index - 1, len(self._buy_rows()))
                    self.scroll_buy = self._scroll_for(self.buy_index, self.scroll_buy)
                else:
                    self.sell_index = self._clamp(self.sell_index - 1, len(self._sell_rows()))
                    self.scroll_sell = self._scroll_for(self.sell_index, self.scroll_sell)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                if self.column == 0:
                    self.buy_index = self._clamp(self.buy_index + 1, len(self._buy_rows()))
                    self.scroll_buy = self._scroll_for(self.buy_index, self.scroll_buy)
                else:
                    self.sell_index = self._clamp(self.sell_index + 1, len(self._sell_rows()))
                    self.scroll_sell = self._scroll_for(self.sell_index, self.scroll_sell)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._activate()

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
        sub = self.font_tiny.render(subtitle, True, TEXT_FAINT)
        screen.blit(sub, (rect.right - 14 - sub.get_width(), rect.y + 18))

    def _draw_rows(self, panel, rows, index, scroll, mode):
        screen = self.screen
        mouse = pygame.mouse.get_pos()
        active = (self.column == (0 if mode == "buy" else 1))
        for i in range(scroll, min(len(rows), scroll + self.VISIBLE)):
            rect = self._row_rect(panel, i, scroll)
            selected = active and i == index
            hot = rect.collidepoint(mouse)
            bg = (46, 44, 35) if selected else ((32, 32, 28) if hot else (24, 24, 21))
            pygame.draw.rect(screen, bg, rect)
            pygame.draw.rect(screen, ACCENT_HI if selected else LINE, rect, 1)

            if mode == "buy":
                name, price = rows[i]
                item = inventory.make_item(name)
            else:
                item, price = rows[i]
                name = item["name"]

            icon = pygame.Rect(rect.x + 6, rect.y + 5, 36, 36)
            inventory.draw_item(screen, item, icon, self.font_tiny)
            screen.blit(self.font_small.render(name, True, TEXT), (rect.x + 52, rect.y + 6))
            meta = self.font_tiny.render(
                f"{item['w']}x{item['h']}    {inventory.format_money(price)}", True, C_DIM)
            screen.blit(meta, (rect.x + 52, rect.y + 26))
            if mode == "sell" and item.get("count", 1) > 1:
                cnt = self.font_tiny.render(f"x{item['count']}", True, C_ACCENT)
                screen.blit(cnt, (rect.right - 10 - cnt.get_width(), rect.y + 6))

        if len(rows) > self.VISIBLE:
            track = pygame.Rect(panel.right - 6, panel.y + 46, 3, self.VISIBLE * self.ROW_H)
            pygame.draw.rect(screen, (30, 30, 27), track)
            frac = self.VISIBLE / len(rows)
            knob = pygame.Rect(track.x, track.y + int(track.h * scroll / len(rows)),
                               track.w, max(16, int(track.h * frac)))
            pygame.draw.rect(screen, ACCENT, knob)

        if not rows:
            screen.blit(self.font_small.render("Пусто", True, C_FAINT),
                        (panel.x + 14, panel.y + 50))

    def draw(self):
        self.draw_background()
        self.draw_header()
        screen = self.screen

        title = render_spaced(self.font_title, "ТОРГОВЕЦ", ACCENT_HI, 3)
        screen.blit(title, (self.pad, self.top_h + 28))
        sub = render_spaced(self.font_tiny, "СКУПЩИК • БАРАХОЛКА ТАРКОВА", TEXT_FAINT, 2)
        screen.blit(sub, (self.pad, self.top_h + 62))

        # баланс
        r = self.balance_rect
        panel_s = pygame.Surface(r.size, pygame.SRCALPHA)
        panel_s.fill((22, 22, 19, 170))
        screen.blit(panel_s, r.topleft)
        pygame.draw.rect(screen, LINE, r, 1)
        pygame.draw.rect(screen, ACCENT, (r.x, r.y, 3, r.h))
        screen.blit(self.font_tiny.render("РУБЛИ", True, C_FAINT), (r.x + 14, r.y + 8))
        screen.blit(self.font_mono.render(inventory.format_money(self.profile.money),
                                          True, ACCENT_HI), (r.x + 14, r.y + 24))

        self._draw_panel(self.buy_rect, "КУПИТЬ",
                         f"ЛКМ / ENTER — ПОКУПКА")
        self._draw_panel(self.sell_rect, "ПРОДАТЬ",
                         f"ВЫКУП {int(self.SELL_RATE * 100)}% СТОИМОСТИ")
        self._draw_rows(self.buy_rect, self._buy_rows(),
                        self.buy_index, self.scroll_buy, "buy")
        self._draw_rows(self.sell_rect, self._sell_rows(),
                        self.sell_index, self.scroll_sell, "sell")

        # футер
        w, h = screen.get_size()
        y = h - self.bottom_h
        pygame.draw.line(screen, LINE, (self.pad, y), (w - self.pad, y), 1)
        cy = y + self.bottom_h // 2
        hint = render_spaced(
            self.font_tiny,
            "W/S — ВЫБОР    A/D — КОЛОНКА    КОЛЕСО — ПРОКРУТКА    ENTER — СДЕЛКА    ESC — В МЕНЮ",
            TEXT_FAINT, 1)
        screen.blit(hint, (w - self.pad - hint.get_width(), cy - hint.get_height() // 2))

        if self.toast_timer > 0 and self.toast_text:
            alpha = 255 if self.toast_timer > 0.5 else int(255 * (self.toast_timer / 0.5))
            toast = render_spaced(self.font_small_bold, ">> " + self.toast_text, ACCENT_HI, 1)
            toast.set_alpha(alpha)
            screen.blit(toast, (self.pad, y - 34))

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
            self._layout()
            self.update(dt)
            self.draw()
        self.profile.save()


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

        if action == "character" or menu.profile.hero_id is None:
            selection = CharacterSelect().run()
            if selection == "quit":
                break
            if action == "character" or selection is None:
                continue
        selector = LocationSelect()
        location = selector.run()
        if location == "factory":
            from game import FactoryRaid
            FactoryRaid().run()

    pygame.quit()


if __name__ == "__main__":
    main()
