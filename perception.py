"""Обзор и пространственные звуки рейда."""
from array import array
import math
import random

import pygame


class Fog:
    # Маска хранится с шагом в четыре пикселя, отдельно для каждого этажа.
    SCALE = 4
    RANGE = 490
    NEAR = 74
    HALF_ANGLE = math.radians(69)

    def __init__(self, grid, tile):
        self.grid = grid
        self.tile = tile
        self.size = len(grid[0]) * tile, len(grid) * tile
        self.memory = pygame.Surface(tuple(v // self.SCALE for v in self.size))
        self.memory.fill((19, 21, 23))
        self.light = self.memory.copy()
        self.last = None

    def reach(self, x, y, dx, dy, limit):
        """Идём по границам клеток до первого препятствия."""
        tile = self.tile
        i, j = int(x // tile), int(y // tile)
        sx, sy = 1 if dx > 0 else -1, 1 if dy > 0 else -1
        ax = tile / abs(dx) if dx else math.inf
        ay = tile / abs(dy) if dy else math.inf
        tx = ((i + (sx > 0)) * tile - x) / dx if dx else math.inf
        ty = ((j + (sy > 0)) * tile - y) / dy if dy else math.inf
        while min(tx, ty) < limit:
            if tx < ty:
                distance = tx
                tx += ax
                i += sx
            else:
                distance = ty
                ty += ay
                j += sy
            if not (0 <= j < len(self.grid) and 0 <= i < len(self.grid[0])) or self.grid[j][i] == 1:
                return distance
        return limit

    def clear(self, player, x, y):
        dx, dy = x - player.x, y - player.y
        d = math.hypot(dx, dy)
        return not d or self.reach(player.x, player.y, dx / d, dy / d, d) >= d

    def visible(self, player, x, y):
        dx, dy = x - player.x, y - player.y
        d = math.hypot(dx, dy)
        angle = math.remainder(math.atan2(dy, dx) - player.draw_angle, math.tau)
        return (d <= self.NEAR or (d <= self.RANGE and abs(angle) <= self.HALF_ANGLE)) and self.clear(player, x, y)

    def update(self, player):
        key = player.x, player.y, player.draw_angle
        if key == self.last:
            return
        self.last = key
        points = []
        for degree in range(-180, 180):
            offset = math.radians(degree)
            theta = player.draw_angle + offset
            dx, dy = math.cos(theta), math.sin(theta)
            limit = self.RANGE if abs(offset) <= self.HALF_ANGLE else self.NEAR
            d = min(limit, self.reach(player.x, player.y, dx, dy, limit) + 6)
            points.append((round((player.x + d * dx) / self.SCALE),
                           round((player.y + d * dy) / self.SCALE)))
        pygame.draw.polygon(self.memory, (98, 104, 115), points)
        self.light.blit(self.memory, (0, 0))
        pygame.draw.polygon(self.light, (255, 255, 255), points)

    def draw(self, screen, offset):
        view = screen.get_rect().move(-offset[0], -offset[1])
        view = view.clip(pygame.Rect((0, 0), self.size))
        scale = self.SCALE
        area = pygame.Rect(view.x // scale, view.y // scale, view.w // scale + 2, view.h // scale + 2)
        area = area.clip(self.light.get_rect())
        mask = pygame.transform.smoothscale(self.light.subsurface(area), (area.w * scale, area.h * scale))
        screen.blit(mask, (area.x * scale + offset[0], area.y * scale + offset[1]),
                    special_flags=pygame.BLEND_RGB_MULT)


class Sounds:
    def __init__(self):
        self.cues = {}
        self.samples = {}
        mixer = pygame.mixer.get_init()
        if not mixer or mixer[1] != -16:
            return
        rate, _, channels = mixer
        rng = random.Random(527)
        for kind, pitch, duration in (("step", 105, .14), ("echo", 62, .28)):
            samples = array("h")
            noise = 0
            for i in range(int(rate * duration)):
                t = i / rate
                noise = noise * .75 + rng.uniform(-.25, .25)
                wave = math.sin(math.tau * pitch * t * (1 - t)) * .42
                level = min(1, t * 500) * math.exp(-6 * t / duration)
                value = int(17500 * (wave + noise) * level)
                samples.extend([value] * channels)
            self.samples[kind] = pygame.mixer.Sound(buffer=samples)

    def emit(self, player, source, fog, now, kind="step"):
        dx, dy = source.x - player.x, source.y - player.y
        distance = math.hypot(dx, dy)
        radius = 680 if kind == "echo" else 315
        if distance > radius:
            return
        gain = 1 - distance / radius
        if source is player:
            gain = .07 if player.quiet else .16 if player.crouch else .52 if player.sprinting else .3
        else:
            if not fog.clear(player, source.x, source.y):
                gain *= .46
            if gain < .08:
                return
            if not fog.visible(player, source.x, source.y):
                sector = round(math.atan2(dy, dx) * 4 / math.pi) % 8
                self.cues[sector, kind] = now, gain
        if kind in self.samples:
            channel = pygame.mixer.find_channel()
            if channel:
                pan = dx / max(1, distance)
                channel.set_volume(gain * (1 - max(0, pan)), gain * (1 + min(0, pan)))
                channel.play(self.samples[kind])

    def draw(self, screen, center, now, font):
        for key, (start, gain) in list(self.cues.items()):
            sector, kind = key
            age = (now - start) / (.85 if kind == "echo" else .64)
            if age >= 1:
                del self.cues[key]
                continue
            angle = sector * math.pi / 4
            x, y = center
            radius = 76 + int(14 * age)
            loud = kind == "echo"
            tint = (250, 137, 85) if loud else (241, 214, 155)
            alpha = int((1 - age) * (150 + 105 * gain))
            layer = pygame.Surface((256, 256), pygame.SRCALPHA)
            for r in (radius, radius + 6):
                points = [(128 + r * math.cos(angle + i / 30),
                           128 + r * math.sin(angle + i / 30)) for i in range(-8, 9)]
                pygame.draw.lines(layer, tint, False, points, 2)
            label = font.render("ГРОХОТ" if loud else "ШАГИ", True, tint, (22, 21, 18))
            layer.blit(label, label.get_rect(center=(128 + 108 * math.cos(angle), 128 + 108 * math.sin(angle))))
            layer.set_alpha(alpha)
            screen.blit(layer, (x - 128, y - 128))
