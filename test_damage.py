"""Проверки входящего урона без запуска окна и чтения профиля."""
import unittest
from unittest.mock import patch

import game
import inventory


def make_raid():
    raid = game.FactoryRaid.__new__(game.FactoryRaid)
    raid.player = game.Player(0, 0)
    raid.armor = raid.helmet = None
    raid.state = "play"
    raid.toasts = []
    raid.particles = []
    raid.shake = 0
    return raid


class DamageTests(unittest.TestCase):
    def setUp(self):
        self.raid = make_raid()
        self.p = self.raid.player

    def test_only_matching_protection_wears(self):
        r = self.raid
        r.armor = inventory.make_item("Броня 6Б13")
        r.helmet = inventory.make_item("Шлем 6Б47")
        r.damage_player(20, "Корпус")
        self.assertEqual(self.p.health, 87)
        self.assertEqual(r.helmet["durability"], 30)
        self.assertEqual(r.armor["durability"], 34)
        r.damage_player(20, "Голова")
        self.assertEqual(self.p.health, 64)
        self.assertEqual(r.armor["durability"], 34)
        self.assertLess(r.helmet["durability"], 30)

    def test_worn_gear_breaks(self):
        r = self.raid
        r.armor = inventory.make_item("Броня 6Б13")
        r.armor["durability"] = 2
        r.damage_player(20, "Корпус")
        self.assertGreater(100 - self.p.health, 13)
        self.assertIsNone(r.armor)
        hp = self.p.health
        r.damage_player(20, "Корпус")
        self.assertEqual(self.p.health, hp - 20)

    def test_interruption_and_recovery(self):
        p = self.p
        p.health = 90
        p.sprinting = True
        item = p.pockets.add("Аптечка")
        p.condition.begin(p, item)
        with patch("game.random.random", return_value=.99):
            self.raid.damage_player(20, "Корпус")
        self.assertIsNone(p.condition.pending)
        self.assertEqual(p.pockets.item_count(), 1)
        self.assertFalse(p.sprinting)
        self.assertLess(p.stamina, 100)
        self.assertLess(p.condition.speed_factor, 1)
        p.condition.tick(p, .6, None)
        self.assertEqual(p.condition.speed_factor, 1)

    def test_injury_depends_on_zone(self):
        c = self.p.condition
        c.injure(20, .32, "Рука")
        self.assertFalse(c.fracture)
        c.injure(20, .32, "Нога")
        self.assertTrue(c.fracture)

    def test_lethal_damage_ends_raid_once(self):
        self.p.health = 5
        self.raid.damage_player(38, "Корпус")
        self.assertEqual(self.p.health, 0)
        self.assertEqual(self.raid.state, "dead")
        self.raid.damage_player(15, "Нога")
        self.assertEqual(self.p.condition.recent_hit, "Корпус  −38 HP")
