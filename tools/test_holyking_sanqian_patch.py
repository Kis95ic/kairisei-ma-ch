import importlib
import io
import json
import os
from pathlib import Path
import re
import unittest
import zipfile

patch = importlib.import_module("Build-HolyKingSanqianPatch")
client = importlib.import_module("Build-MordredClientPatch")
release = importlib.import_module("Build-HolyKingSanqianRelease")
from test_card_mod2_patch import native_thumbnail_value


class SanqianSafetyTests(unittest.TestCase):
    def test_cost_fix_delta_uses_previous_release_backups(self):
        baseline = {"changed.csv": b"original", "unchanged.csv": b"unchanged"}
        old = {"changed.csv": b"first release", "unchanged.csv": b"same after"}
        new = {"changed.csv": b"cost fixed", "unchanged.csv": b"same after"}
        receipt = {"kind": patch.KIND, "card_ids": sorted(patch.CARD_IDS), "baseline_update_sha256": "baseline",
                   "files": {name: {"before_sha256": patch.sha(baseline[name]), "after_sha256": patch.sha(raw)} for name, raw in old.items()}}
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr("release.json", json.dumps(receipt))
            for name, raw in old.items():
                archive.writestr("overlay/" + name, raw)
        self.assertEqual(release.rebase_overlay(new, baseline, stream, "baseline"),
                         ({"changed.csv": b"cost fixed"}, {"changed.csv": b"first release"}))
        with self.assertRaisesRegex(ValueError, "checksum differs"):
            release.rebase_overlay(new, {**baseline, "changed.csv": b"unreviewed"}, stream, "baseline")
        with self.assertRaisesRegex(ValueError, "does not match"):
            release.rebase_overlay(new, baseline, stream, "different baseline")

    def test_incremental_release_chain_uses_last_installed_bytes(self):
        baseline = {"changed.csv": b"original", "unchanged.csv": b"original other"}
        first = {"changed.csv": b"first", "unchanged.csv": b"same after"}
        second = {"changed.csv": b"cost fixed"}
        desired = {"changed.csv": b"description fixed", "unchanged.csv": b"same after"}

        def package(before, after):
            receipt = {"kind": patch.KIND, "card_ids": sorted(patch.CARD_IDS),
                       "baseline_update_sha256": "baseline",
                       "files": {name: {"before_sha256": patch.sha(before[name]), "after_sha256": patch.sha(raw)}
                                 for name, raw in after.items()}}
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w") as archive:
                archive.writestr("release.json", json.dumps(receipt))
                for name, raw in after.items():
                    archive.writestr("overlay/" + name, raw)
            return stream

        first_zip, second_zip = package(baseline, first), package(first, second)
        self.assertEqual(release.rebase_overlay(desired, baseline, [first_zip, second_zip], "baseline"),
                         ({"changed.csv": b"description fixed"}, {"changed.csv": b"cost fixed"}))
        for chain in ([second_zip], [second_zip, first_zip], [first_zip, first_zip]):
            with self.subTest(chain_length=len(chain)), self.assertRaisesRegex(ValueError, "checksum differs"):
                release.rebase_overlay(desired, baseline, chain, "baseline")

    def test_output_must_be_new_and_separate(self):
        source = Path(__file__).resolve().parent
        for target in (source, source / "nested", source.parent):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "Output must"):
                patch.build(source, target)

    def test_platform_accepts_only_reviewed_text_cleanup(self):
        row = [""] * 51
        row[0], row[3], row[36] = "93000000", "原始能量5", "NONE"
        baseline_row = row.copy()
        baseline_row[3] = "能量5"
        new = row.copy()
        new[0], new[3] = "98073000", "新技能"
        raw, baseline = patch.encode_rows([row]), patch.encode_rows([baseline_row])
        updated = baseline + patch.encode_rows([new])
        self.assertEqual(client.append_holyking_table("skill_player.csv", raw, baseline, updated, {new[0]}), updated)
        for altered in (raw.replace(b"93000000", b"93000001"), raw + b"8,extra\n"):
            with self.assertRaisesRegex(ValueError, "Unreviewed platform baseline"):
                client.append_holyking_table("skill_player.csv", altered, baseline, updated, {new[0]})
        with self.assertRaisesRegex(ValueError, "Existing server rows changed"):
            client.append_holyking_table("skill_player.csv", raw, baseline, raw, {new[0]})


