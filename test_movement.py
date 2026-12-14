"""Автопроверки передвижения, обзора и звуков без игрового сохранения."""
import math
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame

from game import Player, FactoryRaid, Scav
from perception import Fog, Sounds


def open_floor(x, y, radius):
    return False


def walk(player, frames, direction=(1, 0), hz=60, sprint=False, crouch=False, **options):
    for _ in range(frames):
        player.motion.drive(player, direction, sprint, crouch, 1 / hz, open_floor, **options)


class MovementTests(unittest.TestCase):
    def test_acceleration_and_stop(self):
        p = Player(0, 0)
        walk(p, 1)
        self.assertTrue(0 < p.motion.speed < 150)
        walk(p, 30)
        x = p.x
        walk(p, 1, (-1, 0))
        self.assertGreater(p.x, x)
        walk(p, 30, (0, 0))
        self.assertFalse(p.walking)
        self.assertFalse(p.motion.velocity)

    def test_rates_and_load(self):
        distances = []
        for hz in (30, 60, 144):
            p = Player(0, 0)
            walk(p, hz, hz=hz)
            distances.append(p.x)
        self.assertLess(max(distances) - min(distances), .1)
        p = Player(0, 0)
        walk(p, 60, load=1)
        self.assertLess(p.x, distances[0])

    def test_quiet_overrides_sprint(self):
        p = Player(0, 0)
        walk(p, 60, sprint=True, quiet=True)
        self.assertTrue(p.quiet and p.walking)
        self.assertFalse(p.sprinting)
        self.assertEqual(p.stamina, 100)
        self.assertAlmostEqual(p.motion.speed, 64)
        walk(p, 1, crouch=True, quiet=True)
        self.assertTrue(0 < p.motion.stance < 1)
        walk(p, 30, crouch=True, quiet=True)
        self.assertLess(p.motion.speed, 64)

    def test_exhaustion(self):
        p = Player(0, 0)
        walk(p, 270, sprint=True)
        self.assertFalse(p.sprinting)
        self.assertTrue(p.motion.exhausted)
        walk(p, 180, (0, 0))
        self.assertFalse(p.motion.exhausted)

    def test_wall_slide_and_stopped_steps(self):
        p = Player(0, 0)
        def wall(x, y, radius):
            return x + radius > 50
        for _ in range(25):
            p.motion.drive(p, (1, 1), True, False, .05, wall)
        self.assertAlmostEqual(p.x, 39, delta=.03)
        self.assertGreater(p.y, 60)
        for _ in range(10):
            p.motion.drive(p, (1, 0), True, False, .05, wall)
        self.assertFalse(p.motion.step or p.walking or p.sprinting)


class PerceptionTests(unittest.TestCase):
    def setUp(self):
        self.grid = [[0] * 20 for _ in range(10)]
        self.fog = Fog(self.grid, 32)
        self.p = Player(160, 144)

    def test_visibility_and_memory(self):
        self.grid[4][9] = 1
        self.assertFalse(self.fog.visible(self.p, 330, 144))
        self.assertTrue(self.fog.visible(self.p, 260, 144))
        self.assertFalse(self.fog.visible(self.p, 50, 144))
        self.fog.update(self.p)
        self.p.draw_angle = math.pi
        self.fog.update(self.p)
        self.assertGreater(self.fog.light.get_at((65, 36))[0], self.fog.light.get_at((90, 36))[0])
        self.assertTrue(self.fog.visible(self.p, 50, 144))

    def test_cue_without_audio(self):
        with patch('pygame.mixer.get_init', return_value=None):
            sound = Sounds()
        sound.emit(self.p, SimpleNamespace(x=260, y=144), self.fog, 0)
        self.assertFalse(sound.cues)
        sound.emit(self.p, SimpleNamespace(x=50, y=144), self.fog, 0)
        self.assertIn((4, "step"), sound.cues)
        sound.draw(pygame.Surface((300, 300)), (150, 150), 1, None)
        self.assertFalse(sound.cues)

    def test_quiet_patrol(self):
        raid = FactoryRaid.__new__(FactoryRaid)
        raid.player, raid.fog = self.p, self.fog
        raid.map = SimpleNamespace(grid=self.grid)
        npc = Scav(320, 144, [], "NPC", None)
        npc.angle = 0
        self.p.motion.step = True
        self.p.quiet = True
        raid.update_scav(npc, .016)
        self.assertFalse(npc.listen)
        self.p.quiet = False
        raid.update_scav(npc, .016)
        self.assertGreater(npc.listen, 0)


if __name__ == "__main__":
    unittest.main()
