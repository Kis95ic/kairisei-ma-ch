import importlib
import json
import os
from pathlib import Path
import re
import unittest

patch = importlib.import_module("Build-HolyKingDual9CPatch")
from test_card_mod2_patch import native_thumbnail_value

# Enemy attribute, its weakness and the native associated ailment in branch order.
WEAKNESSES = (("FIRE", "ICE", "FREEZE"), ("ICE", "WIND", "BLEED"),
              ("WIND", "FIRE", "BURN"), ("LIGHT", "DARK", "POISON"),
              ("DARK", "LIGHT", "ELECTRIC"))
WEAK_VARIANTS = {(0, 2), (2, 1), (2, 2), (3, 1)}


def description_number(role, parameter, level):
    if role[8] == "BLESS" and parameter in (7, 8):
        column = 23 + 2 * (parameter - 7)
        return int(role[column]) + level * int(role[column + 1])
    if role[8] in {weakness[2] for weakness in WEAKNESSES} and parameter == 2:
        return int(role[23]) + int(role[24]) * level // 1000
    return native_thumbnail_value(role, parameter, level)


class Dual9CDescriptionTemplateTests(unittest.TestCase):
    def test_weakness_attribute_descriptions_keep_native_word_order(self):
        example = (
            "己方全员/3回合/付与对象弱点属性的追加伤害1200000点\n"
            "敌全体/3回合/所选对象的弱点属性抗性降低1200000点"
        )
        enchant = [""] * 33
        enchant[8], enchant[21], enchant[24] = "ENCHANT", "0", "15000"
        resistance_down = [""] * 33
        resistance_down[8], resistance_down[23], resistance_down[24] = (
            "ATTR_DEF_DOWN", "0", "15000000"
        )
        rendered, call = patch.description([example] + [""] * 11, 0, 0, "LIGHT_DARK",
                                           [enchant, resistance_down], [])
        self.assertEqual(
            rendered,
            "己方全员/3回合/付与对象弱点属性的追加伤害{1}点<br>"
            "敌全体/3回合/所选对象的弱点属性抗性降低{12}点",
        )
        self.assertEqual(call, "")


