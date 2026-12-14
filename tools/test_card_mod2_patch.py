import importlib
import json
import os
import re
from pathlib import Path
import unittest
from unittest.mock import Mock

patch = importlib.import_module("Build-CardMod2Patch")


def native_thumbnail_value(row,slot,level):
    fn=row[8]
    p=lambda i:int(row[20+i] or 0)
    if fn=="ATTACK_AA" and slot==1:return p(0)+p(1)*level//1000
    if fn in ("ATK_UP_FIXED","PARAM_LIMIT_BREAK_FIXED") and slot==1:
        return (p(3)+p(4)*level)*p(2)//1000
    if fn in ("ATK_UP_BY_SELF_PARAM","DEF_UP_BY_SELF_PARAM","ATK_BREAK_BY_SELF_PARAM") and slot==2:
        return p(5)*level
    if fn in ("ATTR_DEF_DOWN","ATTR_DEF_UP") and slot==2:return p(3)+p(4)*level//1000
    if fn=="ENCHANT" and slot==1:return p(1)*(p(2)+p(3)*level)//1000+p(4)*level
    if fn=="REGENERATE_FIXED" and slot==1:return p(1)+p(2)*level//1000
    if fn=="HEAL_FIXED" and slot==1:return p(0)+p(1)*level//1000
    if fn=="ATTACK_BARRIER_APPOINT_ATTR" and slot==3:return p(1)+p(2)*level
    if fn in ("COVERING","WEAKNESS") and slot==1:return (p(1)+p(2)*level)//10
    if fn=="ATTR_CUT_ATTACK" and slot==1:return (p(2)+p(3)*level)//10
    if fn=="BURST_GAUGE_QUICK_UP" and slot==1:return p(0)+p(1)*level
    raise AssertionError(f"Unsupported native parameter {fn}/{slot}")

