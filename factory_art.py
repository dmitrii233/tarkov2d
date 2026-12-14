"""Процедурные материалы, освещение и спрайты для Завода."""

from functools import lru_cache
import math
import random

import pygame

from characters import ASSETS


def concrete(size, props):
    rng = random.Random(1337)
    # Карта целиком непрозрачна. Окно Cocoa может иметь альфа-канал,
    # который при смешивании разметки сделал бы бетон прозрачным.
    floor = pygame.Surface(size, depth=32, masks=(0xFF0000, 0x00FF00, 0x0000FF, 0))
    texture = pygame.image.load(ASSETS / "foundry_concrete.jpg").convert(floor)
    side = texture.get_width()
    tiles = [
        pygame.transform.flip(texture, flip_x, flip_y)
        for flip_y in (False, True)
        for flip_x in (False, True)
    ]
    for y in range(0, size[1], side):
        for x in range(0, size[0], side):
            floor.blit(tiles[2 * (y // side % 2) + x // side % 2], (x, y))

    for y in range(20, size[1], 134):
        pygame.draw.line(floor, (58, 59, 54), (0, y), (size[0], y))
        for x in range((y // 134 % 2) * 116, size[0], 232):
            pygame.draw.line(floor, (64, 65, 59), (x, y), (x, y + 134))
            if rng.random() < 0.48:
                points = [(x, y)]
                for _ in range(rng.randint(3, 8)):
                    points.append(
                        (points[-1][0] + rng.randint(-5, 10), points[-1][1] + rng.randint(2, 9))
                    )
                pygame.draw.lines(floor, (58, 58, 53), False, points)

    # Масляные следы вокруг оснований станков.
    for prop in props:
        if prop["kind"] != "machine":
            continue
        r = prop["rect"]
        stain = pygame.Surface((r.w + 54, r.h + 48), pygame.SRCALPHA)
        for _ in range(38):
            x = rng.randrange(12, stain.get_width() - 26)
            y = rng.randrange(12, stain.get_height() - 21)
            pygame.draw.ellipse(
                stain,
                (38, 35, 28, rng.randint(24, 65)),
                (x, y, rng.randint(8, 34), rng.randint(5, 18)),
            )
        floor.blit(stain, (r.x - 27, r.y - 24))

    return floor


def draw_floor_details(surface, level, rooms, tile):
    stencil = pygame.font.SysFont("arial", 22, bold=True)
    for index, (x, y, w, h, name) in enumerate(rooms, 1):
        r = pygame.Rect(x * tile, y * tile, w * tile, h * tile)
        # Сливные решётки и маркировка секций врезаны в покрытие.
        drain = pygame.Rect(r.left + 9, r.top + 18, 11, min(152, r.h - 32))
        pygame.draw.rect(surface, (51, 55, 52), drain)
        for yy in range(drain.top + 2, drain.bottom - 1, 5):
            pygame.draw.line(surface, (118, 116, 103), (drain.left + 1, yy), (drain.right - 2, yy))
        label = stencil.render(f"{index:02}   {name}", True, (205, 192, 152))
        label.set_alpha(139)
        surface.blit(label, (r.left + 26, r.top + 10))
        if level == "ground":
            grime = random.Random(x * 7907 + y)
            # Мелкий бой кирпича и железная стружка скапливаются у стен.
            for _ in range(max(w, h) * 4):
                px = r.left + grime.randrange(4, r.w - 4)
                py = r.top + grime.randrange(5, 35)
                if grime.random() < 0.45:
                    px, py = r.right - grime.randrange(5, 36), r.top + grime.randrange(5, r.h - 6)
                length = grime.randint(2, 10)
                pygame.draw.polygon(
                    surface,
                    grime.choice(((78, 67, 54), (125, 112, 88), (95, 77, 61))),
                    ((px, py), (px + length, py - 2), (px + length // 2, py + 3)),
                )
            # Косые полосы света от переплётов верхних окон.
            light = pygame.Surface(r.size, pygame.SRCALPHA)
            for band in range(42, r.h - 70, 243):
                for wx in range(14 + band // 5, r.w - 54, 241):
                    for col in range(3):
                        for row in range(2):
                            xx, yy = wx + col * 27 + row * 24, band + row * 44
                            pygame.draw.polygon(
                                light,
                                (246, 219, 168, grime.randint(38, 70)),
                                ((xx, yy), (xx + 23, yy), (xx + 45, yy + 40), (xx + 22, yy + 40)),
                            )
            if name == "ЛИТЕЙНЫЙ ЗАЛ":
                # Тени поперечных ферм и диагональных раскосов на бетоне.
                for yy in range(85, r.h, 295):
                    for offset in (0, 22):
                        pygame.draw.line(
                            light, (20, 18, 15, 49), (0, yy + offset), (r.w, yy + offset + 65), 4
                        )
                    for xx in range(0, r.w, 54):
                        v = yy + round(xx * 65 / r.w)
                        pygame.draw.line(light, (20, 18, 15, 40), (xx, v), (xx + 53, v + 25), 3)
            soft = pygame.transform.smoothscale(light, (r.w // 3, r.h // 3))
            surface.blit(pygame.transform.smoothscale(soft, r.size), r)
            # Проезд погрузчиков и диагональная штриховка у границы оборудования.
            lane = r.bottom - 2 * tile
            for xx in range(r.left + 16, r.right - 24, 54):
                pygame.draw.line(surface, (150, 134, 86), (xx, lane), (xx + 34, lane), 3)
            for xx in range(r.left + 26, min(r.centerx, r.left + 180), 11):
                pygame.draw.line(surface, (141, 121, 77), (xx, lane + 11), (xx + 6, lane + 4), 3)
        if level == "tunnel":
            for offset in (8, 16):
                yy = r.bottom - offset
                pygame.draw.line(surface, (74, 81, 75), (r.left + 10, yy), (r.right - 10, yy), 5)
                pygame.draw.line(
                    surface, (140, 137, 112), (r.left + 10, yy - 2), (r.right - 10, yy - 2)
                )


def draw_service_channels(surface, props):
    # Утопленные в пол трубопроводы соединяют парные резервуары.
    tanks = sorted((p["rect"] for p in props if p["kind"] == "tank"), key=lambda r: (r.y, r.x))
    for left, right in zip(tanks, tanks[1:]):
        if left.y != right.y or right.left - left.right > 180:
            continue
        y = left.centery
        channel = pygame.Rect(left.centerx, y - 11, right.centerx - left.centerx, 22)
        pygame.draw.rect(surface, (49, 54, 51), channel)
        for dy in (-5, 5):
            pygame.draw.line(
                surface, (90, 96, 89), (left.centerx, y + dy), (right.centerx, y + dy), 6
            )
            pygame.draw.line(
                surface, (165, 158, 131), (left.centerx, y + dy - 2), (right.centerx, y + dy - 2)
            )
        for x in range(left.right + 2, right.left - 1, 6):
            pygame.draw.line(surface, (75, 80, 75), (x, y - 10), (x, y + 10), 3)
            pygame.draw.line(surface, (132, 135, 119), (x + 1, y - 10), (x + 1, y + 10))
    for prop in props:
        if prop["kind"] not in ("tank", "machine", "conveyor"):
            continue
        foot = prop["rect"]
        y = foot.bottom + 5
        for x in range(foot.left, foot.right - 5, 13):
            pygame.draw.line(surface, (149, 127, 78), (x, y + 4), (x + 5, y - 1), 3)


def draw_grating(surface, lower_view, deck):
    surface.blit(lower_view, deck, deck)
    surface.set_clip(deck)
    for x in range(deck.left - deck.h, deck.right, 12):
        pygame.draw.line(surface, (92, 98, 92), (x, deck.top), (x + deck.h, deck.bottom), 2)
    for x in range(deck.left, deck.right + deck.h, 12):
        pygame.draw.line(surface, (71, 78, 74), (x, deck.top), (x - deck.h, deck.bottom), 2)
    pygame.draw.rect(surface, (124, 119, 96), deck, 3)
    surface.set_clip(None)


def draw_stairs(surface, rect, destination):
    pygame.draw.rect(surface, (38, 43, 43), rect)
    for y in range(rect.top + 3, rect.bottom - 2, 5):
        pygame.draw.line(surface, (152, 155, 141), (rect.left + 3, y), (rect.right - 3, y), 2)
    for x in (rect.left + 1, rect.right - 2):
        pygame.draw.line(surface, (190, 158, 83), (x, rect.top), (x, rect.bottom - 1), 3)
    plate = pygame.Rect(rect.right + 2, rect.top + 3, 24, 16)
    pygame.draw.rect(surface, (47, 71, 73), plate)
    number = destination.split(" / ")[0]
    glyph = pygame.font.SysFont("arial", 11, bold=True).render(number, True, (177, 220, 214))
    surface.blit(glyph, glyph.get_rect(center=plate.center))


def draw_wall_trim(surface, edges, level, tile, structure):
    elevated = level in ("mezzanine", "gantry")
    for a, b in edges:
        x, y = a
        horizontal = y == b[1]
        if not elevated:
            solid_ahead = structure[y // tile][x // tile]
            outward = 1 if solid_ahead else -1
            # Рифлёная стальная облицовка занимает только толщину стены.
            band = (
                pygame.Rect(x, y if outward > 0 else y - 18, tile, 18)
                if horizontal
                else pygame.Rect(x if outward > 0 else x - 18, y, 18, tile)
            )
            pygame.draw.rect(surface, (68, 66, 53), band)
            for d in range(2, tile, 6):
                start = (x + d, y + outward * 3) if horizontal else (x + outward * 3, y + d)
                end = (start[0], y + outward * 16) if horizontal else (x + outward * 16, start[1])
                pygame.draw.line(surface, (92, 81, 64), start, end, 2)
        pygame.draw.line(surface, (62, 61, 53), a, b, 5)
        pygame.draw.line(surface, (159, 133, 80) if elevated else (113, 116, 105), a, b, 2)
        pygame.draw.rect(surface, (65, 69, 65), (x - 2, y - 2, 5, 5))
        surface.set_at((x, y), (173, 170, 147))
        segment = (x if horizontal else y) // tile
        if segment % 5 == 2:
            dx, dy = (1, 0) if horizontal else (0, 1)
            start = (x + 5 * dx, y + 5 * dy)
            end = (x + 25 * dx, y + 25 * dy)
            pygame.draw.line(surface, (65, 68, 63), start, end, 6)
            pygame.draw.line(surface, (194, 170, 111), start, end, 3)


EQUIPMENT_ART = {"machine", "forklift", "tank", "drums"}


@lru_cache(maxsize=32)
def equipment_sprite(kind, size):
    source = pygame.image.load(ASSETS / (kind + ".png")).convert_alpha()
    sprite = pygame.transform.smoothscale(source, size)
    shadow = sprite.copy()
    shadow.fill((22, 20, 19, 130), special_flags=pygame.BLEND_RGBA_MULT)
    return sprite, shadow


def draw_container(surface, r):
    pygame.draw.rect(surface, (38, 54, 51), r)
    rng = random.Random(r.x * 19 + r.y)
    for x in range(r.x + 3, r.right - 3, 9):
        pygame.draw.rect(surface, (65, 82, 72), (x, r.y + 4, 5, r.h - 8))
        pygame.draw.line(surface, (99, 109, 89), (x, r.y + 4), (x, r.bottom - 5))
        for _ in range(4):
            y = rng.randrange(r.y + 4, r.bottom - 6)
            pygame.draw.line(surface, (110, 78, 55), (x, y), (x + 1, y + rng.randrange(2, 6)))
    for y in (r.y + 2, r.bottom - 4):
        pygame.draw.line(surface, (116, 112, 87), (r.x + 2, y), (r.right - 3, y), 2)
    sign = pygame.font.SysFont("arial", 12, bold=True).render("ЦМ  /  08", True, (181, 174, 137))
    surface.blit(sign, (r.x + 9, r.y + 8))


def draw_equipment(surface, kind, r):
    sprite, shadow = equipment_sprite(kind, r.size)
    surface.blit(shadow, r.move(5, 7))
    surface.blit(sprite, r)


def build_lightmap(size, lamps, walls, props, glow):
    darkness = pygame.Surface(size, pygame.SRCALPHA)
    darkness.fill((14, 18, 23, 141))
    for lx, ly, radius in lamps:
        bounds = pygame.Rect(lx - radius, ly - radius, radius * 2, radius * 2)
        light = pygame.transform.smoothscale(glow, bounds.size)

        def shadow(a, b, extension):
            points = [a, b]
            for x, y in (b, a):
                points.append((x + (x - lx) * extension, y + (y - ly) * extension))
            pygame.draw.polygon(
                light, (0, 0, 0, 0), [(x - bounds.x, y - bounds.y) for x, y in points]
            )

        for a, b in walls:
            if bounds.clipline(a, b):
                shadow(a, b, radius * 2)
        for prop in props:
            r = prop["rect"]
            if not bounds.colliderect(r):
                continue
            # У невысокого оборудования тень заканчивается на полу.
            reach = 0.45 if prop["kind"] in ("shelf", "pillar") else 0.21
            if lx < r.left:
                shadow(r.topright, r.bottomright, reach)
            elif lx > r.right:
                shadow(r.topleft, r.bottomleft, reach)
            if ly < r.top:
                shadow(r.bottomleft, r.bottomright, reach)
            elif ly > r.bottom:
                shadow(r.topleft, r.topright, reach)
        soft = pygame.transform.smoothscale(light, (radius // 2, radius // 2))
        light = pygame.transform.smoothscale(soft, bounds.size)
        darkness.blit(light, bounds, special_flags=pygame.BLEND_RGBA_SUB)
    return darkness


COAT_COLORS = {
    "bear": (1.12, 1.17, .59),
    "usec": (.58, 1.07, 1.47),
    "rust": (1.46, 0.86, 0.64),
    "slate": (0.74, 1.01, 1.24),
    "ochre": (1.38, 1.14, 0.72),
    "pine": (0.78, 1.08, 0.86),
    "ash": (1.15, 1.13, 1.09),
}


@lru_cache(maxsize=3)
def actor_sheet(name):
    return pygame.image.load(ASSETS / name).convert_alpha()


class ActorSprites:
    """Готовые позы. Разворот влево отражает кадр вокруг центра персонажа."""

    def __init__(self, *, coat, armed=True, headwear="cap", pack=False, scarf=False):
        walk = actor_sheet("factory_walk.png")
        idle = actor_sheet("factory_idle.png")
        # Порядок базовых ракурсов: восток, юго-восток, юг, север, северо-восток.
        walk_rows = (0, 1, 2, 3, 4) if armed else (5, 6, 7, 8, 8)
        idle_cols = (0, 3, 4, 2, 1)
        base = []
        for view, row in enumerate(walk_rows):
            poses = [idle.subsurface((idle_cols[view] * 80, int(not armed) * 80, 80, 80))]
            poses.extend(walk.subsurface((phase * 80, row * 80, 80, 80)) for phase in range(4))
            dressed = []
            for pose in poses:
                pose = pose.copy()
                if coat in COAT_COLORS:
                    gains = COAT_COLORS[coat]
                    for y in range(21, 44):
                        for x in range(18, 60):
                            r, g, b, a = pose.get_at((x, y))
                            if a > 24 and r - g < 24 and g - b >= 2:
                                value = 0.30 * r + 0.59 * g + 0.11 * b
                                pose.set_at(
                                    (x, y), (*[min(255, round(value * k)) for k in gains], a)
                                )
                # Голова зарегистрирована по центру кадра; оружие может выступать над ней.
                crown = next(
                    (
                        y
                        for y in range(6, 25)
                        if sum(pose.get_at((x, y)).a > 160 for x in range(37, 44)) >= 4
                    ),
                    14,
                )
                if pack and view in (0, 3, 4):
                    px = 30 if view == 0 else 37
                    pygame.draw.rect(
                        pose, (62, 62, 45), (px - 4, crown + 10, 9, 11), border_radius=3
                    )
                    pygame.draw.line(
                        pose, (116, 106, 77), (px - 2, crown + 11), (px - 2, crown + 18)
                    )
                if headwear == "helmet":
                    pygame.draw.ellipse(pose, (54, 63, 56), (35, crown - 1, 11, 9))
                    pygame.draw.arc(pose, (127, 131, 107), (35, crown - 1, 11, 8), 0.7, 2.7, 2)
                elif headwear == "fur":
                    pygame.draw.ellipse(pose, (92, 83, 70), (34, crown - 2, 12, 9))
                    for xx in (35, 43):
                        pygame.draw.rect(
                            pose, (115, 105, 88), (xx, crown + 4, 3, 5), border_radius=1
                        )
                elif headwear == "goggles" and view in (0, 1, 2):
                    pygame.draw.line(pose, (35, 38, 34), (38, crown + 5), (45, crown + 5), 2)
                    pose.set_at((43, crown + 5), (140, 158, 144))
                if scarf:
                    pygame.draw.line(pose, (142, 83, 49), (37, crown + 10), (43, crown + 9), 2)
                dressed.append(pose)
            base.append(dressed)
        self.poses = []
        for direction, view in enumerate((0, 1, 2, 1, 0, 4, 3, 4)):
            self.poses.append(
                [pygame.transform.flip(p, True, False) for p in base[view]]
                if direction in (3, 4, 5)
                else base[view]
            )
        # В исходных ракурсах линия таза смещена до 10 пикселей от центра.
        # Совмещаем её у верхней и нижней частей даже при боковом шаге.
        self.hips = []
        for poses in self.poses:
            anchors = []
            for frame in poses:
                pixels = [x for y in range(38, 42) for x in range(80)
                          if frame.get_at((x, y)).a > 100]
                anchors.append(round(sum(pixels) / len(pixels)) if pixels else 40)
            self.hips.append(anchors)
        body = actor_sheet("factory_actors.png").subsurface((384, 0, 128, 128))
        self.fallen = pygame.transform.smoothscale(body, (64, 64))
        if coat != "rust":
            self.fallen.fill((176, 200, 178), special_flags=pygame.BLEND_RGB_MULT)
        self.shadow = pygame.Surface((33, 9), pygame.SRCALPHA)
        pygame.draw.ellipse(self.shadow, (13, 12, 10, 95), self.shadow.get_rect())

    def draw(self, screen, entity, center):
        if not entity.alive:
            screen.blit(self.fallen, self.fallen.get_rect(center=center))
            return
        direction = entity.facing
        motion = entity.motion
        phase = 1 + int(motion.phase * 4) if entity.walking else 0
        image = self.poses[direction][phase]
        leg_direction = motion.leg_direction if phase else direction
        legs = self.poses[leg_direction][phase]
        # Ноги следуют перемещению, плечи остаются развёрнуты по взгляду.
        # Опорная ступня сохраняет высоту даже во время приседания.
        lift = math.sin(motion.phase * math.tau) ** 2 if phase else 0
        rise = round(lift * min(2, motion.speed / 100))
        drop = round(10 * motion.stance) - rise
        sway = round(math.cos(motion.phase * math.tau) * 1.2) if phase else 0
        x, y = round(center[0]), round(center[1])
        screen.blit(self.shadow, self.shadow.get_rect(center=(x, y + 24)))
        lower = legs.subsurface((0, 39, 80, 27))
        upper = image.subsurface((0, 0, 80, 41))
        if drop:
            lower = pygame.transform.smoothscale(lower, (80, 27 - drop))
        if getattr(entity, "hit_flash", 0) > 0:
            upper, lower = upper.copy(), lower.copy()
            for part in (upper, lower):
                part.fill((65, 49, 39), special_flags=pygame.BLEND_RGB_ADD)
        screen.blit(lower, (x - self.hips[leg_direction][phase], y - 1 + drop))
        screen.blit(upper, (x - self.hips[direction][phase] + sway, y - 40 + drop))
