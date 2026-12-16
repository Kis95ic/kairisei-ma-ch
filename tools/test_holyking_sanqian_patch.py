import importlib
import json
import os
from pathlib import Path
import re
import unittest

patch = importlib.import_module("Build-HolyKingSanqianPatch")
client = importlib.import_module("Build-CardClientPatch")
from test_card_mod2_patch import native_thumbnail_value


class SanqianSafetyTests(unittest.TestCase):
    def test_attack_visual_uses_first_role_and_validates_native_source(self):
        skill = [""] * 51
        skill[7], skill[11:14], skill[19], skill[49] = (
            "ATTACK", ["ICE_DARK", "THIEF", "MAGIC"], "ENEMY_ALL", "7")
        first, hit = [""] * 33, [""] * 33
        first[1], first[3], first[8] = (
            "player_skill_magic_buff_0sp", "pl_magic_multi_debuff_c", "ATK_OP_PIERCING")
        hit[8], hit[28] = "ATTACK_AA", "MAGIC"
        skills, roles = {"1": [skill]}, {"7": [first, hit]}
        args = (skills, roles, "1", "THIEF", "MAGIC", "FIRE_WIND", "ENEMY_ALL")
        self.assertIs(patch.attack_visual(*args), first)
        for row, column, wrong in ((skill, 12, "MERCENARY"), (skill, 13, "PHYSICS"),
                                   (skill, 19, "ENEMY_ONE"), (skill, 11, "FIRE"),
                                   (first, 1, "player_skill_slash_buff_0sp"),
                                   (first, 3, "pl_magic_fire_sp"), (hit, 28, "PHYSICS")):
            with self.subTest(column=column, wrong=wrong):
                original, row[column] = row[column], wrong
                with self.assertRaisesRegex(ValueError, "attack animation source"):
                    patch.attack_visual(*args)
                row[column] = original

    def test_receipt_from_before_command_rename_matches_equivalent_spec(self):
        previous_hash = "cc19729a34bc1895f2ca403a3be241ce5b56c6208a8a67a417676121df74318a"
        current_hash = patch.sha(patch.SPEC_PATH.read_bytes())
        self.assertTrue(patch.matches_spec_sha256(
            previous_hash, "bc7919f12f295e5250fbe4af2acb4322e13b2038578631c50e91b1dbd76b3e90"))
        self.assertFalse(patch.matches_spec_sha256(previous_hash, current_hash))
        self.assertFalse(patch.matches_spec_sha256(previous_hash, patch.sha(b"different spec")))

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

    def test_attack_animations_match_job_and_element_without_copying_critical(self):
        for index, cid in enumerate(sorted(patch.CARD_IDS)):
            job, element = divmod(index, 5)
            if job == 3:
                continue
            card = self.cards[str(cid)][0]
            base = self.cards[str((10219001, 10219001, 10219031)[job] + element)][0]
            source_id = patch.MILLIONAIRE_SLASH_SKILLS[element] if job == 1 else base[39]
            source = self.roles[self.skills[source_id][0][49]][0]
            for branch in self.skills[card[39]]:
                with self.subTest(card=cid, branch=branch[49]):
                    roles = self.roles[branch[49]]
                    self.assertEqual(roles[0][1:8], source[1:8])
                    self.assertEqual(roles[0][31], "10000")
                    hit = next(row for row in roles if row[8] == "ATTACK_AA")
                    self.assertEqual(hit[26], "150")

    def test_identity_and_ex_sources(self):
        self.assertEqual({c["card_id"] for c in self.receipt["cards"]}, patch.CARD_IDS)
        self.assertTrue(patch.matches_spec_sha256(self.receipt["spec_sha256"], patch.sha(patch.SPEC_PATH.read_bytes())))
        holy, art = self.cards["10263033"][0], self.cards["99973004"][0]
        for i, cid in enumerate(sorted(patch.CARD_IDS)):
            job, element = divmod(i, 5)
            card = self.cards[str(cid)][0]
            source = self.cards[str(patch.SOURCES[job] + element)][0]
            self.assertEqual(card[5], patch.NAME)
            self.assertEqual(card[2:4], ["99873001", str(cid)])
            self.assertNotEqual(card[2], art[2])
            self.assertEqual(card[6:38], holy[6:38])
            self.assertEqual(card[50:55], art[50:55])
            self.assertEqual(card[68:76], ["20020014"] + [""] * 7)
            self.assertEqual(card[38], str(98073010 + i * 100))
            self.assertNotEqual(card[38], source[38])
            normal = self.skills[card[38]][0]
            original_normal = self.skills[source[38]][0]
            expected_normal = original_normal.copy()
            expected_normal[0], expected_normal[14], expected_normal[49] = card[38], str((9, 5, 9, 5)[job]), card[38]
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
                        self.assertEqual(int(skill[14]), (9, 5, 9, 5)[i // 5])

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

    def test_slots_conditions_and_conditional_draw(self):
        for i, cid in enumerate(sorted(patch.CARD_IDS)):
            card = self.cards[str(cid)][0]
            active = self.skills[card[39]]
            job = i // 5
            self.assertEqual(len(active), (5, 2, 5, 3)[job])
            self.assertEqual(active[1][36:39], ["SELF_OTHER_PLAY_ATTR", patch.mod2.ATTRIBUTES[i % 5], "1"])
            self.assertEqual(active[1][42:45], ["DECK_COMBO_COUNT", "4", "0"])
            slots = [len(self.roles[branch[49]]) for branch in active]
            self.assertEqual(slots, ([4, 5, 4, 5, 4], [4, 5], [4, 5, 4, 5, 4], [3, 5, 5])[job])
            self.assertEqual(self.receipt["cards"][i]["active_slots"], slots)
            if job in (0, 2):
                self.assertEqual([int(branch[48]) for branch in active], list(range(5)))
                self.assertEqual(active[2][36:38], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(active[3][36:39], ["SELF_OTHER_PLAY_ATTR", patch.mod2.ATTRIBUTES[i % 5], "1"])
                self.assertEqual(active[3][42:44], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(active[4][36:38], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(active[4][42:45], ["DECK_COMBO_COUNT", "0", "3"])
            if job == 1:
                for branch, skill in enumerate(active):
                    roles = self.roles[skill[49]]
                    self.assertEqual([r[8] for r in roles], ["ATTACK_AA", "ATTACK_BARRIER_APPOINT_ATTR",
                                     "DAMAGE_BOOST_COUNT2", "DAMAGE_BOOST_COUNT2"] + ["DEAL_BONUS"] * branch)
                    self.assertEqual(roles[1][23:26], ["3", "ALL", patch.mod2.GUARDS[i % 5]])
                    for kind, role in zip(("PHYSICS", "MAGIC"), roles[2:4], strict=True):
                        self.assertEqual(role[20:26], ["3", "10", "200", "0", patch.mod2.ATTRIBUTES[i % 5], kind])
                    if branch:
                        self.assertEqual((roles[-1][9], roles[-1][20]), ("FRIEND_ALL", "4"))
            if job == 3:
                base_roles = self.roles[active[0][49]]
                strong_roles = self.roles[active[1][49]]
                self.assertEqual([r[8] for r in base_roles],
                                 ["ATK_UP_BY_SELF_PARAM", "ATK_UP_BY_SELF_PARAM", "BLESS"])
                self.assertEqual([r[8] for r in strong_roles],
                                 ["ATK_UP_BY_SELF_PARAM", "ATK_UP_BY_SELF_PARAM",
                                  "PARAM_LIMIT_BREAK_FIXED", "PARAM_LIMIT_BREAK_FIXED", "BLESS"])
                for role, parameter in zip(base_roles[:2], ("ATK", "INT"), strict=True):
                    self.assertEqual(role[20:27], ["3", parameter, "HP", "500", "0", "1250", "0"])
                self.assertEqual(strong_roles[0][20:27], base_roles[0][20:27])
                self.assertEqual(strong_roles[1][20:27], base_roles[1][20:27])
            if job == 0:
                self.assertNotIn("ENCHANT", {r[8] for s in active for r in self.roles[s[49]]})
            passive = self.passives[card[46]]
            self.assertEqual(self.receipt["cards"][i]["passive_slots"], [2, 5])
            self.assertEqual([len(self.passive_roles[s[49]]) for s in passive], [2, 5])
            self.assertEqual(passive[1][36:38], ["OWNER_CARD_DECK_INDEX", "1"])
            for s in passive:
                roles = self.passive_roles[s[49]]
                self.assertNotIn("BEGINNING_DRAW", {r[8] for r in roles})
                self.assertEqual(roles[0][8:10], ["DAMAGE_BOOST", "FRIEND_ALL"])
                self.assertEqual(roles[0][20:27], ["99", "150", "0", "0", "0",
                                                 patch.mod2.ATTRIBUTES[i % 5], "ALL"])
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
                self.assertEqual(native_thumbnail_value(attack,1,80),450000)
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
                if job == 0:
                    self.assertEqual(branch[19], "ENEMY_ALL")
                    if branch_index == 0:
                        self.assertTrue(branch[3].startswith("敌全体/物理/"))

    def test_native_description_parameters(self):
        expected = [
            {12: (1200000,80),21: (450000,80),31: (50,0)},
            {1: (450000,80)},
            {12: (1200000,80),21: (450000,80),31: (50,0)},
            {2: (100000,80),71: (250000,80),101: (30,0)},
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
            self.assertIn("己方全员/提升12000点血量上限", self.passives[card[46]][0][3].split("<br>"))
            if i // 5 == 3:
                call, hot = self.skills[card[44]]
                self.assertEqual(call[28:36], ["ENEMY_ACTION_END", "4", "SELF_PLAY_COST_NUM", "0", "0", "2", "0", ""])
                self.assertEqual(hot[36:38], ["ENEMY_TRANCE_GAUGE_STATE", "TRANCE"])
                self.assertEqual(self.roles[hot[49]][0][20:23], ["TRANCE", "20", "0"])
                cure_function, cure_name = (
                    ("BLEED", "裂风"), ("BURN", "燃烧"), ("FREEZE", "冰冻"),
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
                self.assertEqual(description.split("<br>━━祝福━━<br>", 1)[1],
                                 call[3].replace("{1}", "{101}"))
                self.assertTrue(call[3].startswith("【祝福对象/2枚以上/敌方行动后发动】<br>"))
                element = patch.mod2.ELEMENTS[i % 5]
                self.assertIn(
                    f"【自身/{element}/2枚以上】<br>且【4连携】<br>"
                    "己方全员/3回合/提升{71}点全伤害上限<br>"
                    "自身/付与祝福(设置4回合)<br>━━祝福━━<br>"
                    "【祝福对象/2枚以上/敌方行动后发动】<br>",
                    description,
                )
                self.assertEqual(branches[2][36:38], ["RANDOM", "0"])
            else:
                self.assertNotIn("━━祝福━━", description)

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
