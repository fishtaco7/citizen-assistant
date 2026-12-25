"""Star Citizen 5.0 data: Nyx I signatures, places, guild gates, contracts."""
import json
import unittest
from pathlib import Path

from app import hauling, stations
from app.blueprint_sets import SHIPPED, BlueprintSets
from app.mining import MiningData
from app.orefinder import nyx_grounds, nyx_regions
from tools.gamedata_import import build_crafting, build_sets, title_of

DATA = Path(__file__).resolve().parents[1] / "app" / "data"


class NyxMiningTests(unittest.TestCase):
    def test_every_nyx_signature_resolves_to_its_ore(self):
        data = MiningData()
        for ore in data.ores:
            if ore.get("nyx_base"):
                top = data.lookup(ore["nyx_base"])[0]
                self.assertEqual((top.name, top.count, top.place),
                                 (ore["name"], 1, "NYX I"))

    def test_standard_signatures_are_unchanged(self):
        data = MiningData()
        for ore in data.ores:
            top = data.lookup(ore["base"])[0]
            self.assertEqual((top.name, top.count, top.place),
                             (ore["name"], 1, ""))

    def test_signature_and_ground_tables_agree(self):
        for ore in MiningData().ores:
            ship = {row.signature for row in nyx_grounds(ore["name"])}
            self.assertEqual(ship, {ore["nyx_base"]} if ore.get("nyx_base")
                             else set(), ore["name"])

    def test_site_spelling_finds_the_same_ground(self):
        self.assertTrue(nyx_grounds("Aluminium"))
        self.assertEqual(nyx_grounds("Quantainium"), ())


    def test_every_ship_ore_names_a_place_to_look(self):
        for ore in MiningData().ores:
            grounds = nyx_grounds(ore["name"])
            if any(row.biome for row in grounds):
                regions = nyx_regions(ore["name"])
                self.assertTrue(regions, ore["name"])
                self.assertTrue(all(hubs for _r, _b, hubs in regions))
        self.assertEqual(nyx_regions("Quantanium"), ())


class PlaceTests(unittest.TestCase):
    def test_nyx_hubs_resolve(self):
        self.assertEqual(stations.system_for_station("Rayari Embleton Hub"),
                         "Nyx")
        names = stations.station_names()
        self.assertEqual(len(names), len(set(names)))


class ContractTests(unittest.TestCase):
    def test_nyx_runs_survive_a_community_refresh(self):
        board = hauling._board_from_payload({"missions": [{"id": 1}]})
        nyx = [m for m in board.missions if m.system == "Nyx"]
        self.assertGreater(len(nyx), 10)
        self.assertEqual(len({m.id for m in board.missions}),
                         len(board.missions))

    def test_empty_download_stays_empty(self):
        self.assertEqual(hauling._board_from_payload({}).missions, [])


class BlueprintDataTests(unittest.TestCase):
    def test_every_awarded_blueprint_has_a_recipe(self):
        sets = json.loads(SHIPPED.read_text(encoding="utf-8"))["sets"]
        recipes = json.loads((DATA / "blueprint_crafting.json").read_text(
            encoding="utf-8"))["crafting"]
        names = {n for entry in sets.values() for n in entry["blueprints"]}
        self.assertEqual(names - set(recipes), set())

    def test_guild_gate_is_loaded(self):
        sets = BlueprintSets(SHIPPED)
        info = sets.info_for(sets.sets_for("MaxLift Tractor Beam")[0])
        self.assertIn("Interstellar Transport Guild", info.guild)
        self.assertGreater(info.guild_reputation, 0)


class ImporterTests(unittest.TestCase):
    def test_variable_parts_of_a_title_become_slots(self):
        self.assertEqual(title_of({"Title": "Ferret Out ~mission(TargetName)"}),
                         "Ferret Out [TARGET]")

    def test_unreleased_contracts_are_skipped(self):
        contract = {"Title": "X", "Blueprints": [
            {"PoolContents": [{"ItemName": "Widget"}]}]}
        self.assertEqual(len(build_sets([contract])), 1)
        self.assertEqual(build_sets([{**contract, "NotForRelease": True}]), {})

    def test_every_curve_segment_is_kept(self):
        modifier = {"Key": "health_maxhealth", "Name": "Integrity",
                    "ValueRangeType": "linear", "ValueSegments": [
                        {"QualityMin": 0, "QualityMax": 500,
                         "ModifierAtStart": 0.8, "ModifierAtEnd": 1},
                        {"QualityMin": 501, "QualityMax": 1000,
                         "ModifierAtStart": 1, "ModifierAtEnd": 1.2}]}
        slot = {"Kind": "group", "Name": "Frame", "Modifiers": [modifier],
                "Children": [{"Kind": "resource", "Name": "Iron",
                              "QuantityScu": 1}]}
        recipe = build_crafting([{"Output": {"Name": "Widget"}, "Tiers": [
            {"Requirements": {"Kind": "root", "Children": [slot]}}]}], set())
        material = recipe["Widget"]["tiers"][0]["materials"][0]
        self.assertEqual(len(material["modifiers"]), 2)


if __name__ == "__main__":
    unittest.main()