@unittest.skipUnless(os.environ.get("CN602_SANQIAN_SET"), "set CN602_SANQIAN_SET to generated masters")
class SanqianGeneratedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["CN602_SANQIAN_SET"])
        cls.manifest = json.loads((cls.root / "resource-set.json").read_bytes())
        cls.receipt = json.loads((cls.root / "patch.json").read_bytes())
        cls.tables = {name: patch.read_rows((cls.root / "_local/control/server" / folder / name).read_bytes())
                      for name, folder in patch.TABLE_FOLDERS.items()}
        cls.cards = patch.grouped(cls.tables["card.csv"])
        cls.skills = patch.grouped(cls.tables["skill_player.csv"])
        cls.roles = patch.grouped(cls.tables["skill_role_player.csv"])
        cls.passives = patch.grouped(cls.tables["support_skill.csv"])
        cls.passive_roles = patch.grouped(cls.tables["support_skill_role.csv"])

    def test_identity_and_ex_sources(self):
        self.assertEqual({c["card_id"] for c in self.receipt["cards"]}, patch.CARD_IDS)
        self.assertEqual(self.receipt["spec_sha256"], patch.sha(patch.SPEC_PATH.read_bytes()))
        holy, art = self.cards["10263033"][0], self.cards["99973004"][0]
        for i, cid in enumerate(sorted(patch.CARD_IDS)):
            job, element = divmod(i, 5)
            card = self.cards[str(cid)][0]
            source = self.cards[str(patch.SOURCES[job] + element)][0]
            self.assertEqual(card[5], patch.NAME)
            self.assertEqual(card[2:4], ["99873001", str(99873001 + job * 5)])
            self.assertNotEqual(card[2], art[2])
            self.assertEqual(card[6:38], holy[6:38])
            self.assertEqual(card[50:55], art[50:55])
            self.assertEqual(card[68:76], ["20020014"] + [""] * 7)
            self.assertEqual(card[38], str(98073010 + i * 100))
            self.assertNotEqual(card[38], source[38])
            normal = self.skills[card[38]][0]
            original_normal = self.skills[source[38]][0]
            expected_normal = original_normal.copy()
            expected_normal[0], expected_normal[14], expected_normal[49] = card[38], str((9, 7, 9, 5)[job]), card[38]
            expected_normal[3] = expected_normal[3].replace("<br>初始抽牌", "")
            self.assertEqual(normal, expected_normal)
            expected_roles = []
            for original_role in self.roles[original_normal[49]]:
                role = original_role.copy()
                role[0] = card[38]
                expected_roles.append(role)
            self.assertEqual(self.roles[normal[49]], expected_roles)
            self.assertEqual(card[40:44], source[40:44])
            self.assertEqual(card[45], "")
            ex = self.passives[card[43]][0]
            for role in self.passive_roles[ex[49]]:
                self.assertEqual(int(role[21 if job == 1 else 23]), 270 if job == 1 else 370)

    def test_normal_and_awakened_costs_match_card_identity(self):
        for i, cid in enumerate(sorted(patch.CARD_IDS)):
            card = self.cards[str(cid)][0]
            for skill_id in (card[38], card[39]):
                for skill in self.skills[skill_id]:
                    with self.subTest(card=cid, skill=skill_id):
                        self.assertEqual(int(skill[14]), (9, 7, 9, 5)[i // 5])

    def test_no_initial_draw_text_or_effect_on_new_cards(self):
        skills = {**self.skills, **self.passives}
        roles = {**self.roles, **self.passive_roles}
        for cid in sorted(patch.CARD_IDS):
            card = self.cards[str(cid)][0]
            for skill_id in filter(lambda value: value and value != "0", card[38:47]):
                for skill in skills[skill_id]:
                    with self.subTest(card=cid, skill=skill_id):
                        self.assertNotIn("初始抽牌", skill[3])
                        self.assertNotIn("BEGINNING_DRAW", {r[8] for r in roles[skill[49]]})

    def test_old_records_and_receipt_integrity(self):
        inventory = {r["path"]: r for r in self.manifest["files"]}
        for relative, pin in self.receipt["files"].items():
            old = (self.root / "backup" / relative).read_bytes()
            new = (self.root / relative).read_bytes()
            self.assertEqual(patch.sha(old), pin["before_sha256"])
            self.assertEqual(patch.sha(new), pin["after_sha256"])
            self.assertEqual(patch.sha(new), inventory[relative]["sha256"])
            self.assertEqual(len(new), inventory[relative]["bytes"])
            if relative.endswith(".csv"):
                self.assertTrue(new.startswith(old), relative)
            else:
                before, after = json.loads(old), json.loads(new)
                old_cards = before["card_templates"]
                self.assertEqual(after["card_templates"][:len(old_cards)], old_cards)
                self.assertEqual(len(after["card_templates"]), len(old_cards) + 20)
                for field in ("card_collection_pages", "card_group_profiles", "deck_rank_policy", "card_sell_extract", "card_templates"):
                    before.pop(field); after.pop(field)
                self.assertEqual(before, after)

    def test_slots_conditions_and_no_draw(self):
        for i, cid in enumerate(sorted(patch.CARD_IDS)):
            card = self.cards[str(cid)][0]
            active = self.skills[card[39]]
            job = i // 5
            self.assertEqual(len(active), (5, 2, 5, 3)[job])
            self.assertEqual(active[1][36:39], ["SELF_OTHER_PLAY_ATTR", patch.mod2.ATTRIBUTES[i % 5], "1"])
            self.assertEqual(active[1][42:45], ["DECK_COMBO_COUNT", "4", "0"])
            slots = [len(self.roles[branch[49]]) for branch in active]
            self.assertEqual(slots, [4, 5, 4, 5, 4] if job in (0, 2) else [5] * len(active))
            self.assertEqual(self.receipt["cards"][i]["active_slots"], slots)
            if job in (0, 2):
                self.assertEqual([int(branch[48]) for branch in active], list(range(5)))
                self.assertEqual(active[2][36:38], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(active[3][36:39], ["SELF_OTHER_PLAY_ATTR", patch.mod2.ATTRIBUTES[i % 5], "1"])
                self.assertEqual(active[3][42:44], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(active[4][36:38], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(active[4][42:45], ["DECK_COMBO_COUNT", "0", "3"])
            if i // 5 == 0:
                self.assertNotIn("ENCHANT", {r[8] for s in active for r in self.roles[s[49]]})
            passive = self.passives[card[46]]
            self.assertEqual([len(self.passive_roles[s[49]]) for s in passive], [2, 5] if job in (0, 3) else [1, 4])
            self.assertEqual(passive[1][36:38], ["OWNER_CARD_DECK_INDEX", "1"])
            for s in passive:
                roles = self.passive_roles[s[49]]
                self.assertNotIn("BEGINNING_DRAW", {r[8] for r in roles})
                self.assertEqual(roles[0][8:10], ["DAMAGE_BOOST", "FRIEND_ALL"])
                self.assertEqual(roles[0][20:27], ["99", "150", "0", "0", "0",
                                                 patch.mod2.ATTRIBUTES[i % 5], "ALL"])
                if i // 5 in (0, 3):
                    hp = roles[1]
                    self.assertEqual((hp[8], hp[9], hp[21]), ("ATK_UP_FIXED", "FRIEND_ALL", "MAX_HP"))
                    for level in (1, 40, 80):
                        self.assertEqual(native_thumbnail_value(hp, 1, level), 12000)

    def test_attack_coefficients_and_removed_base_magic(self):
        for index,cid in enumerate(sorted(patch.CARD_IDS)):
            job=index//5
            if job==3:continue
            card=self.cards[str(cid)][0]
            for branch_index,branch in enumerate(self.skills[card[39]]):
                strong = branch_index in (1, 3)
                roles=self.roles[branch[49]]
                attack=next(r for r in roles if r[8]=="ATTACK_AA")
                self.assertEqual(attack[30],"100" if job in (0,2) else "20")
                self.assertEqual(int(attack[22]),25000 if job==1 else 20000)
                self.assertEqual(native_thumbnail_value(attack,1,80),350000 if job==1 else 450000)
                modifiers=[r for r in roles if r[8]=="ATK_OP_DAMAGE_INCREASE"]
                self.assertEqual(len(modifiers),1 if job in (0,2) and strong else 0)
                if modifiers:
                    self.assertEqual(modifiers[0][22],"20000")
                    self.assertEqual(modifiers[0][24],"INT" if job==0 else "ATK")
                if job in (0,2):
                    functions=[r[8] for r in roles]
                    self.assertEqual(functions,["ATK_OP_PIERCING"] + (["ATK_OP_DAMAGE_INCREASE"] if strong else []) +
                                     ["ATTR_DEF_DOWN","ATTACK_AA","TRANCE_GAUGE_VALUE_DOWN" if branch_index>=2 else "BURST_GAUGE_QUICK_UP"])
                    self.assertEqual(roles[0][20:22],["100","0"])
                    self.assertEqual(attack[24],"7" if strong else "4")
                    self.assertEqual(roles[-1][20:23],["TRANCE","20","0"] if branch_index>=2 else ["50","0",""])

    def test_native_description_parameters(self):
        expected = [
            {12: (1200000,80),21: (450000,80),31: (50,0)},
            {12: (30000,80),21: (400000,80),31: (350000,80),41: (20,0),62: (120000,80),71: (1200000,80),91: (30,0)},
            {12: (1200000,80),21: (450000,80),31: (50,0)},
            {1: (50000,80),21: (100000,80),51: (100000,80),71: (250000,80),101: (30,0)},
        ]
        for i, cid in enumerate(sorted(patch.CARD_IDS)):
            card = self.cards[str(cid)][0]
            branches = self.skills[card[39]]
            description = branches[0][3]
            indices = set(map(int, re.findall(r"\{(\d+)\}", description)))
            self.assertEqual(indices, expected[i // 5].keys())
            for level in range(1,81):
                for index, (target, divisor) in expected[i // 5].items():
                    b, within = divmod(index, 50)
                    effect, slot = divmod(within, 10)
                    value = native_thumbnail_value(self.roles[branches[b][49]][effect], slot, level)
                    self.assertEqual(value, target - (target // divisor * (80 - level) if divisor else 0))
            for text in (description, self.passives[card[46]][0][3]):
                for forbidden in ("基础档", "强化档", "槽位", "初始抽牌", "原始能量"):
                    self.assertNotIn(forbidden, text)
            if i // 5 in (0, 3):
                self.assertIn("最大HP提升12000", self.passives[card[46]][0][3])
            if i // 5 == 3:
                call, hot = self.skills[card[44]]
                self.assertEqual(call[28:36], ["ENEMY_ACTION_END", "4", "SELF_PLAY_COST_NUM", "0", "0", "2", "0", ""])
                self.assertEqual(hot[36:38], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(self.roles[hot[49]][0][20:23], ["TRANCE", "20", "0"])
                cure_function, cure_name = (
                    ("BLEED", "烈风"), ("BURN", "燃烧"), ("FREEZE", "冰冻"),
                    ("POISON", "中毒"), ("ELECTRIC", "感电"),
                )[i % 5]
                for branch in (call, hot, branches[2]):
                    roles = self.roles[branch[49]]
                    self.assertEqual(len(roles), 5)
                    self.assertEqual([r[22:24] for r in roles[1:]],
                                     [["COST_BLOCK", "CARD_SEAL"], ["DARKNESS", "NULL"],
                                      [cure_function, "NULL"], ["ATK_BREAK_BY_ATK", "ATK_BREAK_BY_INT"]])
                for text in (description, call[3]):
                    self.assertIn(f"己方全员/解除黑暗、{cure_name}", text.split("<br>"))
                self.assertIn("【祝福对象/2枚以上/敌方行动后发动】", description)
                self.assertEqual(branches[2][36:38], ["RANDOM", "0"])

    def test_documented_fire_descriptions_match_native_level_eighty(self):
        text=patch.SPEC_PATH.read_text(encoding="utf-8").split("## 游戏内描述（火属性80级示例）",1)[1]
        blocks=re.findall(r"```text\n(.*?)\n```",text,re.S)
        self.assertEqual(len(blocks),8)
        for job,cid in enumerate((99873001,99873006,99873011,99873016)):
            card=self.cards[str(cid)][0];branches=self.skills[card[39]]
            def replace(match):
                branch,within=divmod(int(match[1]),50);effect,slot=divmod(within,10)
                return str(native_thumbnail_value(self.roles[branches[branch][49]][effect],slot,80))
            active=re.sub(r"\{(\d+)\}",replace,branches[0][3]).replace("<br>","\n").replace("提升\n","提升")
            self.assertEqual(active,blocks[job*2])
            self.assertEqual(self.passives[card[46]][0][3].replace("<br>","\n"),blocks[job*2+1])


if __name__ == "__main__":
    unittest.main()