@unittest.skipUnless(os.environ.get("CN602_DUAL_9C_SET"), "set CN602_DUAL_9C_SET to generated masters")
class Dual9CGeneratedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["CN602_DUAL_9C_SET"])
        cls.manifest = json.loads((cls.root / "resource-set.json").read_bytes())
        cls.receipt = json.loads((cls.root / "patch.json").read_bytes())
        cls.card_rows = patch.read_rows((cls.root / "_local/control/server/cn602-card-master/card.csv").read_bytes())
        battle = cls.root / "_local/control/server/cn602-battle-master"
        cls.skills = patch.grouped(patch.read_rows((battle / "skill_player.csv").read_bytes()))
        cls.roles = patch.grouped(patch.read_rows((battle / "skill_role_player.csv").read_bytes()))
        cls.passives = patch.grouped(patch.read_rows((battle / "support_skill.csv").read_bytes()))
        cls.supports = cls.passives
        cls.support_roles = patch.grouped(patch.read_rows((battle / "support_skill_role.csv").read_bytes()))
        cls.cards = patch.grouped(cls.card_rows)
        cls.runtime = json.loads((cls.root / cls.manifest["entrypoints"]["cn-card-master"]).read_bytes())

    def test_native_attack_sequences_for_normals_actives_calls_and_mirrors(self):
        active_sources = (("11101732", "11115522", "11109072"),
                          ("12102412", "12102032", None),
                          ("13206012", "13208572", None),
                          ("14201682", "10201641", None))
        call_sources = (("11115862", "11115862", "11112092"),
                        ("12103202",) * 3,
                        ("13208342", "13208342", "13207682"),
                        ("14202072", "14202072", None))
        for index, cid in enumerate(sorted(patch.CARD_IDS)):
            job, combination = divmod(index, 15)
            variant = combination // 5
            card = self.cards[str(cid)][0]
            normal = self.skills[card[38]][0]
            if normal[7] == "ATTACK":
                native = self.skills["10201031"][0]
                self.assertEqual(self.roles[normal[49]][0][1:8], self.roles[native[49]][0][1:8])
            for slot in (39, 44):
                if not card[slot]:
                    continue
                for branch in self.skills[card[slot]]:
                    mirror = branch[36:38] == ["RANDOM", "0"]
                    source_id = (call_sources if slot == 44 or mirror else active_sources)[job][variant]
                    if source_id is None:
                        continue
                    source = self.skills[source_id][0]
                    roles = self.roles[branch[49]]
                    with self.subTest(card=cid, branch=branch[49]):
                        self.assertEqual(self.roles[source[49]][0][1:8], roles[0][1:8])
                        self.assertEqual(source[12], patch.JOBS[job])
                        self.assertEqual(source[13], next(r[28] for r in roles if r[8] == "ATTACK_AA"))
                        self.assertEqual(source[19], "ENEMY_ALL" if mirror else branch[19])
                        self.assertEqual(roles[0][31], "10000")
                        self.assertEqual(next(r[26] for r in roles if r[8] == "ATTACK_AA"), "150")

    def test_cumulative_140_card_attack_animation_families_and_attributes(self):
        card_ids = patch.mod2.CARD_IDS | patch.sanqian.CARD_IDS | patch.CARD_IDS
        self.assertEqual(len(card_ids), 140)
        for cid in sorted(card_ids):
            card = self.cards[str(cid)][0]
            for slot in (38, 39, 44):
                if not card[slot] or card[slot] == "0":
                    continue
                for branch in self.skills[card[slot]]:
                    # Older batches retain non-attack metadata and visuals on preview-only mirrors.
                    if branch[7] != "ATTACK":
                        continue
                    roles = self.roles[branch[49]]
                    if not any(r[8] == "ATTACK_AA" for r in roles):
                        continue
                    family = "slash" if branch[12] in ("MERCENARY", "MILLIONAIRE") else "magic"
                    element = "multi" if "_" in branch[11] else branch[11].lower()
                    with self.subTest(card=cid, branch=branch[49]):
                        self.assertTrue(roles[0][1].startswith(f"player_skill_{family}_"), roles[0][1])
                        self.assertTrue(roles[0][3].startswith(f"pl_{family}_{element}_"), roles[0][3])

    def test_identity_cost_families_and_attributes(self):
        self.assertEqual({card["card_id"] for card in self.receipt["cards"]}, patch.CARD_IDS)
        rank = self.runtime["deck_rank_policy"]["cards"]
        templates = {card["card_id"]: card for card in self.runtime["card_templates"]}
        for index, card_id in enumerate(sorted(patch.CARD_IDS)):
            job, combination = divmod(index, 15)
            card = self.cards[str(card_id)][0]
            self.assertEqual(card[2], str(min(patch.CARD_IDS) + combination))
            self.assertEqual(card[3], str(card_id))
            self.assertEqual(templates[card_id]["same_support_card_id"], card_id)
            self.assertEqual(card[5], patch.NAME_PREFIX + patch.COMBINATIONS[combination][3])
            art_source = self.cards[str(patch.COMBINATIONS[combination][4])][0]
            self.assertEqual(card[4], art_source[4])
            self.assertEqual(card[50:55], art_source[50:55])
            self.assertEqual(card[58:68] + card[76:107], art_source[58:68] + art_source[76:107])
            self.assertEqual((self.receipt["cards"][index]["artwork_id"], self.receipt["cards"][index]["thumbnail_id"]),
                             (int(art_source[50]), int(art_source[52])))
            self.assertEqual(card[14], "4000")
            self.assertEqual(card[68], "20020014")
            variant = combination // 5
            has_blessing = (job, variant) != (3, 2)
            self.assertEqual(card[44], str(98075020 + index * 100) if has_blessing else "")
            if not has_blessing:
                self.assertNotIn(str(98075020 + index * 100), self.skills)
            self.assertEqual(card[43], str(98075060 + index * 100 + 2))
            normal = self.skills[card[38]][0]
            active_branches = self.skills[card[39]]
            active = active_branches[0]
            cost = "5" if job != 0 and variant == 2 else "9"
            self.assertEqual(normal[14], cost)
            self.assertTrue(all(branch[14] == cost for branch in active_branches))
            call_branches = self.skills[card[44]] if has_blessing else []
            count = 5 if (job, variant) in WEAK_VARIANTS else 1
            mirror = has_blessing and count == 1
            self.assertEqual([int(branch[48]) for branch in active_branches], list(range(count + mirror)))
            if mirror:
                self.assertEqual(active_branches[1][36:38], ["RANDOM", "0"])
            if has_blessing:
                self.assertIn(
                    "自身/付与祝福(设置4回合)<br>━━祝福━━<br>【祝福对象/",
                    active[3],
                )
                self.assertEqual(len(call_branches), 1)
                call = call_branches[0]
                self.assertEqual(call[14], "0")
                self.assertEqual(call[28:38], ["ENEMY_ACTION_END", "4", "SELF_PLAY_COST_NUM", "0",
                                               "0", "2", "0", "", "", ""])
            else:
                self.assertNotIn("━━祝福━━", active[3])
            self.assertEqual(active[11], patch.COMBINATIONS[combination][0])
            self.assertEqual(active[12], patch.JOBS[job])
            self.assertEqual(templates[card_id]["fusion_attributes"], sum(
                1 << patch.mod2.ATTRIBUTES.index(value)
                for value in patch.COMBINATIONS[combination][0].split("_")))
            group = next(group for group in self.runtime["card_group_profiles"]
                         if group["groupid"] == int(patch.mod2.HOLY_KING_TAG))
            self.assertIn(card_id, group["member_cardids"])
            self.assertIn(str(card_id), rank)
            self.assertEqual(self.receipt["cards"][index]["active_slots"], [4 if (job, variant) == (2, 1) else 5] * count)
            self.assertEqual(self.receipt["cards"][index]["call_slots"], [5] if has_blessing else [])
            self.assertTrue(all(1 <= len(self.roles[branch[49]]) <= 5
                                for branch in active_branches + call_branches))
            self.assertLessEqual(len(self.skills[card[39]]), 5)
            rates = (140, 180, 270)
            for tier, skill_id in enumerate(map(int, card[41:44])):
                self.assertEqual(skill_id, int(card[43]) - 2 + tier)
                support = self.supports[str(skill_id)][0]
                roles = self.support_roles[support[49]]
                self.assertEqual([role[8] for role in roles], ["DAMAGE_BOOST"])
                self.assertEqual((roles[0][9], roles[0][21], roles[0][25:27]),
                                 ("SELECT", str(rates[tier]), [patch.COMBINATIONS[combination][0], "ALL"]))
                first, second = patch.COMBINATIONS[combination][1:3]
                self.assertEqual(support[3], f"{first}属性/{second}属性伤害{rates[tier] // 10}%上升")

    def test_singer_c_uses_partner_heal_sequence(self):
        partner, = self.skills[self.cards["10228004"][0][39]]
        native = self.roles[partner[49]]
        self.assertEqual(native[0][1], "player_skill_heal_buff3_burst_0sp")
        for card_id in range(99873076, 99873081):
            with self.subTest(card_id=card_id):
                card, = self.cards[str(card_id)]
                active, = self.skills[card[39]]
                self.assertEqual(active[7:11] + active[12:14] + [active[19]],
                                 ["HEAL", "", "", "RECOVERY", "SINGER", "MAGIC", "USER_ALL"])
                self.assertEqual(active[36:48], [""] * 12)
                self.assertEqual(active[4:6], ["1", "1"])
                roles = self.roles[active[49]]
                self.assertEqual([r[1:10] for r in roles], [r[1:10] for r in native])
                self.assertEqual([r[20:27] for r in roles], [
                    ["0", "2500000", "0", "0", "MND", "", ""],
                    ["3", "ATK", "HP", "500", "0", "375", "0"],
                    ["3", "INT", "HP", "500", "0", "375", "0"],
                    ["2", "150", "", "", "", "", ""],
                    ["50", "0", "", "", "", "", ""],
                ])
                self.assertEqual([r[30] for r in roles], ["0"] * 5)

    def test_canonical_original_artwork_sources(self):
        expected = [10149033, 10215065, 10218101, 10222180, 10211001,
                    10186004, 10261005, 10212089, 10212105, 10174073,
                    10255001, 10200010, 10164052, 10222103, 10210068]
        for index, card_id in enumerate(sorted(patch.CARD_IDS)):
            combination = index % 15
            self.assertEqual(self.receipt["cards"][index]["source_card_id"],
                             expected[combination], card_id)

    def test_branch_effects_and_party_passives(self):
        for index, card_id in enumerate(sorted(patch.CARD_IDS)):
            job, combination = divmod(index, 15)
            card = self.cards[str(card_id)][0]
            active = self.skills[card[39]][0]
            functions = [role[8] for role in self.roles[active[49]]]
            if job == 0 and combination < 5:
                self.assertEqual(sum(role == "ATTACK_AA" for role in functions), 1)
                self.assertIn("ATK_OP_PIERCING", functions)
            if card[44]:
                call = self.roles[self.skills[card[44]][0][49]]
                self.assertEqual([role[8] for role in call[-2:]], ["BURST_GAUGE_QUICK_UP", "TRANCE_GAUGE_VALUE_DOWN"])
                self.assertEqual(call[-2][20], "30")
                self.assertEqual(call[-1][9], "ENEMY_ALL")
                self.assertEqual(call[-1][20:22], ["TRANCE", "20"])
            passive, = self.passives[card[46]]
            passive_roles = self.support_roles[passive[49]]
            attribute, first, second, *_ = patch.COMBINATIONS[combination]
            dual = first + second
            job_line = ("属性抗性降低的效果提升50%", f"{dual}属性的防御提升效果提升12%",
                        f"{dual}属性的伤害降低效果提升12%", f"{dual}属性的伤害提升效果提升12%")[job]
            self.assertEqual(passive[3].split("<br>"), [
                "《常驻发动》", "己方全员/提升50000点全伤害上限", "追加EX技能:",
                f"己方全员/提升8%{dual}属性的物理＆魔法伤害", f"己方全员/{job_line}",
            ], card_id)
            self.assertEqual(passive[11:13], [attribute, patch.JOBS[job]])
            self.assertEqual((passive[9], passive[19]), ("PASSIVE", "SELF"))
            self.assertEqual(passive[36:48], [""] * 12)
            self.assertTrue(all(role[9] == "FRIEND_ALL" for role in passive_roles))
            self.assertEqual(passive_roles[0][25:27], [attribute, "ALL"])
            self.assertEqual(len(passive_roles), 4 if job == 0 else 5)
            self.assertEqual(passive_roles[0][8:10], ["DAMAGE_BOOST", "FRIEND_ALL"])
            self.assertEqual(int(passive_roles[0][21]), 80)
            self.assertEqual([(role[8], role[21], role[23], role[24]) for role in passive_roles[1:3]],
                             [("PARAM_LIMIT_BREAK_FIXED", "ATK", "50000000", "0"),
                              ("PARAM_LIMIT_BREAK_FIXED", "INT", "50000000", "0")])
            if job == 0:
                self.assertEqual((passive_roles[3][8], passive_roles[3][25], passive_roles[3][23]),
                                 ("ATTR_DEF_DOWN_BOOST", "NULL", "500"))
            else:
                function = ("DEF_UP_BOOST", "ATK_BREAK_BOOST", "ATK_UP_BOOST")[job - 1]
                self.assertEqual([role[8] for role in passive_roles[3:]], [function, function])
                parameters = ("DEF", "MDEF") if job == 1 else ("ATK", "INT")
                self.assertEqual([(r[23], r[25], r[26]) for r in passive_roles[3:]],
                                 [("120", attribute, p) for p in parameters])

    def test_descriptions_and_resource_receipt(self):
        inventory = {entry["path"]: entry for entry in self.manifest["files"]}
        for relative, pins in self.receipt["files"].items():
            current = self.root / relative
            backup = self.root / "backup" / relative
            self.assertEqual(patch.sha(current.read_bytes()), pins["after_sha256"])
            self.assertEqual(patch.sha(current.read_bytes()), inventory[relative]["sha256"])
            self.assertEqual(patch.sha(backup.read_bytes()), pins["before_sha256"])

        for card_id in (99873021, 99873041, 99873061, 99873066):
            card = self.cards[str(card_id)][0]
            active = self.skills[card[39]][0]
            # Every numeric example shown in the design document is dynamic in game text.
            self.assertFalse(re.search(r"(?<!\d)(?:450000|1200000|100000|50000)(?:点|%)", active[3]), active[3])

    def test_cumulative_effects_are_documented(self):
        standard = patch.SPEC_PATH.with_name("CARD_STANDARD.md").read_text(encoding="utf-8")
        documented = set(re.findall(r"^\|\s*`([A-Z0-9_]+)`", standard, re.MULTILINE))
        references = (
            ((38, 39, 44), self.skills, self.roles),
            ((40, 41, 42, 43, 45, 46), self.passives, self.support_roles),
        )
        for card_id in self.receipt["all_card_ids"]:
            card, = self.cards[str(card_id)]
            for columns, skills, roles in references:
                for column in columns:
                    if not card[column]:
                        continue
                    for branch in skills[card[column]]:
                        for role in roles[branch[49]]:
                            self.assertIn(role[8], documented, (card_id, branch[0], branch[49]))

    def test_grants_use_last_effect_slot_for_all_cumulative_cards(self):
        for card_id in self.receipt["all_card_ids"]:
            card = self.cards[str(card_id)][0]
            for branch in self.skills[card[39]]:
                if branch[36:38] == ["RANDOM", "0"]:
                    continue
                effects = [role[8] for role in self.roles[branch[49]]]
                for grant in ("BLESS", "CARD_TOKEN"):
                    if grant in effects:
                        self.assertEqual(effects.index(grant), len(effects) - 1,
                                         (card_id, branch[49], effects))

    def test_weakness_branch_roles_and_order(self):
        for job, variant in WEAK_VARIANTS:
            for combination in range(variant * 5, variant * 5 + 5):
                card = self.cards[str(min(patch.CARD_IDS) + job * 15 + combination)][0]
                for index, (branch, (enemy, weak, dot)) in enumerate(zip(self.skills[card[39]], WEAKNESSES, strict=True)):
                    self.assertEqual(branch[19], "ENEMY_ONE")
                    self.assertEqual(branch[36:38], ["TARGET_ATTR", enemy] if index else ["", ""])
                    roles = self.roles[branch[49]]
                    expected = {
                        (0, 2): ["ATK_OP_PIERCING", "ATTACK_AA", "ENCHANT", "ATTR_DEF_DOWN", "BLESS"],
                        (2, 1): ["ATK_OP_PIERCING", "ATTACK_AA", dot, "BLESS"],
                        (2, 2): ["WEAKNESS", "ATK_BREAK_BY_SELF_PARAM", "ATK_BREAK_BY_SELF_PARAM", dot, "BLESS"],
                        (3, 1): ["ATTACK_AA", "ATTR_DEF_DOWN", "ENCHANT", "BURST_GAUGE_QUICK_UP", "BLESS"],
                    }[job, variant]
                    self.assertEqual([role[8] for role in roles], expected)
                    if (job, variant) == (2, 2):
                        self.assertEqual((branch[7], branch[4:6]), ("PER_SUCCESS", ["1", "1"]))
                        self.assertEqual(roles[0][20:23], ["3", "1200", "0"])
                    for role in roles:
                        if role[8] == "ENCHANT":
                            self.assertEqual((role[9], role[20], role[25]), ("FRIEND_ALL", "3", weak))
                        elif role[8] == "ATTR_DEF_DOWN":
                            self.assertEqual((role[9], role[20], role[25]), ("ENEMY_ALL", "3", weak))
                        elif role[8] == dot:
                            self.assertEqual((role[9], role[20], role[25:28]), ("ENEMY_ALL", "3", ["16000", "0", "INT"]))

    def test_all_descriptions_at_levels_1_and_80(self):
        document = patch.SPEC_PATH.read_text(encoding="utf-8")
        blocks = re.findall(r"```text\n(.*?)\n```", document, re.S)
        self.assertEqual(len(blocks), 12)
        for index, card_id in enumerate(sorted(patch.CARD_IDS)):
            job, combination = divmod(index, 15)
            variant = combination // 5
            card = self.cards[str(card_id)][0]
            branches = self.skills[card[39]]
            first, second = patch.COMBINATIONS[combination][0].split("_")
            elements = dict(zip(patch.mod2.ATTRIBUTES, patch.mod2.ELEMENTS))
            example = blocks[job * 3 + variant]
            for token, value in (("〈双属性〉", elements[first] + elements[second]),
                                 ("〈第一属性〉", elements[first]), ("〈第二属性〉", elements[second]),
                                 ("〈第一防护属性〉", elements[patch.GUARDS[first]]),
                                 ("〈第二防护属性〉", elements[patch.GUARDS[second]])):
                example = example.replace(token, value)
            for level in (1, 80):
                with self.subTest(card=card_id, level=level):
                    expected = re.sub(r"\d{5,}(?=点)", lambda m: str(int(m[0]) * level // 80), example)

                    def render(text, primary, program):
                        def replace(match):
                            branch, within = divmod(int(match[1]), 50)
                            effect, parameter = divmod(within, 10)
                            role = self.roles[(program[branch] if branch else primary)[49]][effect]
                            return str(description_number(role, parameter, level))

                        return re.sub(r"\{(\d+)\}", replace, text).replace("<br>", "\n")

                    for branch in branches:
                        if branch[36] != "RANDOM":
                            self.assertEqual(render(branches[0][3], branch, branches), expected)
                    if card[44]:
                        call = self.skills[card[44]][0]
                        self.assertEqual(render(call[3], call, [call]), expected.split("\n━━祝福━━\n", 1)[1])


if __name__ == "__main__":
    unittest.main()
