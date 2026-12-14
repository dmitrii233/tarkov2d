"""Проверки торговли без графического окна и записи в игровой профиль."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame

import game
import inventory
import main
import trading


class TradingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "stash.json"
        self.enterContext(patch.object(inventory, "STASH_PATH", str(self.path)))
        self.profile = inventory.Profile()

    def reload(self):
        saved = inventory.Profile()
        saved.load()
        return saved

    def test_partial_sale_then_purchase(self):
        item = self.profile.stash.add("Бинт")
        item["count"] = 5
        self.assertEqual(trading.commit(self.profile, item, False, 2), "")
        self.assertEqual(self.reload().stash.item_count(), 3)
        self.assertEqual(self.reload().money, 350990)
        self.assertTrue(trading.commit(self.profile, item, False, 1))  # устаревший выбор
        self.assertEqual(trading.commit(self.profile, item, True, 3), "")
        self.assertEqual(self.reload().money, 348290)
        self.assertEqual(self.reload().stash.item_count(), 6)

    def test_purchase_atomic_in_full_stash(self):
        self.profile.stash = inventory.Grid(1, 1)
        item = self.profile.stash.add("Бинт")
        item["count"] = 98
        self.assertEqual(trading.commit(self.profile, item, True, 2), trading.NO_SPACE)
        self.assertEqual(item["count"], 98)
        self.assertEqual(self.profile.money, 350000)
        self.assertEqual(trading.commit(self.profile, item, True, 1), "")
        self.assertEqual(self.reload().stash.item_count(), 99)

    def test_no_money_or_invalid_quantity(self):
        item = self.profile.stash.add("Бинт")
        self.profile.money = 899
        self.assertEqual(trading.commit(self.profile, item, True, 1), trading.NO_MONEY)
        for quantity in (0, -1, 2):
            self.assertTrue(trading.commit(self.profile, item, False, quantity))
        self.assertFalse(self.path.exists())

    def test_save_failure(self):
        item = self.profile.stash.add("Бинт")
        self.profile.save()
        original = self.path.read_bytes()
        with patch("inventory.os.replace", side_effect=OSError):
            for buying in (True, False):
                self.assertIn("отменена", trading.commit(self.profile, item, buying, 1))
                self.assertEqual(self.profile.money, 350000)
                self.assertEqual(self.profile.stash.item_count(), 1)
        self.assertEqual(self.path.read_bytes(), original)

    def test_corrupt_file_is_preserved(self):
        self.path.write_text("{")
        self.assertFalse(self.reload().save())
        self.assertEqual(self.path.read_text(), "{")

    def test_legacy_money_and_empty_profile(self):
        self.path.write_text('{"items":[{"name":"Рубли","count":2}],"money":50,"equipment":{}}')
        p = self.reload()
        self.assertEqual(p.money, 2050)
        p.save()
        p.load(main.StashScreen.DEFAULTS, main.StashScreen.DEFAULT_EQUIPMENT)
        self.assertEqual(p.money, 2050)
        self.assertFalse(p.stash.items)
        self.assertFalse(any(p.equipment.values()))

    def test_raid_money_and_wear(self):
        raid = game.FactoryRaid.__new__(game.FactoryRaid)
        raid.profile = self.profile
        raid.state = "play"
        raid.player = SimpleNamespace(inventory=inventory.Grid(1, 1), rig=None,
                                      pockets=inventory.Grid(2, 1))
        raid.player.pockets.add("Рубли")["count"] = 3
        raid.profile.equipment["armor"] = "Броня 6Б13"
        raid.armor = raid.profile.equipped("armor")
        raid.armor["durability"] = 20
        raid.helmet = None
        raid.end_raid("extracted")
        raid.end_raid("extracted")
        saved = self.reload()
        self.assertEqual(saved.money, 353000)
        self.assertFalse(saved.stash.items)
        self.assertEqual(trading.unit_price(saved.equipped("armor"), False), 11550)

    def test_unequip_and_sell(self):
        self.profile.equipment["helmet"] = "Шлем 6Б47"
        self.profile.equipment_durability["helmet"] = 15
        self.profile.save()
        stash = main.StashScreen()
        stash.drag_item, stash.drag_off, stash.drag_source, _ = stash._pick(stash.slot_cells["helmet"].center)
        stash._drop(stash.grid.rect.center)
        saved = self.reload()
        self.assertIsNone(saved.equipped("helmet"))
        item, = saved.stash.items
        self.assertEqual(item["durability"], 15)
        self.assertEqual(trading.commit(saved, item, False, 1), "")
        self.assertEqual(self.reload().money, 357150)

    def test_rig_removal_preserves_stacks_and_rolls_back(self):
        p = self.profile
        p.set_rig("Разгрузка «Смерч»")
        p.rig.add("Бинт")["count"] = 7
        p.rig.add("Скотч")
        p.stash = inventory.Grid(2, 2)
        p.stash.add("Бинт")["count"] = 4
        before = p.stash.to_list(), p.rig.to_list()
        self.assertFalse(p.clear_rig())
        self.assertEqual((p.stash.to_list(), p.rig.to_list()), before)
        self.assertTrue(p.equipped("rig"))
        p.stash.resize(4, 4)
        self.assertTrue(p.clear_rig())
        self.assertFalse(p.rig.items)
        self.assertEqual(p.stash.items[0]["count"], 11)
        self.assertEqual(p.stash.item_count(), 13)

    def test_resize_click_and_scroll(self):
        t = main.TraderScreen()
        for w, h in ((1280, 720), (1920, 1080), (960, 600)):
            t.handle_event(pygame.event.Event(pygame.VIDEORESIZE, w=w, h=h))
            t.draw()
            self.assertFalse(t.panels[0].colliderect(t.panels[1]))
            for col, panel in enumerate(t.panels):
                self.assertFalse(panel.colliderect(t.summary))
                for i in t._visible_indices(col):
                    self.assertTrue(panel.contains(t._row_rect(col, i)))
                t._click((panel.centerx, panel.bottom - 1))
                t._click(t._row_rect(col, 0).midbottom)
                self.assertIsNone(t.item)
        t._click(t._row_rect(0, 0).center)
        self.assertIsNotNone(t.item)
        with patch.object(pygame.mouse, "get_pos", return_value=t.panels[0].center):
            t.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, y=-2))
        self.assertIsNone(t.item)
        t.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        self.assertFalse(self.path.exists())

    def test_filter_select_and_confirm(self):
        t = main.TraderScreen()
        t._click(t.tabs[4].center)
        t._click(t.search.center)
        t.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="БИН"))
        self.assertEqual([i["name"] for i in t.rows[0]], ["Бинт"])
        t._click(t._row_rect(1, 0).center)
        t._click(t.maximum.center)
        self.assertEqual(t.quantity, 2)
        t._click(t.minus.center)
        self.assertFalse(self.path.exists())
        t.draw()
        t._click(t.confirm.center)
        t._click(t.confirm.center)
        self.assertEqual(self.reload().money, 350495)
        self.assertEqual(t.rows[1][0]["count"], 1)
        t._click(t._row_rect(0, 0).center)
        t.profile.money = 2300
        t._click(t.maximum.center)
        self.assertEqual(t.quantity, 2)
        t._click(t.plus.center)
        t.draw()
        t._click(t.confirm.center)
        self.assertEqual(t.error, trading.NO_MONEY)
        self.assertEqual(self.reload().money, 350495)


if __name__ == "__main__":
    unittest.main()
