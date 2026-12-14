"""Тагилла. Состояние босса хранится с этажом до окончания рейда."""
from collections import deque
import math

import pygame

from characters import ASSETS
from movement import Motion
from factions import SCAV

Vec = pygame.Vector2


class Tagilla:
    side = SCAV
    name = "ТАГИЛЛА"
    r = 14
    max_hp = 600
    shot_range = 325

    def __init__(self, tile):
        self.tile = tile
        self.route = [Vec(x + .5, y + .5) * tile
                      for x, y in ((37, 18), (37, 25), (30, 25), (30, 18))]
        self.x, self.y = self.route[0]
        self.wp = 1
        self.motion = Motion()
        self.walking = False
        self.angle = self.draw_angle = math.pi / 2
        self.facing = 2
        self.hp = self.max_hp
        self.alive = True
        self.looted = False
        self.hit_flash = self.windup = self.rest = self.memory = 0.0
        self.last_pos = None
        self.path = deque()
        self.goal = None
        self.duration = .7
        self.shot_delay = self.shot_cooldown = self.flash = 0.0
        self.shot_point = None

    @property
    def furious(self):
        return self.hp <= self.max_hp / 2

    def next_point(self, grid, goal):
        """Маршрут между свободными клетками в обход станков."""
        start = int(self.x // self.tile), int(self.y // self.tile)
        dest = int(goal.x // self.tile), int(goal.y // self.tile)
        if self.goal != dest or not self.path:
            self.goal = dest
            self.path.clear()
            queue = deque([start])
            prev = {start: None}
            while queue and dest not in prev:
                x, y = queue.popleft()
                for cell in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
                    i, j = cell
                    if (0 <= j < len(grid) and 0 <= i < len(grid[j])
                            and not grid[j][i] and cell not in prev):
                        prev[cell] = (x, y)
                        queue.append(cell)
            if dest in prev:
                cell = dest
                while cell != start:
                    self.path.appendleft((Vec(cell) + Vec(.5, .5)) * self.tile)
                    cell = prev[cell]
        while self.path and self.path[0].distance_to((self.x, self.y)) < 5:
            self.path.popleft()
        return self.path[0] if self.path else goal

    @property
    def shotgun(self):
        return self.shot_delay > 0 or self.flash > 0

    def _shot(self, raid, pos, delta):
        # Веер линий — один игровой удар с общим пределом урона.
        direction = Vec(math.cos(self.angle), math.sin(self.angle))
        for offset in (-10, -5, 0, 5, 10):
            ray = direction.rotate(offset)
            distance = raid.fog.reach(self.x, self.y, ray.x, ray.y, self.shot_range)
            raid.tracers.append({"a": tuple(pos), "b": tuple(pos + ray * distance),
                                 "t": .085, "color": (255, 188, 103)})
        raid.flashes.append({"x": self.x, "y": self.y, "r": 160, "t": .09})
        raid.sounds.emit(raid.player, self, raid.fog, raid.time, "echo")
        self.flash = .22
        self.rest = .65
        self.shot_cooldown = 2.1 if self.furious else 2.8
        if delta.dot(direction) > 0 and abs(delta.angle_to(direction)) <= 10:
            raid.damage_player(32 if self.furious else 26, "Корпус")

    def update(self, raid, dt):
        p = raid.player
        self.hit_flash = max(0, self.hit_flash - dt)
        self.shot_cooldown = max(0, self.shot_cooldown - dt)
        self.flash = max(0, self.flash - dt)
        self.rest = max(0, self.rest - dt)
        self.memory = max(0, self.memory - dt)
        pos = Vec(self.x, self.y)
        delta = Vec(p.x, p.y) - pos
        dist = delta.length()
        clear = raid.hostile(self) and raid.fog.clear(p, self.x, self.y)
        heard = raid.hostile(self) and p.motion.step and dist < (45 if p.quiet else 310 if p.sprinting else 145)
        if (clear and dist < (270 if p.crouch else 410)) or heard or self.hit_flash > 0:
            self.last_pos = Vec(p.x, p.y)
            self.memory = 3.0

        velocity = Vec()
        if self.shot_delay:
            if not clear or dist > self.shot_range or dist < 76:
                self.shot_delay = 0
                self.shot_point = None
            else:
                self.shot_delay = max(0, self.shot_delay - dt)
                target = self.shot_point - pos
                self.angle = math.atan2(target.y, target.x)
                if not self.shot_delay:
                    self._shot(raid, pos, delta)
                    self.shot_point = None
        elif self.windup:
            self.windup = max(0, self.windup - dt)
            if not self.windup:
                self.rest = .85 if self.furious else 1.25
                raid.sounds.emit(p, self, raid.fog, raid.time, "echo")
                if clear and dist <= 76 and p.alive:
                    raid.damage_player(48 if self.furious else 38, "Корпус")
        elif self.rest <= .5:
            if clear and dist < 60 and not self.rest:
                self.angle = math.atan2(delta.y, delta.x)
                self.duration = .52 if self.furious else .72
                self.windup = self.duration
                raid.sounds.emit(p, self, raid.fog, raid.time, "echo")
            elif (self.memory and clear and 100 <= dist <= self.shot_range
                  and not self.rest and not self.shot_cooldown):
                self.shot_point = Vec(p.x, p.y)
                self.angle = math.atan2(delta.y, delta.x)
                self.shot_delay = .48 if self.furious else .68
            else:
                goal = self.last_pos if self.memory else self.route[self.wp]
                if pos.distance_to(goal) < 12:
                    if not self.memory:
                        self.wp = (self.wp + 1) % len(self.route)
                else:
                    target = self.next_point(raid.map.grid, goal) - pos
                    speed = (196 if self.furious else 163) if self.memory else 52
                    if target:
                        velocity = target.normalize() * min(speed, math.sqrt(2400 * target.length()))
                        self.angle = math.atan2(velocity.y, velocity.x)
        self.motion.advance(self, velocity, dt, raid.collides)
        if self.motion.step:
            raid.sounds.emit(p, self, raid.fog, raid.time)


class TagillaArt:
    def __init__(self):
        source = pygame.image.load(ASSETS / "tagilla.png").convert()
        self.portrait = pygame.transform.smoothscale(source.subsurface((220, 0, 610, 610)), (60, 60))
        self.mask = pygame.transform.smoothscale(source.subsurface((370, 32, 305, 400)), (17, 22))
        self.chest = pygame.transform.smoothscale(source.subsurface((230, 407, 454, 442)), (26, 25))
        self.patch = pygame.transform.smoothscale(source.subsurface((167, 435, 169, 170)), (9, 9))
        self.shadow = pygame.Surface((54, 14), pygame.SRCALPHA)
        pygame.draw.ellipse(self.shadow, (8, 6, 4, 130), self.shadow.get_rect())

    def draw(self, screen, boss, center):
        x, y = map(round, center)
        dark, iron, leather = (29, 25, 23), (102, 100, 95), (132, 48, 32)
        skin = (216, 150, 120) if boss.hit_flash else (157, 110, 86)
        screen.blit(self.shadow, (x - 27, y + 18))
        if not boss.alive:
            pygame.draw.ellipse(screen, dark, (x-27, y+9, 54, 17))
            pygame.draw.ellipse(screen, skin, (x-23, y+9, 23, 12))
            screen.blit(pygame.transform.rotate(self.mask, 80), (x-30, y+4))
            if not boss.looted:
                pygame.draw.circle(screen, (239, 187, 91), (x, y-4), 5, 2)
            return
        if boss.windup:
            progress = 1 - boss.windup / boss.duration
            pygame.draw.circle(screen, (184, 85, 55), (x, y), 76, 1)
            pygame.draw.arc(screen, (255, 184, 96), (x-76, y-76, 152, 152),
                            0, progress * math.tau, 4)
        stride = math.sin(math.tau * boss.motion.phase) if boss.walking else 0
        axis = Vec(1, 0).rotate(45 * boss.motion.leg_direction)
        body = Vec(x, y - round(2 * abs(stride)))
        for side in (-1, 1):
            hip = body + (side * 6, 0)
            foot = Vec(x + side * 8, y + 23) + axis * (stride * 10 * side)
            knee = hip.lerp(foot, .55) + (side * 2, -max(0, side * stride) * 4)
            for w, color in ((12, dark), (8, (61, 59, 48))):
                pygame.draw.lines(screen, color, False, [hip, knee, foot], w)
            pygame.draw.circle(screen, (38, 37, 35), knee, 5)
            pygame.draw.ellipse(screen, dark, (foot.x-6, foot.y-3, 13, 7))
        x, y = map(round, body)
        facing = 1 if math.cos(boss.draw_angle) >= 0 else -1
        back = math.sin(boss.draw_angle) < -.45
        pygame.draw.ellipse(screen, dark, (x-19, y-27, 38, 32))
        pygame.draw.ellipse(screen, skin, (x-18, y-26, 36, 30))
        pygame.draw.rect(screen, dark, (x-13, y-4, 26, 8))
        for side in (-1, 1):
            pygame.draw.line(screen, (50, 48, 40), (x+side*10, y-24), (x+side*6, y-5), 5)
        pygame.draw.rect(screen, (66, 63, 49), (x-9, y-18, 19, 16), border_radius=3)
        for i in (-6, 0, 6):
            pygame.draw.rect(screen, (38, 37, 30), (x+i-2, y-14, 5, 10), 1)
        if not back:
            screen.blit(self.chest, (x-13, y-24))
        lift = 1 - boss.windup / boss.duration if boss.windup else 0
        swing = max(0, (boss.rest - (.85 if boss.furious else 1.25) + .27) / .27)
        handle = body + (facing * (4 + 9 * swing), -6 - 10 * lift + 6 * swing)
        direction = Vec(facing * .8, -.55).rotate(facing * (-62 * lift + 49 * swing))
        if boss.shotgun:
            direction = Vec(math.cos(boss.draw_angle), math.sin(boss.draw_angle))
            handle = body + (0, -10) + direction * (4 if boss.flash else 10)
        for side in (-1, 1):
            shoulder = body + (side * 15, -19)
            elbow = body + (side * 20, -6 - 7 * lift)
            hand = handle + direction * (side * facing * 10)
            for color, width in ((dark, 10), (skin, 8)):
                pygame.draw.lines(screen, color, False, [shoulder, elbow, hand], width)
            screen.blit(self.patch, (shoulder.x - 4, shoulder.y - 3))
            pygame.draw.circle(screen, leather, hand, 5)
        if boss.shotgun:
            tip = handle + direction * 29
            pygame.draw.line(screen, dark, handle - direction * 21, tip, 7)
            pygame.draw.line(screen, iron, handle - direction * 5, tip, 3)
            pygame.draw.line(screen, (133, 77, 41), handle - direction * 19, handle - direction * 8, 6)
            pygame.draw.circle(screen, leather, handle + direction * 10, 4)
            if boss.flash > .14:
                pygame.draw.circle(screen, (255, 200, 105), tip, 6)
                pygame.draw.circle(screen, (255, 246, 208), tip, 3)
        else:
            head = handle + direction * 30
            pygame.draw.line(screen, dark, handle-direction*24, head, 5)
            pygame.draw.line(screen, (166, 64, 38), handle-direction*23, head, 3)
            normal = direction.rotate(90) * 10
            pygame.draw.line(screen, dark, head-normal, head+normal, 12)
            pygame.draw.line(screen, iron, head-normal, head+normal, 7)
        hx = x + round(4 * math.cos(boss.draw_angle))
        pygame.draw.ellipse(screen, dark, (hx-10, y-40, 20, 24))
        if not back:
            screen.blit(self.mask, (hx-8, y-39))
        else:
            pygame.draw.ellipse(screen, (63, 59, 55), (hx-8, y-39, 16, 20))
            pygame.draw.line(screen, iron, (hx-8, y-31), (hx+8, y-31), 2)
