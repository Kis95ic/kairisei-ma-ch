import csv
import importlib
import json
import os
from pathlib import Path
import re
import unittest

patch = importlib.import_module("Build-HolyKingDual9CPatch")
from test_card_mod2_patch import native_thumbnail_value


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

    def test_identity_cost_families_and_attributes(self):
        self.assertEqual({card["card_id"] for card in self.receipt["cards"]}, patch.CARD_IDS)
        rank = self.runtime["deck_rank_policy"]["cards"]
        templates = {card["card_id"]: card for card in self.runtime["card_templates"]}
        for index, card_id in enumerate(sorted(patch.CARD_IDS)):
            job, combination = divmod(index, 15)
            card = self.cards[str(card_id)][0]
            self.assertEqual(card[2], str(min(patch.CARD_IDS) + combination))
            self.assertEqual(card[3], str(min(patch.CARD_IDS) + job * 15))
            self.assertEqual(card[5], patch.NAME_PREFIX + patch.COMBINATIONS[combination][3])
            self.assertEqual(card[14], "4000")
            self.assertEqual(card[68], "20020014")
            self.assertEqual(card[44], str(98075020 + index * 100))
            self.assertEqual(card[43], str(98075060 + index * 100 + 2))
            normal = self.skills[card[38]][0]
            active_branches = self.skills[card[39]]
            active = active_branches[0]
            call = self.skills[card[44]][0]
            self.assertEqual((int(normal[14]), int(active[14]), int(call[14])), (9, 9, 0))
            self.assertEqual([int(branch[48]) for branch in active_branches], [0, 1])
            self.assertEqual(active_branches[1][36:38], ["RANDOM", "0"])
            self.assertEqual(active[11], patch.COMBINATIONS[combination][0])
            self.assertEqual(active[12], patch.JOBS[job])
            self.assertEqual(templates[card_id]["fusion_attributes"], sum(
                1 << patch.mod2.ATTRIBUTES.index(value)
                for value in patch.COMBINATIONS[combination][0].split("_")))
            group = next(group for group in self.runtime["card_group_profiles"]
                         if group["groupid"] == int(patch.mod2.HOLY_KING_TAG))
            self.assertIn(card_id, group["member_cardids"])
            self.assertIn(str(card_id), rank)
            self.assertEqual(self.receipt["cards"][index]["active_slots"], [5])
            self.assertTrue(all(1 <= len(self.roles[branch[49]]) <= 5
                                for branch in self.skills[card[39]] + self.skills[card[44]]))
            self.assertLessEqual(len(self.skills[card[39]]), 5)
            self.assertLessEqual(len(self.skills[card[44]]), 5)
            function = ("DEF_UP_BOOST", "DAMAGE_BOOST", "ATK_UP_BOOST", "ATK_BREAK_BOOST")[job]
            rates = ((200, 260, 370) if job != 1 else (140, 180, 270))
            for tier, skill_id in enumerate(map(int, card[41:44])):
                self.assertEqual(skill_id, int(card[43]) - 2 + tier)
                support = self.supports[str(skill_id)][0]
                roles = self.support_roles[support[49]]
                self.assertEqual([role[8] for role in roles], [function] * (1 if job == 1 else 2))
                self.assertTrue(all(role[25] == patch.COMBINATIONS[combination][0] for role in roles))
                value_column = 21 if job == 1 else 23
                self.assertTrue(all(int(role[value_column]) == rates[tier] for role in roles))

    def test_branch_effects_and_party_passives(self):
        for index, card_id in enumerate(sorted(patch.CARD_IDS)):
            job, combination = divmod(index, 15)
            card = self.cards[str(card_id)][0]
            active = self.skills[card[39]][0]
            functions = [role[8] for role in self.roles[active[49]]]
            if job == 0 and combination < 5:
                self.assertEqual(sum(role == "ATTACK_AA" for role in functions), 1)
                self.assertIn("ATK_OP_PIERCING", functions)
            if job == 1 and combination // 5 == 2:
                self.assertTrue(any(role[36] == "ENEMY_TRANCE_GAUGE_STATE"
                                    for role in self.skills[card[44]]))
            passive = self.passives[card[46]][0]
            passive_roles = self.support_roles[passive[49]]
            self.assertNotIn("队长", passive[3])
            self.assertNotIn("能量减少", passive[3])
            self.assertEqual(len(passive_roles), 4 if job == 0 else 5)
            self.assertEqual(passive_roles[0][8:10], ["DAMAGE_BOOST", "FRIEND_ALL"])
            self.assertEqual(int(passive_roles[0][21]), 80)
            self.assertEqual([(role[8], role[23], role[24]) for role in passive_roles[1:3]],
                             [("PARAM_LIMIT_BREAK_FIXED", "50000000", "0"),
                              ("PARAM_LIMIT_BREAK_FIXED", "50000000", "0")])
            if job == 0:
                self.assertEqual((passive_roles[3][8], passive_roles[3][25], passive_roles[3][23]),
                                 ("ATTR_DEF_DOWN_BOOST", "NULL", "500"))
            else:
                function = ("DEF_UP_BOOST", "ATK_BREAK_BOOST", "ATK_UP_BOOST")[job - 1]
                self.assertEqual([role[8] for role in passive_roles[3:]], [function, function])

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

    def test_all_twelve_level_80_descriptions(self):
        document = patch.SPEC_PATH.read_text(encoding="utf-8")
        blocks = re.findall(r"```text\n(.*?)\n```", document, re.S)
        self.assertEqual(len(blocks), 12)
        for job in range(4):
            for variant in range(3):
                card_id = min(patch.CARD_IDS) + job * 15 + variant * 5
                card = self.cards[str(card_id)][0]
                branches = self.skills[card[39]]
                self.assertEqual(len(branches), 2)

                def replace(match):
                    branch, within = divmod(int(match[1]), 50)
                    effect, parameter = divmod(within, 10)
                    role = self.roles[branches[branch][49]][effect]
                    return str(native_thumbnail_value(role, parameter, 80))

                active = re.sub(r"\{(\d+)\}", replace, branches[0][3])
                active = active.replace("<br>", "\n")
                combination = patch.COMBINATIONS[variant * 5][0].split("_")
                elements = dict(zip(patch.mod2.ATTRIBUTES, patch.mod2.ELEMENTS))
                rendered = blocks[job * 3 + variant]
                for token, value in (("〈双属性〉", elements[combination[0]] + elements[combination[1]]),
                                     ("〈第一属性〉", elements[combination[0]]),
                                     ("〈第二属性〉", elements[combination[1]]),
                                     ("〈第一防护属性〉", elements[patch.GUARDS[combination[0]]]),
                                     ("〈第二防护属性〉", elements[patch.GUARDS[combination[1]]])):
                    rendered = rendered.replace(token, value)
                self.assertEqual(active, rendered)


if __name__ == "__main__":
    unittest.main()