class CardMod2SafetyTests(unittest.TestCase):
    def test_reviewed_scope_includes_all_sixty_cards(self):
        self.assertEqual(len(patch.CARD_IDS), 60)
        self.assertIn(10219001, patch.CARD_IDS)

    def test_replace_preserves_other_bytes_and_line_endings(self):
        raw = b"1,a,keep\r\n2,b,old\r\n3,c,keep"
        self.assertEqual(patch.replace_cards(raw, {2: ["2", "b", "new"]}, {2: ["2", "b", "old"]}),
                         b"1,a,keep\r\n2,b,new\r\n3,c,keep")

    def test_changed_or_duplicate_card_fails(self):
        for raw in [b"2,b,changed\n", b"2,b,old\n2,b,old\n", b"3,b,old\n"]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                patch.replace_cards(raw, {2: ["2", "b", "new"]}, {2: ["2", "b", "old"]})

    def test_growth_all_levels_and_multipliers(self):
        for maximum in (80,99):
            for target in (6000,10000,20000,30000,40000,50000,100000,240000,250000,350000,400000,450000,1000000,1200000):
                for multiplier in (1,2,3,5):
                    values=[patch.level_value(target,level,multiplier,max_level=maximum) for level in range(1,maximum+1)]
                    self.assertEqual(values[-1],target*multiplier)
                    self.assertEqual(values,sorted(values))
                    self.assertLess(values[0],target*multiplier//20)
                    for level,value in enumerate(values,1):
                        self.assertEqual(value,(target-target//maximum*(maximum-level))*multiplier)

    def test_distinct_series_level_caps(self):
        self.assertEqual(patch.level_value(100000,80,max_level=80),100000)
        self.assertEqual(patch.level_value(100000,80,max_level=99),80810)
        for maximum in (0,-1):
            with self.assertRaises(ValueError):patch.growth(100000,max_level=maximum)

    def test_native_description_templates(self):
        path=Path(__file__).resolve().parents[1]/"docs/CARD_MODDING_2.md"
        self.assertEqual(patch.sha(path.read_bytes()),patch.SPEC_SHA256)
        for family in range(12):
            for element,guard in zip(patch.ELEMENTS,("风","火","冰","暗","光")):
                active,passive,call=patch.descriptions(family,element,guard)
                self.assertTrue(active)
                self.assertTrue(passive)
                if family==3:
                    self.assertIn(f"己方全员/3回合/付与3枚对{guard}属性全护盾",active)
                    self.assertNotIn("每枚使",active)
                if family in (1, 3, 9, 10):
                    self.assertIn(
                        "自身/付与祝福(设置4回合)<br>━━祝福━━<br>【祝福对象/",
                        active,
                    )
                elif family == 5:
                    self.assertIn(
                        f"所选对象/付与1枚衍生卡<br>━━衍生卡:7能量/{element}/物理━━<br>",
                        active,
                    )
                else:
                    self.assertNotIn("━━", active)
                for text in (active,passive,call):
                    for forbidden in ("按99级标示","效果槽","出卡时：","@ELEMENT@","@GUARD@","@DOT@","原始能量"):
                        self.assertNotIn(forbidden,text)
                self.assertEqual(bool(call),family in (1,3,5,9,10))

    def test_support_ex_text_matches_native_single_and_dual_styles(self):
        self.assertEqual(
            patch.support_ex_description("DARK", "DAMAGE_BOOST", 27),
            "暗属性伤害27%上升",
        )
        self.assertEqual(
            patch.support_ex_description("DARK", "ATK_UP_BOOST", 20),
            "暗属性伤害上升效果20%上升",
        )
        self.assertEqual(
            patch.support_ex_description("DARK", "DEF_UP_BOOST", 20),
            "暗属性防御上升效果20%上升",
        )
        self.assertEqual(
            patch.support_ex_description("DARK", "ATK_BREAK_BOOST", 20),
            "暗属性伤害下降效果20%上升",
        )
        self.assertEqual(
            patch.support_ex_description("LIGHT_DARK", "DAMAGE_BOOST", 27),
            "光属性/暗属性伤害27%上升",
        )
        self.assertEqual(
            patch.support_ex_description("LIGHT_DARK", "ATK_UP_BOOST", 14),
            "光属性/暗属性伤害上升效果14%上升",
        )
        self.assertEqual(
            patch.support_ex_description("LIGHT_DARK", "DEF_UP_BOOST", 14),
            "光属性/暗属性防御上升效果14%上升",
        )
        self.assertEqual(
            patch.support_ex_description("LIGHT_DARK", "ATK_BREAK_BOOST", 14),
            "光属性/暗属性伤害下降效果14%上升",
        )

    def test_maximum_support_ex_keeps_native_wording(self):
        skill = [""] * 50
        skill[0], skill[3], skill[49] = "61010247", "暗属性伤害22%上升", "61010247"
        role = [""] * 33
        role[0], role[8], role[21], role[25], role[26] = (
            "61010247", "DAMAGE_BOOST", "220", "DARK", "ALL"
        )
        upgraded, upgraded_roles, percent = patch.upgrade_max_ex(skill, [role], 94000000)
        self.assertEqual(upgraded[3], "暗属性伤害27%上升")
        self.assertEqual((upgraded[0], upgraded[49], percent), ("94000000", "94000000", 27))
        self.assertEqual(upgraded_roles[0][21], "270")
        self.assertEqual((skill[3], role[21]), ("暗属性伤害22%上升", "220"))

    def test_native_limits_and_unknown_conditions(self):
        skill = [""] * 51
        skill[0], skill[5], skill[49] = "92000000", "1", "92000000"
        role = [""] * 33
        role[0], role[8] = "92000000", "ATTACK_AA"
        patch.validate_programs([skill] * 5, [role] * 5, set(), {"ATTACK_AA"})
        for skills, roles in [([skill] * 6, [role]), ([skill], [role] * 6)]:
            with self.assertRaises(ValueError):
                patch.validate_programs(skills, roles, set(), {"ATTACK_AA"})
        orphan = role.copy()
        orphan[0] = "92000070"
        with self.assertRaisesRegex(ValueError, "Unreferenced"):
            patch.validate_programs([skill], [role, orphan], set(), {"ATTACK_AA"})
        skill[36] = "CUSTOM_CONDITION"
        with self.assertRaisesRegex(ValueError, "Unknown client condition"):
            patch.validate_programs([skill], [role], set(), {"ATTACK_AA"})


@unittest.skipUnless(os.environ.get("CN602_CARD_MOD2_FINAL_SET"), "set CN602_CARD_MOD2_FINAL_SET for actual generated masters")
class GeneratedPatchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(os.environ["CN602_CARD_MOD2_FINAL_SET"])
        self.report = json.loads((self.root / "patch.json").read_text(encoding="utf-8"))

    def test_all_old_skill_bytes_and_inventory_hashes_preserved(self):
        manifest = json.loads((self.root / "resource-set.json").read_text(encoding="utf-8"))
        inventory = {r["path"]: r for r in manifest["files"]}
        for relative, entry in self.report["files"].items():
            before = (self.root / "backup" / relative).read_bytes()
            after = (self.root / relative).read_bytes()
            self.assertEqual(patch.sha(before), entry["before_sha256"])
            self.assertEqual(patch.sha(after), entry["after_sha256"])
            self.assertEqual(inventory[relative]["sha256"], patch.sha(after))
            self.assertEqual(inventory[relative]["bytes"], len(after))
            if Path(relative).name != "card.csv":
                self.assertTrue(after.startswith(before), relative)

    def test_only_approved_cards_and_fields_changed(self):
        relative = "_local/control/server/cn602-card-master/card.csv"
        before = (self.root / "backup" / relative).read_bytes()
        after = (self.root / relative).read_bytes()
        old = {int(r[0]): r for r in patch.read_rows(before) if r and r[0].isdigit()}
        new = {int(r[0]): r for r in patch.read_rows(after) if r and r[0].isdigit()}
        self.assertEqual(old.keys(), new.keys())
        changed = {key for key in old if old[key] != new[key]}
        self.assertEqual(changed, set(patch.CARD_IDS))
        for card in self.report["cards"]:
            card_id=card["card_id"];family=card["family"]
            expected={39,43,46}
            if family != 7:expected.add(38)
            if card["call_id"]:expected.add(44)
            if family in (1,2,4,5,7,8,10,11):
                self.assertEqual(new[card_id][68],"20020010")
                if old[card_id][68] != new[card_id][68]:expected.add(68)
            self.assertEqual({i for i in range(len(old[card_id])) if old[card_id][i]!=new[card_id][i]},expected)
        self.assertEqual(patch.replace_cards(after, {key: old[key] for key in changed},
                                           {key: new[key] for key in changed}), before)
        self.assertEqual(len(self.report["deferred_card_ids"]), 0)
        self.assertNotEqual(old[10219001], new[10219001])

    def test_ex_descriptions_and_rates_preserve_shared_originals(self):
        relative=Path("_local/control/server")
        card_path=relative/"cn602-card-master/card.csv"
        old_cards=patch.read_rows((self.root/"backup"/card_path).read_bytes())
        new_cards=patch.read_rows((self.root/card_path).read_bytes())
        base=relative/"cn602-battle-master"
        old_skills=patch.read_rows((self.root/"backup"/base/"support_skill.csv").read_bytes())
        old_roles=patch.read_rows((self.root/"backup"/base/"support_skill_role.csv").read_bytes())
        new_skills=patch.read_rows((self.root/base/"support_skill.csv").read_bytes())
        new_roles=patch.read_rows((self.root/base/"support_skill_role.csv").read_bytes())
        ex_ids = set()
        for item in self.report["cards"]:
            old=patch.unique_row(old_cards,item["card_id"])
            new=patch.unique_row(new_cards,item["card_id"])
            self.assertEqual(new[40],old[40])
            self.assertEqual(item["ex_skill_id"],int(new[43]))
            self.assertEqual(item["ex_source_skill_id"],int(old[43]))
            self.assertEqual(new[41:43], old[41:43])
            for tier, (original_id, new_id) in enumerate(zip(old[41:44], new[41:44])):
                original_skill = patch.unique_row(old_skills, original_id)
                baseline_roles = [r for r in old_roles if r[0] == original_skill[49]]
                if tier < 2:
                    self.assertEqual(original_id, new_id)
                    self.assertEqual(patch.unique_row(new_skills, new_id), original_skill)
                    self.assertEqual([r for r in new_roles if r[0] == original_skill[49]], baseline_roles)
                    continue
                self.assertNotEqual(original_id, new_id)
                new_skill = patch.unique_row(new_skills, new_id)
                cloned_roles = [r for r in new_roles if r[0] == new_skill[49]]
                function = baseline_roles[0][8]
                rate = int(baseline_roles[0][21 if function == "DAMAGE_BOOST" else 23]) + 50
                expected_skill = original_skill.copy()
                expected_skill[0] = expected_skill[49] = new_id
                old_rate = int(baseline_roles[0][21 if function == "DAMAGE_BOOST" else 23])
                old_text, new_text = f"{old_rate // 10}%上升", f"{rate // 10}%上升"
                self.assertEqual(expected_skill[3].count(old_text), 1)
                expected_skill[3] = expected_skill[3].replace(old_text, new_text)
                self.assertEqual(new_skill, expected_skill)
                self.assertEqual(patch.unique_row(new_skills, original_id), original_skill)
                self.assertEqual([r for r in new_roles if r[0] == original_skill[49]], baseline_roles)
                expected_roles = [row.copy() for row in baseline_roles]
                for row in expected_roles:
                    row[0] = new_id
                    row[21 if function == "DAMAGE_BOOST" else 23] = str(rate)
                self.assertEqual(cloned_roles, expected_roles)
                self.assertEqual(item["ex_max_percent"], rate // 10)
                ex_ids.add(new_id)
        self.assertEqual(len(ex_ids),20)
        for card in new_cards:
            if card and card[0].isdigit() and int(card[0]) not in patch.CARD_IDS:
                self.assertFalse(set(card[40:44]) & ex_ids)

    def test_native_text_parameters_and_lancelot_thumbnail(self):
        base=self.root/"_local/control/server/cn602-battle-master"
        skills=patch.read_rows((base/"skill_player.csv").read_bytes())
        passives=patch.read_rows((base/"support_skill.csv").read_bytes())
        roles=patch.read_rows((base/"skill_role_player.csv").read_bytes())
        skill_sets={}
        role_sets={}
        for row in skills: skill_sets.setdefault(row[0],[]).append(row)
        for row in roles: role_sets.setdefault(row[0],[]).append(row)
        passive_text={r[0]:r[3] for r in reversed(passives)}
        spec=(Path(__file__).resolve().parents[1]/"docs/CARD_MODDING_2.md").read_text(encoding="utf-8")
        samples=spec.split("## 游戏内描述（火属性99级示例）",1)[1]
        sample_blocks=re.findall(r"```text\n(.*?)\n```",samples,re.S)
        self.assertEqual(len(sample_blocks),24)
        # Reviewed offsets/increments, independent of the builder's growth helper.
        curves={
            0:{21:(45,4545),12:(21,12121)},
            1:{2:(24,2424),11:(24,2424),212:(0,60)},
            2:{1:(5,505),21:(5,505)},
            3:{22:(0,506)},
            4:{11:(40,4040),61:(120,12120),22:(4,404),72:(12,1212)},
            5:{12:(0,506),112:(0,506)},
            6:{12:(0,506)},
            7:{21:(45,4545),12:(21,12121)},
            8:{1:(5,505),11:(40,4040),22:(40,4040)},
            9:{1:(10,1010),11:(10,1010)},
            10:{2:(0,506),22:(0,506),51:(10,1010),81:(10,1010)},
            11:{1:(20,2020),121:(21,12121)},
        }
        def render(branches,text,level):
            def replace(match):
                index=int(match[1]); branch,within=divmod(index,50); role,slot=divmod(within,10)
                self.assertLess(branch,len(branches))
                selected=role_sets[branches[branch][49]]
                self.assertLess(role,len(selected))
                value=native_thumbnail_value(selected[role],slot,level)
                self.assertGreater(value,0)
                return str(value)
            return re.sub(r"\{(\d+)\}",replace,text).replace("<br>","\n")
        for item in self.report["cards"]:
            family=item["family"]
            branches=skill_sets[str(item["skill_id"])]
            self.assertLessEqual(len(branches),5)
            text=branches[0][3]
            for level in range(1,100):
                rendered=render(branches,text,level)
                self.assertNotRegex(rendered,r"\{\d+\}")
                for index,(offset,step) in curves.get(family,{}).items():
                    branch,within=divmod(index,50)
                    role,slot=divmod(within,10)
                    self.assertEqual(native_thumbnail_value(role_sets[branches[branch][49]][role],slot,level),offset+step*level)
            element=patch.ELEMENTS[patch.ATTRIBUTES.index(item["attribute"])]
            guard=patch.ELEMENTS[patch.ATTRIBUTES.index(patch.GUARDS[patch.ATTRIBUTES.index(item["attribute"])])]
            expected=sample_blocks[family*2].replace("火","@E@").replace("风","@G@").replace("@E@",element).replace("@G@",guard)
            if family in (1,6):
                dot_name=("燃烧","冰冻","裂风","感电","中毒")[patch.ELEMENTS.index(element)]
                expected=expected.replace("燃烧伤害", "毒伤害" if dot_name == "中毒" else f"{dot_name}伤害")
                expected=expected.replace("燃烧效果", f"{dot_name}效果")
            self.assertEqual(render(branches,text,99),expected)
            expected_passive=sample_blocks[family*2+1].replace("火","@E@").replace("风","@G@").replace("@E@",element).replace("@G@",guard)
            self.assertEqual(passive_text[str(item["passive_id"])].replace("<br>","\n"),expected_passive)
            if family==1:
                self.assertEqual(branches[0][4:6],["2","1"])
                for level,want in ((1,2448),(80,193944),(99,240000)):
                    self.assertEqual(native_thumbnail_value(role_sets[branches[0][49]][0],int(branches[0][4]),level),want)
                for branch in branches[:2]:
                    resist,enchant=role_sets[branch[49]][:2]
                    for level in range(1,100):
                        self.assertEqual(native_thumbnail_value(enchant,1,level),native_thumbnail_value(resist,2,level))
            if item["call_id"]:
                call=skill_sets[str(item["call_id"])]
                for level in (1,50,80,99): render(call,call[0][3],level)
                if family in patch.DISPLAY_CALL_FAMILIES:
                    display=branches[-1]
                    self.assertEqual(display[36:38],["RANDOM","0"])
                    self.assertEqual([r[8:31] for r in role_sets[display[49]]],
                                     [r[8:31] for r in role_sets[call[0][49]]])

    def test_all_thumbnail_sources_types_and_values(self):
        base=self.root/"_local/control/server/cn602-battle-master"
        skills={}
        roles={}
        for row in patch.read_rows((base/"skill_player.csv").read_bytes()):skills.setdefault(row[0],[]).append(row)
        for row in patch.read_rows((base/"skill_role_player.csv").read_bytes()):roles.setdefault(row[0],[]).append(row)
        # Explicit native display policy and reviewed deck values at 1, 80, 99.
        expected=[
            ("ATTACK","ATTACK_AA",21,3,(4590,363645,450000)),
            ("PARAM_DOWN","ATTR_DEF_DOWN",2,1,(2448,193944,240000)),
            ("PARAM_UP","PARAM_LIMIT_BREAK_FIXED",21,3,(510,40405,50000)),
            ("PER_SUCCESS","COVERING",1,1,(90,90,90)),
            ("PER_SUCCESS","ATTR_CUT_ATTACK",1,1,(30,30,30)),
            ("PER_SUCCESS","BURST_GAUGE_QUICK_UP",1,1,(30,30,30)),
            ("PER_SUCCESS","WEAKNESS",1,1,(120,120,120)),
            ("ATTACK","ATTACK_AA",21,3,(4590,363645,450000)),
            ("PARAM_UP","PARAM_LIMIT_BREAK_FIXED",1,1,(510,40405,50000)),
            ("REGENERATE","REGENERATE_FIXED",1,1,(1020,80810,100000)),
            ("PARAM_UP","ATK_UP_BY_SELF_PARAM",2,1,(506,40480,50094)),
            ("PER_SUCCESS","BURST_GAUGE_QUICK_UP",11,2,(30,30,30)),
        ]
        calls={
            1:("ATTACK","ATTACK_AA",(1020,80810,100000)),
            3:("PER_SUCCESS","BURST_GAUGE_QUICK_UP",(30,30,30)),
            5:("ATTACK","ATTACK_AA",(3570,282835,350000)),
            9:("PARAM_UP","ATK_UP_FIXED",(1020,80810,100000)),
            10:("HEAL","HEAL_FIXED",(1020,80810,100000)),
        }
        for card in self.report["cards"]:
            family=card["family"]
            branches=skills[str(card["skill_id"])]
            first=branches[0]
            kind,function,index,role_no,values=expected[family]
            self.assertEqual((first[7],int(first[4]),int(first[5])),(kind,index,role_no))
            self.assertEqual(first[36:48],[""]*12,"Deck preview must start with the unconditional branch")
            if family==11:
                self.assertEqual(first[3].partition("<br>")[0],"己方全员/圣剑解放增加30%")
            role_index,slot=divmod(index,10)
            primary=roles[first[49]][role_index]
            self.assertEqual(primary[8],function)
            for level,want in zip((1,80,99),values):
                self.assertEqual(native_thumbnail_value(primary,slot,level),want)
            for branch in branches[:len(patch.EXPECTED_SLOTS[family])]:
                selected=roles[branch[49]][int(branch[5])-1]
                self.assertEqual(selected[8],function,"Battle preview selected a different effect")
            if card["call_id"]:
                call=skills[str(card["call_id"])][0]
                kind,function,values=calls[family]
                self.assertEqual((call[7],call[4],call[5]),(kind,"1","1"))
                primary=roles[call[49]][0]
                self.assertEqual(primary[8],function)
                for level,want in zip((1,80,99),values):
                    self.assertEqual(native_thumbnail_value(primary,1,level),want)

    def test_replacement_passives_have_no_leader_discounts(self):
        base=self.root/"_local/control/server/cn602-battle-master"
        skills=patch.read_rows((base/"support_skill.csv").read_bytes())
        roles=patch.read_rows((base/"support_skill_role.csv").read_bytes())
        expected={2:("ATK_UP_BOOST",("ATK","INT")),4:("DEF_UP_BOOST",("DEF","MDEF")),8:("ATK_BREAK_BOOST",("ATK","INT"))}
        for item in self.report["cards"]:
            family=item["family"]
            if family not in (2,4,8,11):continue
            branches=[r for r in skills if r[0]==str(item["passive_id"])]
            self.assertEqual(len(branches),2)
            for strong,branch in enumerate(branches):
                self.assertNotIn("OWNER_CARD_DECK_INDEX",branch[36:48])
                selected=[r for r in roles if r[0]==branch[49]]
                self.assertNotIn("NEED_COST_DOWN",{r[8] for r in selected})
                self.assertEqual(len(selected),5 if strong else {2:3,4:4,8:3,11:3}[family])
                if family==11:
                    damage=[r for r in selected if r[8]=="DAMAGE_BOOST"]
                    self.assertEqual(len(damage),1)
                    self.assertEqual(damage[0][9],"FRIEND_ALL")
                    self.assertEqual(damage[0][20:27],["99","150","0","0","0",item["attribute"],"ALL"])
                    hp=[r for r in selected if r[8]=="ATK_UP_FIXED" and r[21]=="MAX_HP"]
                    self.assertEqual(len(hp),1)
                    gauge=[r for r in selected if r[8]=="BURST_GAUGE_QUICK_UP"]
                    self.assertEqual(len(gauge),1)
                    for effect,amount in ((hp[0],12000),(gauge[0],15)):
                        self.assertEqual(effect[9],"FRIEND_ALL")
                        for level in (1,50,99):self.assertEqual(native_thumbnail_value(effect,1,level),amount)
                    cuts=[r for r in selected if r[8]=="ATK_BREAK_CUT"]
                    self.assertEqual({r[25] for r in cuts},{"ATK","INT"} if strong else set())
                    for cut in cuts:
                        self.assertEqual((cut[9],cut[23]),("FRIEND_ALL","150"))
                else:
                    fn,params=expected[family]
                    boosts=[r for r in selected if r[8]==fn]
                    self.assertEqual({r[26] for r in boosts},set(params))
                    for boost in boosts:
                        self.assertEqual(boost[9],"SELF" if family==2 and not strong else "FRIEND_ALL")
                        self.assertEqual(boost[23],"200" if strong else "100")
                        self.assertEqual(boost[25],item["attribute"])

    def test_normal_costs_are_cloned_without_changing_shared_skills(self):
        relative=Path("_local/control/server")
        cards=patch.read_rows((self.root/relative/"cn602-card-master/card.csv").read_bytes())
        old_cards=patch.read_rows((self.root/"backup"/relative/"cn602-card-master/card.csv").read_bytes())
        skills=patch.read_rows((self.root/relative/"cn602-battle-master/skill_player.csv").read_bytes())
        old_skills=patch.read_rows((self.root/"backup"/relative/"cn602-battle-master/skill_player.csv").read_bytes())
        for item in self.report["cards"]:
            family=item["family"];card=patch.unique_row(cards,item["card_id"])
            for active in (r for r in skills if r[0]==card[39]):self.assertEqual(int(active[14]),patch.COSTS[family])
            old=patch.unique_row(old_cards,item["card_id"])
            normal=patch.unique_row(skills,card[38]);original=patch.unique_row(old_skills,old[38])
            self.assertNotIn("初始抽牌", normal[3])
            self.assertEqual(card[38] != old[38], family != 7)
            self.assertEqual(patch.unique_row(skills,old[38]),original)
            expected=original.copy();expected[0]=expected[49]=normal[0]
            expected[14] = original[14] if family in (0, 7) else str(patch.COSTS[family])
            expected[3] = (original[3].removesuffix("<br>初始抽牌")
                           .replace("全防御提升{1}点", "提升{1}点全防御")
                           .replace("魔法伤害提升{1}点", "提升{1}点魔法伤害"))
            self.assertEqual(normal,expected)

    def test_attack_calls_preserve_native_physical_animation_and_priority(self):
        relative=Path("_local/control/server/cn602-battle-master")
        skills=patch.read_rows((self.root/relative/"skill_player.csv").read_bytes())
        roles=patch.read_rows((self.root/relative/"skill_role_player.csv").read_bytes())
        old_cards=patch.read_rows((self.root/"backup/_local/control/server/cn602-card-master/card.csv").read_bytes())
        old_skills=patch.read_rows((self.root/"backup"/relative/"skill_player.csv").read_bytes())
        old_roles=patch.read_rows((self.root/"backup"/relative/"skill_role_player.csv").read_bytes())
        for item in self.report["cards"]:
            if item["family"] not in (1,5):continue
            with self.subTest(card=item["card_id"]):
                element=patch.ATTRIBUTES.index(item["attribute"])
                original_card=patch.unique_row(old_cards,11001210+element)
                native=next(r for r in old_skills if r[0]==original_card[44])
                native_visual=next(r for r in old_roles if r[0]==native[49])
                call=patch.unique_row(skills,item["call_id"])
                call_roles=[r for r in roles if r[0]==call[49]]
                self.assertEqual((call[7],call[10],call[13],call[19]),("ATTACK","ATTACK","PHYSICS","ENEMY_ALL"))
                self.assertEqual(call[15:17],native[15:17])
                self.assertEqual(call[14],"7" if item["family"]==5 else "0")
                self.assertEqual(call_roles[0][8:10],["ATTACK_AA","ENEMY_ALL"])
                self.assertEqual(call_roles[0][1:8],native_visual[1:8])
                self.assertIn("slash",call_roles[0][1])
                self.assertEqual(call_roles[0][25:29],["ATK","150",item["attribute"],"PHYSICS"])

    def test_cost_four_and_nine_passives_and_heat_cost_attack_branches(self):
        base=self.root/"_local/control/server/cn602-battle-master"
        skills=patch.read_rows((base/"skill_player.csv").read_bytes())
        passives=patch.read_rows((base/"support_skill.csv").read_bytes())
        roles=patch.read_rows((base/"support_skill_role.csv").read_bytes())
        for item in self.report["cards"]:
            family=item["family"]
            if family in (0,5,6,9):
                branches=[s for s in passives if s[0]==str(item["passive_id"])]
                self.assertEqual(len(branches),2)
                for branch in branches:
                    selected=[r for r in roles if r[0]==branch[49]]
                    discount=[r for r in selected if r[8]=="NEED_COST_DOWN" and r[21]=="1"]
                    self.assertEqual(len(discount),1)
                    self.assertEqual(discount[0][9],"SELF")
                    self.assertEqual(discount[0][20:29],["99","1","ALL","NULL","NULL","0","4","0","0"])
                    self.assertNotIn("OWNER_CARD_DECK_INDEX",[branch[36],branch[42]])
                    if family in (5,6):
                        self.assertFalse(any(r[8]=="ATK_UP_FIXED" for r in selected))
                    if family in (6,9):
                        self.assertEqual(sum(r[8]=="BEGINNING_DRAW" for r in selected),1)
            if family in (0,5,6,7,9):
                for branch in (s for s in passives if s[0]==str(item["passive_id"])):
                    extra=[r for r in roles if r[0]==branch[49] and r[8]=="NEED_COST_DOWN" and r[21]=="2"]
                    has_extra=family in (5,6,9) or (family==0 and branch[48]=="1")
                    expected=[["99","2","ALL","NULL","NULL","0","9","0","0"]] if has_extra else []
                    self.assertEqual([r[20:29] for r in extra],expected)
                    self.assertTrue(all(r[9]=="SELF" for r in extra))
            if family in (0,7):
                branches=[s for s in skills if s[0]==str(item["skill_id"])]
                self.assertEqual(len(branches),4)
                for mask,branch in enumerate(branches):
                    conditions=[branch[o] for o in (36,42) if branch[o]]
                    self.assertEqual(conditions,(["SELF_PLAY_COST_TOTAL"] if mask&1 else [])+
                                     (["ENEMY_TRANCE_GAUGE_STATE"] if mask&2 else []))
                    for offset in (36,42):
                        if branch[offset]=="SELF_PLAY_COST_TOTAL":self.assertEqual(branch[offset+1:offset+3],["15","0"])
                        if branch[offset]=="ENEMY_TRANCE_GAUGE_STATE":self.assertEqual(branch[offset+1],"TRANCE")

    def test_attack_chain_is_one_hundred_and_original_critical_is_preserved(self):
        base = self.root / "_local/control/server/cn602-battle-master"
        old_skills = patch.read_rows((self.root / "backup/_local/control/server/cn602-battle-master/skill_player.csv").read_bytes())
        roles = patch.read_rows((base / "skill_role_player.csv").read_bytes())
        old_cards=patch.read_rows((self.root / "backup/_local/control/server/cn602-card-master/card.csv").read_bytes())
        for item in self.report["cards"]:
            if not (10219001 <= item["card_id"] <= 10219005 or 10219031 <= item["card_id"] <= 10219035):
                continue
            old_id = patch.unique_row(old_cards,item["card_id"])[39]
            old_role_id = next(r[49] for r in old_skills if r[0] == old_id)
            old_attack = next(r for r in roles if r[0] == old_role_id and r[8] == "ATTACK_AA")
            for variant in range(4):
                attack = next(r for r in roles if r[0] == str(item["skill_id"] + variant) and r[8] == "ATTACK_AA")
                self.assertEqual(attack[30], "100")
                self.assertEqual(attack[26], old_attack[26])

    def test_tristan_any_card_tiers_and_three_turn_counted_boosts(self):
        base=self.root/"_local/control/server/cn602-battle-master"
        skills={};roles={}
        for row in patch.read_rows((base/"skill_player.csv").read_bytes()):skills.setdefault(row[0],[]).append(row)
        for row in patch.read_rows((base/"skill_role_player.csv").read_bytes()):roles.setdefault(row[0],[]).append(row)
        for item in self.report["cards"]:
            family=item["family"];branches=skills[str(item["skill_id"])]
            if family==3:
                self.assertEqual(len(branches),2)
                for i,branch in enumerate(branches):
                    buffs=[r for r in roles[branch[49]] if r[8]=="DEF_UP_BY_SELF_PARAM"]
                    self.assertEqual([r[23] for r in buffs],[("150","210")[i]]*2)
                    if i:self.assertEqual(branch[36:41],["SELF_PLAY_COST_NUM","0","0",str(i+1),"0"])
                self.assertEqual(skills[str(item["call_id"])][0][28:36],
                                 ["ENEMY_ACTION_END","4","SELF_PLAY_COST_NUM","0","0","2","0",""])
            programs=[]
            if family==3:
                programs=[(s,{"PHYSICS","MAGIC"}) for s in skills[str(item["call_id"])]]
            elif family==5:
                programs=[(branches[0],{"PHYSICS","MAGIC"}),(branches[1],{"PHYSICS"}),
                          (skills[str(item["call_id"])][0],{"PHYSICS","MAGIC"})]
            elif family==11:
                programs=[(branches[1],{"PHYSICS","MAGIC"})]
            for program,kinds in programs:
                boosts=[r for r in roles[program[49]] if r[8]=="DAMAGE_BOOST_COUNT2"]
                self.assertEqual(len(boosts),len(kinds))
                self.assertEqual({r[25] for r in boosts},kinds)
                for boost in boosts:self.assertEqual(boost[20:25],["3","10","200","0",item["attribute"]])


if __name__ == "__main__":
    unittest.main()
