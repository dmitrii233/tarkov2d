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
from factions import BEAR, PMC, SCAV, USEC


class FactionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "stash.json"
        self.enterContext(patch.object(inventory, "STASH_PATH", str(self.path)))
        profile = inventory.Profile()
        profile.equipment.update(inventory.START_EQUIPMENT)
        profile.equipment_durability["armor"] = 17
        profile.pockets.add("Морфин")
        profile.save()

    def test_select(self):
        selector = main.LocationSelect()
        self.assertEqual(selector.role, PMC)
        selector.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
        self.assertEqual(selector.role, SCAV)
        selector.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                               pos=selector.role_rects[PMC].center))
        self.assertEqual(selector.role, PMC)

    def test_company_selection(self):
        selector = main.LocationSelect()
        self.assertEqual(selector.side, BEAR)
        selector.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
        self.assertEqual(selector.side, USEC)
        selector.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                               pos=selector.side_rects[BEAR].center))
        self.assertEqual(selector.side, BEAR)
        selector.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2))
        self.assertEqual(selector.role, SCAV)
        selector.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a))
        self.assertEqual((selector.role, selector.side), (PMC, BEAR))

    def test_companies_on_every_floor(self):
        r = game.FactoryRaid(side=USEC)
        for level in game.PLANS:
            r._activate_floor(level)
            actors = {s.side: s for s in r.scavs if isinstance(s, game.Scav)}
            bear, usec = actors[BEAR], actors[USEC]
            for npc in (bear, usec):
                self.assertFalse(r.collides(npc.x, npc.y, npc.r))
            self.assertNotEqual(bear.look, usec.look)
            self.assertGreater(bear.max_hp, usec.max_hp)
            self.assertLess(bear.patrol_speed, usec.patrol_speed)
            self.assertTrue(r.hostile(bear))
            self.assertFalse(r.hostile(usec))
            self.assertTrue(r.hostile(actors[SCAV]))

    def test_company_relations_and_betrayal(self):
        before = self.path.read_bytes()
        for side in (BEAR, USEC):
            r = game.FactoryRaid(side=side)
            self.assertIs(r.kit, r.profile)
            self.assertEqual(r.armor["durability"], 17)
            self.assertTrue(r.hostile(r.boss))
            friend = next(s for s in r.scavs if s.side == side)
            foe = next(s for s in r.scavs if s.side not in (side, SCAV))
            friend.x, friend.y = r.player.x + 32, r.player.y
            foe.x, foe.y = r.player.x + 64, r.player.y
            r.update_scav(friend, .02)
            self.assertIs(friend.focus, foe)
            self.assertFalse(r.hostile(friend))
            self.assertTrue(r.hostile(foe))
            with patch.object(r, "raycast", return_value=((friend.x, friend.y), friend, False)):
                r.player_shoot()
            self.assertTrue(r.betrayed)
            self.assertTrue(r.hostile(friend))
            r._activate_floor("tunnel")
            self.assertTrue(all(r.hostile(s) for s in r.scavs))
            r.end_raid("dead")
            r.draw()
        self.assertEqual(self.path.read_bytes(), before)

    def test_neutral_and_betrayal(self):
        r = game.FactoryRaid(SCAV)
        npc = r.scavs[0]
        npc.x, npc.y = r.player.x + 32, r.player.y
        r.update_scav(npc, .02)
        self.assertIsNone(npc.focus)
        self.assertFalse(r.hostile(r.boss))
        with patch.object(r, "raycast", return_value=((npc.x, npc.y), None, False)):
            r.player_shoot()
        self.assertFalse(r.betrayed)
        r.player.fire_timer = 0
        with patch.object(r, "raycast", return_value=((npc.x, npc.y), npc, False)):
            r.player_shoot()
        self.assertTrue(r.betrayed)
        r.update_scav(npc, .02)
        self.assertIs(npc.focus, r.player)
        r._activate_floor("tunnel")
        self.assertTrue(all(r.hostile(actor) for actor in r.scavs))

    def test_bots_and_player(self):
        r = game.FactoryRaid(SCAV)
        scav = r.scavs[0]
        pmc = next(s for s in r.scavs if getattr(s, "faction", None) == PMC)
        self.assertTrue(r.hostile(pmc))
        pmc.x, pmc.y = scav.x + 32, scav.y
        r.update_scav(scav, .01)
        r.update_scav(pmc, .01)
        self.assertIs(scav.focus, pmc)
        self.assertIs(pmc.focus, scav)
        with patch("game.random.random", return_value=0):
            r.scav_shoot(scav, 32, pmc)
        self.assertLess(pmc.hp, 100)
        self.assertEqual(r.player.health, 100)
        self.assertFalse(r.betrayed)
        pmc.x, pmc.y = r.player.x + 32, r.player.y
        r.update_scav(pmc, .01)
        self.assertIs(pmc.focus, r.player)
        r.role = PMC
        self.assertTrue(r.hostile(scav))
        self.assertTrue(r.hostile(pmc))

    def test_death_keeps_stash(self):
        before = self.path.read_bytes()
        r = game.FactoryRaid(SCAV)
        self.assertIsNot(r.kit, r.profile)
        self.assertTrue(r._consume(r.player.pockets.items[0]))
        r.end_raid("dead")
        self.assertEqual(self.path.read_bytes(), before)

    def test_guest_extraction(self):
        r = game.FactoryRaid(SCAV)
        r.player.inventory.add("Гайка")
        r.end_raid("extracted")
        r.end_raid("extracted")
        p = inventory.Profile()
        p.load()
        self.assertEqual(p.equipped("armor")["durability"], 17)
        self.assertEqual(p.equipment["weapon"], inventory.START_EQUIPMENT["weapon"])
        self.assertEqual(p.pockets.items[0]["name"], "Морфин")
        names = [item["name"] for item in p.stash.items]
        self.assertEqual(names.count(r.weapon_name), 1)
        self.assertIn("Гайка", names)
        self.assertEqual(r.overflow_count, 0)
