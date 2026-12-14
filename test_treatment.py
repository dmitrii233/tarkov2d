"""Лечение и перенос медикаментов в рейд на временных профилях."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import game
import inventory
import main
import treatment


class TreatmentTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(inventory, "STASH_PATH", str(Path(directory.name) / "stash.json")))
        self.profile = inventory.Profile()
        self.p = game.Player(0, 0)
        self.state = self.p.condition

    def tick(self, dt):
        return self.state.tick(self.p, dt, lambda item: treatment.consume(
            self.profile, [self.p.inventory, self.p.pockets], item))

    def apply(self, name):
        item = self.p.inventory.add(name)
        self.assertFalse(self.state.begin(self.p, item))
        self.tick(treatment.MEDS[name].duration)
        self.assertNotIn(item, self.p.inventory.items)

    def test_health_and_bleeding(self):
        self.p.health = 70
        self.state.injure(3, .18)
        self.assertEqual(self.state.bleeding, 1)
        self.tick(10)
        self.assertAlmostEqual(self.p.health, 65.5)
        self.apply("Аптечка")
        self.assertEqual(self.p.health, 100)
        self.assertEqual(self.state.bleeding, 1)
        self.apply("Бинт")
        self.assertFalse(self.state.bleeding)

    def test_worsening_injury(self):
        self.state.injure(3, .12)
        bandage = self.p.inventory.add("Бинт")
        self.state.begin(self.p, bandage)
        self.state.injure(6, .02)
        self.tick(2)
        self.assertIn(bandage, self.p.inventory.items)
        self.assertTrue(self.state.begin(self.p, bandage))
        self.apply("Жгут")
        self.assertFalse(self.state.bleeding)

    def test_fracture_and_temporary_effect(self):
        self.state.injure(5, .25)
        self.assertTrue(self.state.limp)
        self.apply("Морфин")
        self.assertFalse(self.state.limp)
        self.assertTrue(self.state.fracture)
        self.tick(75)
        self.assertTrue(self.state.limp)
        self.apply("Шина")
        self.assertFalse(self.state.fracture)

    def test_pain(self):
        self.state.injure(4, .4)
        self.assertLess(self.state.speed_factor, 1)
        self.apply("Обезболивающее")
        self.assertEqual(self.state.speed_factor, 1)
        self.tick(46)
        self.assertTrue(self.state.hurting)
        self.tick(45)
        self.assertFalse(self.state.hurting)

    def test_cancel_and_lethal_bleed(self):
        kit = self.p.inventory.add("Аптечка")
        self.assertTrue(self.state.begin(self.p, kit))
        self.p.health = 1
        self.state.begin(self.p, kit)
        self.tick(1)
        self.state.cancel()
        self.assertEqual(self.p.health, 1)
        self.state.bleeding = 2
        self.state.begin(self.p, kit)
        self.tick(3)
        self.assertFalse(self.p.alive)
        self.assertIn(kit, self.p.inventory.items)

    def test_mixed_stack_and_failed_save(self):
        self.profile.pockets.add("Бинт")
        treatment.pack(self.profile, self.p)
        item = self.p.pockets.add("Бинт")
        self.assertEqual(treatment.loot_count(item), 1)
        self.state.bleeding = 1
        self.state.begin(self.p, item)
        self.tick(2)
        self.assertEqual(treatment.loot_count(item), 0)
        self.state.bleeding = 1
        self.state.begin(self.p, item)
        with patch.object(self.profile, "save", return_value=False):
            self.tick(2)
        self.assertEqual(self.state.bleeding, 1)
        self.assertEqual(item["count"], 1)
        self.assertEqual(self.profile.pockets.item_count(), 1)

    def test_stash_to_raid_to_extraction(self):
        self.profile.stash.add("Бинт")["count"] = 3
        self.profile.save()
        stash = main.StashScreen()
        item = stash.grid.items[0]
        for _ in range(2):
            stash.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3,
                                                  pos=stash.grid.item_rect(item).center))
        raid = game.FactoryRaid()
        self.assertEqual(raid.player.pockets.item_count(), 2)
        raid.player.condition.bleeding = 1
        raid.show_inventory = True
        med = raid.player.pockets.items[0]
        pos = raid.player.pockets.item_rect(med).center
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=pos))
        raid.events()
        self.assertIs(raid.player.condition.pending, med)
        raid.player.condition.tick(raid.player, 2, raid._consume)
        raid.end_raid("extracted")
        saved = inventory.Profile()
        saved.load()
        self.assertEqual(saved.pockets.item_count(), 1)
        self.assertEqual(saved.stash.item_count(), 1)
        self.assertEqual(raid.loot_count, 0)


if __name__ == "__main__":
    unittest.main()
