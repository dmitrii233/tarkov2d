"""Встреча с боссом и эвакуация на временном профиле."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import game
import inventory
import trading


class BossTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(inventory, "STASH_PATH", str(Path(directory.name) / "profile.json")))
        self.raid = game.FactoryRaid()
        self.boss = self.raid.boss
        self.p = self.raid.player
        self.p.x, self.p.y = self.boss.x - 48, self.boss.y
        self.raid.update_camera()
        self.raid.intro = 0

    def test_floor_and_phases(self):
        r, b = self.raid, self.boss
        self.assertEqual(r.scavs.count(b), 1)
        r.update_scav(b, .016)
        self.assertTrue(b.windup)
        r.draw()
        for _ in range(50):
            r.update_scav(b, .016)
        self.assertEqual(self.p.health, 62)
        b.hp = 140
        r._activate_floor("tunnel")
        self.assertNotIn(b, r.scavs)
        r._activate_floor("ground")
        self.assertEqual(r.scavs.count(b), 1)
        self.assertEqual(b.hp, 140)
        self.assertTrue(b.furious)

    def test_shotgun_and_phase_threshold(self):
        r, b = self.raid, self.boss
        self.assertEqual(b.hp, 600)
        self.p.x = b.x - 160
        r.update_camera()
        r.update_scav(b, .016)
        self.assertTrue(b.shotgun)
        r.draw()
        for _ in range(45):
            r.update_scav(b, .016)
        self.assertEqual(len(r.tracers), 5)
        self.assertEqual(self.p.health, 74)
        self.assertGreater(b.shot_cooldown, 0)
        r.draw()
        b.hp = 301
        self.assertFalse(b.furious)
        b.hp = 300
        self.assertTrue(b.furious)

    def test_switch_to_hammer_and_cancel(self):
        r, b = self.raid, self.boss
        self.p.x = b.x - 160
        r.update_scav(b, .016)
        self.assertTrue(b.shotgun)
        with patch.object(r.fog, "clear", return_value=False):
            r.update_scav(b, .016)
        self.assertFalse(b.shotgun)
        r.update_scav(b, .016)
        self.assertTrue(b.shotgun)
        self.p.x = b.x - 48
        for _ in range(3):
            r.update_scav(b, .016)
        self.assertFalse(b.shotgun)
        self.assertTrue(b.windup)
        self.assertFalse(r.tracers)

    def test_trophy(self):
        r, b = self.raid, self.boss
        self.p.weapon = "test"
        self.p.mag = 1
        b.hp = 1
        with patch.object(r, "raycast", return_value=((b.x, b.y), b, False)):
            r.player_shoot()
        self.assertFalse(b.alive)
        self.assertTrue(r.trophy_nearby())
        r.player_interact()
        self.assertFalse(r.trophy_nearby())
        r.player_interact()
        r.draw()
        r.end_raid("extracted")
        saved = inventory.Profile()
        saved.load()
        item, = saved.stash.items
        self.assertEqual(item["name"], inventory.BOSS_TROPHY)
        self.assertTrue(trading.commit(saved, item, True, 1))
        self.assertEqual(trading.commit(saved, item, False, 1), "")
        self.assertEqual(saved.money, saved.START_MONEY + 55000)

    def test_full_stash(self):
        r = self.raid
        r.profile.stash = inventory.Grid(1, 1)
        r.profile.stash.add("Бинт")
        self.boss.alive = False
        r.player_interact()
        r.end_raid("extracted")
        saved = inventory.Profile()
        saved.load()
        self.assertEqual(saved.money, saved.START_MONEY + 55000)
        self.assertEqual(saved.stash.items[0]["name"], "Бинт")
