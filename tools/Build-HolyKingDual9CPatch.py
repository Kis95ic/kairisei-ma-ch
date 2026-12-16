"""Append the sixty Holy King dual-attribute 9C cards to the 80-card set."""
import argparse
import copy
import importlib
import json
import re
import shutil
from pathlib import Path

mod2 = importlib.import_module("Build-CardMod2Patch")
sanqian = importlib.import_module("Build-HolyKingSanqianPatch")
require, sha = mod2.require, mod2.sha
read_rows = mod2.read_rows
append_rows, grouped = sanqian.append_rows, sanqian.grouped

KIND = "holy-king-dual-9c"
SPEC_PATH = Path(__file__).resolve().parents[1] / "docs/HOLY_KING_DUAL_9C.md"
NAME_PREFIX = "圣王型 "
CARD_IDS = set(range(99873021, 99873081))
JOBS, MAX_LEVEL, TABLE_FOLDERS = sanqian.JOBS, sanqian.MAX_LEVEL, sanqian.TABLE_FOLDERS
COMBINATIONS = (
    ("LIGHT_DARK", "光", "暗", "佣兵亚瑟（私装）", 10149033),
    ("ICE_LIGHT", "冰", "光", "佣兵亚瑟（白恋）", 10215065),
    ("WIND_DARK", "风", "暗", "佣兵亚瑟（新春）", 10218101),
    ("FIRE_ICE", "火", "冰", "佣兵＆歌姬亚瑟（新春）", 10222180),
    ("FIRE_WIND", "火", "风", "亚瑟们-Boys-", 10211001),
    ("WIND_LIGHT", "风", "光", "乌莎哈-恶梦-", 10186004),
    ("FIRE_LIGHT", "火", "光", "乌莎哈-战姬-", 10261005),
    ("ICE_DARK", "冰", "暗", "法莎莉雅", 10212089),
    ("FIRE_DARK", "火", "暗", "橄榄石", 10212105),
    ("ICE_WIND", "冰", "风", "黑翼的芬瓦尔", 10174073),
    ("LIGHT_DARK", "光", "暗", "妮妙", 10255001),
    ("ICE_LIGHT", "冰", "光", "贝托尔", 10200010),
    ("WIND_DARK", "风", "暗", "盗贼＆歌姬亚瑟", 10164052),
    ("FIRE_ICE", "火", "冰", "歌姬亚瑟（纳凉）", 10222103),
    ("FIRE_WIND", "火", "风", "歌姬亚瑟（花月）", 10210068),
)
GUARDS = {"FIRE": "WIND", "ICE": "FIRE", "WIND": "ICE", "LIGHT": "DARK", "DARK": "LIGHT"}
WEAKNESS_TARGETS = (
    ("FIRE", "ICE", "FREEZE"),
    ("ICE", "WIND", "BLEED"),
    ("WIND", "FIRE", "BURN"),
    ("LIGHT", "DARK", "POISON"),
    ("DARK", "LIGHT", "ELECTRIC"),
)
WEAKNESS_SKILLS = {(0, 2), (2, 1), (2, 2), (3, 1)}
# Native dual-attribute skill IDs by job and A/B/C. A blessing attacks independently
# of its parent, including on the Millionaire defense and Thief jamming cards.
NORMAL_ATTACK_SKILL = "10201031"  # Mercenary dual-attribute physical normal attack.
ACTIVE_ATTACK_SKILLS = {
    "MERCENARY": ("11101732", "11115522", "11109072"),
    "MILLIONAIRE": ("12102412", "12102032", None),
    "THIEF": ("13206012", "13208572", None),
    "SINGER": ("14201682", "10201641", None),
}
BLESSING_ATTACK_SKILLS = {
    "MERCENARY": ("11115862", "11115862", "11112092"),
    "MILLIONAIRE": ("12103202", "12103202", "12103202"),
    "THIEF": ("13208342", "13208342", "13207682"),
    "SINGER": ("14202072", "14202072", None),
}


def level_growth(value):
    return mod2.growth(value, max_level=MAX_LEVEL)


def description_value(role):
    """Return the native description index and the base and growth it formats."""
    function = role[8]

    def param(index):
        return int(role[20 + index])

    if function in {"ATTACK_AA", "HEAL_FIXED"}:
        return 1, param(0), param(1) // 1000
    if function == "PARAM_LIMIT_BREAK_FIXED":
        return 1, param(3) // 1000, param(4) // 1000
    if function in {"ATK_UP_BY_SELF_PARAM", "DEF_UP_BY_SELF_PARAM", "ATK_BREAK_BY_SELF_PARAM"}:
        return 2, 0, param(5)
    if function == "ENCHANT":
        return 1, param(1), param(4)
    if function in {"ATTR_DEF_UP", "ATTR_DEF_DOWN", *(row[2] for row in WEAKNESS_TARGETS)}:
        return 2, param(3), param(4) // 1000
    return None


def description(examples, job, variant, attribute, active, blessing):
    first, second = attribute.split("_")
    elements = dict(zip(mod2.ATTRIBUTES, mod2.ELEMENTS))
    text = examples[job * 3 + variant]
    for token, value in {
        "〈双属性〉": elements[first] + elements[second],
        "〈第一属性〉": elements[first],
        "〈第二属性〉": elements[second],
        "〈第一防护属性〉": elements[GUARDS[first]],
        "〈第二防护属性〉": elements[GUARDS[second]],
    }.items():
        text = text.replace(token, value)

    def render(section, roles):
        for index, role in enumerate(roles):
            sample = description_value(role)
            if sample:
                parameter, base, growth = sample
                value = base + growth * MAX_LEVEL
                section = section.replace(f"{value}点", f"{{{index * 10 + parameter}}}点", 1)
        require(not re.search(r"\d{5,}点", section), "Missing level-dependent description parameter")
        return section.replace("\n", "<br>")

    main, _, call = text.partition("\n━━祝福━━\n")
    require(bool(call) == bool(blessing), "Description and CALL disagree")
    return render(main, active), render(call, blessing)


def inline_bless_description(call_text, blessing, active_branches):
    # Original 11110942 and 13206172 use BLESS p3–p6 and description indices 7–8.
    references = list(dict.fromkeys(re.findall(r"\{(\d+)\}", call_text)))
    require(len(references) <= 2, "Too many native BLESS display values")
    parameters = []
    for reference in references:
        index, parameter = divmod(int(reference), 10)
        display, base, growth = description_value(blessing[index])
        require(parameter == display, "Unexpected CALL display parameter")
        parameters.extend((str(base), str(growth)))
    for roles, _ in active_branches:
        require(roles[-1][8] == "BLESS", "Expected BLESS at the end of active roles")
        roles[-1][23:23 + len(parameters)] = parameters
    offset = (len(active_branches[0][0]) - 1) * 10
    return re.sub(r"\{(\d+)\}", lambda m: f"{{{offset + 7 + references.index(m[1])}}}", call_text)


def effects_for(job, variant, attribute, templates):
    def role(function, target, *parameters, chain=0):
        return mod2.role(templates[function], function, target, *parameters, chain=chain)

    def attack(kind, target, chain):
        start, growth = level_growth(450000)
        source = "ATK" if kind == "PHYSICS" else "INT"
        return role("ATTACK_AA", target, start, growth * 1000, 20000, 0, 7,
                    source, sanqian.ATTACK_CRITICAL, attribute, kind, chain=chain)

    def limit(parameter):
        start, growth = level_growth(100000)
        return role("PARAM_LIMIT_BREAK_FIXED", "FRIEND_ALL", 3, parameter, 1,
                    start * 1000, growth * 1000, 0)

    def scaled_pair(function, target, parameters, source="HP", rate=500):
        return [role(function, target, 3, parameter, source, rate, 0, 30000 // MAX_LEVEL, 0)
                for parameter in parameters]

    def resistance(function, target, attributes, amount):
        start, growth = level_growth(amount)
        return [role(function, target, 3, 0, 0, start, growth * 1000, element)
                for element in attributes]

    elements = attribute.split("_")
    down = resistance("ATTR_DEF_DOWN", "ENEMY_ALL", elements, 1200000)
    guard = resistance("ATTR_DEF_UP", "FRIEND_ALL", [GUARDS[e] for e in elements], 120000)
    attacks = ("ATK", "INT")
    defense = scaled_pair("DEF_UP_BY_SELF_PARAM", "FRIEND_ALL", ("DEF", "MDEF"))
    debuff = scaled_pair("ATK_BREAK_BY_SELF_PARAM", "ENEMY_ALL", attacks)
    magic_debuff = scaled_pair("ATK_BREAK_BY_SELF_PARAM", "ENEMY_ALL", attacks, "INT", 150)
    support = scaled_pair("ATK_UP_BY_SELF_PARAM", "FRIEND_ALL", attacks)
    bless_support = scaled_pair("ATK_UP_BY_SELF_PARAM", "FRIEND_ALL", attacks, rate=250)
    physical_limit = limit("ATK")
    double_limit = [physical_limit, limit("INT")]
    draw = role("DEAL_BONUS", "FRIEND_ALL", 4)
    gauge = role("BURST_GAUGE_QUICK_UP", "FRIEND_ALL", 30, 0)
    heat = mod2.heat_reduction(templates)
    heal_base, heal_growth = level_growth(200000)
    heal = role("HEAL_FIXED", "FRIEND_ALL", heal_base, heal_growth * 1000, 0, 0, "MND")
    critical = role("CRITICAL_DAMAGE_BOOST", "FRIEND_ALL", 2, 150)
    singer_gauge = role("BURST_GAUGE_QUICK_UP", "FRIEND_ALL", 50, 0)
    mark = role("WEAKNESS", "SELECT", 3, 1200, 0)
    has_blessing = (job, variant) != (3, 2)

    def main_effects(weakness, dot):
        weak_down = resistance("ATTR_DEF_DOWN", "ENEMY_ALL", [weakness], 1200000)
        enchant = role("ENCHANT", "FRIEND_ALL", 3, 0, 1000, 0, 15000, weakness)
        ailment = role(dot, "ENEMY_ALL", 3, 100, 0, 0, 375000, 16000, 0, "INT")
        return (
            (double_limit, down, [enchant] + weak_down),
            (defense + [draw], down + [draw], defense + [gauge, draw]),
            (magic_debuff, [ailment], [mark] + debuff + [ailment]),
            (double_limit + [heal], weak_down + [enchant, singer_gauge], [heal] + support + [critical, singer_gauge]),
        )[job][variant]

    kind = "PHYSICS" if job == 1 or (job == 0 and variant == 2) else "MAGIC"
    piercing = job == 0 or (job == 2 and variant != 2)
    if variant != 2 or job == 0:
        target = "ENEMY_ALL" if variant == 0 else "ENEMY_ONE"
        category = ("ATTACK", "ATTACK" if kind == "PHYSICS" else "SORCERY", kind)
        operators = [role("ATK_OP_PIERCING", "SELECT", 100, 0)] if piercing else []
        opening = operators + [attack(kind, "SELECT", 100 if piercing else 20)]
    else:
        target, category = (
            (None, None), ("USER_ALL", ("DEF_UP", "DEFENSE", "PHYSICS")),
            ("ENEMY_ONE", ("PER_SUCCESS", "JAMMING", "MAGIC")),
            ("USER_ALL", ("HEAL", "RECOVERY", "MAGIC")),
        )[job]
        opening = []
    targets = WEAKNESS_TARGETS if (job, variant) in WEAKNESS_SKILLS else WEAKNESS_TARGETS[:1]
    active_branches = []
    for index, (enemy, weakness, dot) in enumerate(targets):
        payload = opening + main_effects(weakness, dot)
        if has_blessing:
            payload.append(role("BLESS", "SELF", 4, 0, 1))
        active_branches.append((payload, [("TARGET_ATTR", enemy)] if index else []))

    call_effects = (
        (bless_support, double_limit, bless_support),
        (guard, defense, double_limit),
        (bless_support, double_limit, down),
        (support, double_limit, []),
    )[job][variant]
    blessing = [attack(kind, "ENEMY_ALL", 20)] + call_effects + [gauge, heat] if has_blessing else []
    count = 4 if (job, variant) == (2, 1) else 5
    require(all(len(roles) == count for roles, _ in active_branches) and len(blessing) in {0, 5},
            f"Unexpected slots for {JOBS[job]} {'ABC'[variant]}")
    return active_branches, blessing, target, category, kind

def build(source, output, asset_map_path=None):
    source, output = source.resolve(), output.resolve()
    require(not output.exists() and not output.is_relative_to(source) and not source.is_relative_to(output),
            "Output must be new and outside source")
    parent = json.loads((source / "patch.json").read_text(encoding="utf-8"))
    spec = SPEC_PATH.read_bytes()
    examples = re.findall(r"```text\n(.*?)\n```", spec.decode("utf-8").replace("\r\n", "\n"), re.S)
    require(len(examples) == 12, "Expected twelve descriptions in the design document")
    require(parent.get("schema") == 3 and parent.get("kind") == sanqian.KIND and
            {card["card_id"] for card in parent["cards"]} == sanqian.CARD_IDS and
            sanqian.matches_spec_sha256(parent.get("spec_sha256"), sha(sanqian.SPEC_PATH.read_bytes())),
            "Expected the final twenty-card Sanqian master")
    require(set(parent["new_ids"]) <= set(range(98073000, 98075000)), "Unexpected Sanqian skill ID range")

    manifest_raw = (source / "resource-set.json").read_bytes()
    manifest = json.loads(manifest_raw)
    inventory = {entry["path"]: entry for entry in manifest["files"]}
    card_path = Path(manifest["entrypoints"]["cn-combat-card-master"])
    battle_path = Path(manifest["entrypoints"]["cn-combat-master-root"])
    role_rules_path = battle_path / "skill_role_param_rule.csv"
    require(not role_rules_path.is_absolute() and ".." not in role_rules_path.parts and
            (source / role_rules_path).resolve().is_relative_to(source), "Unsafe role-rule path")
    runtime_path = Path(manifest["entrypoints"]["cn-card-master"])
    paths = {name: (card_path.parent if folder == "cn602-card-master" else battle_path) / name
             for name, folder in TABLE_FOLDERS.items()}
    paths["runtime"] = runtime_path
    originals = {}
    for name, relative in paths.items():
        require(not relative.is_absolute() and ".." not in relative.parts and
                (source / relative).resolve().is_relative_to(source), "Unsafe resource path")
        raw = (source / relative).read_bytes()
        require(relative.as_posix() in inventory and sha(raw) == inventory[relative.as_posix()]["sha256"] and
                len(raw) == inventory[relative.as_posix()]["bytes"], f"Baseline checksum mismatch: {name}")
        require(parent["files"][relative.as_posix()]["after_sha256"] == sha(raw),
                f"Unreviewed 80-card baseline: {name}")
        originals[name] = raw

    tables = {name: read_rows(raw) for name, raw in originals.items() if name != "runtime"}
    rule_relative = role_rules_path.as_posix()
    rule_raw = (source / role_rules_path).read_bytes()
    require(rule_relative in inventory and sha(rule_raw) == inventory[rule_relative]["sha256"],
            "Role parameter rules differ from their resource manifest")
    attribute_slots = {
        row[0]: [index for index, name in enumerate(row[3:13]) if name == "ATTR"]
        for row in read_rows(rule_raw) if len(row) >= 4
    }
    cards_by_id = grouped(tables["card.csv"])
    require(not CARD_IDS & set(map(int, cards_by_id)), "New card ID collision")
    skill_sets = grouped(tables["skill_player.csv"])
    passive_sets = grouped(tables["support_skill.csv"])
    role_sets = grouped(tables["skill_role_player.csv"])
    support_role_sets = grouped(tables["support_skill_role.csv"])
    all_roles = tables["skill_role_player.csv"] + tables["support_skill_role.csv"]
    templates = {row[8]: row for row in reversed(all_roles) if len(row) >= 33}

    asset_relative = Path(manifest["entrypoints"]["cn-asset-map"])
    require(not asset_relative.is_absolute() and ".." not in asset_relative.parts,
            "Unsafe asset-map path")
    if asset_map_path is None:
        asset_map_path = source / asset_relative
        if not asset_map_path.exists():
            asset_map_path = Path(parent["source_resource_set"]) / asset_relative
    asset_raw = asset_map_path.read_bytes()
    asset_pin = inventory[asset_relative.as_posix()]
    require(len(asset_raw) == asset_pin["bytes"] and sha(asset_raw) == asset_pin["sha256"],
            "Baseline checksum mismatch: asset map")
    asset_map = json.loads(asset_raw)
    asset_names = {asset["name"].lower() for asset in asset_map["catalog_assets"]}

    runtime = json.loads(originals["runtime"])
    runtime_cards = {card["card_id"]: card for card in runtime["card_templates"]}
    holy_card = cards_by_id["99873001"][0]
    holy_runtime = runtime_cards[99873001]
    require(holy_card[68] == mod2.HOLY_KING_TAG and holy_runtime["level_max"] == 80,
            "Expected the existing Holy King card template")

    additions = {name: [] for name in TABLE_FOLDERS}
    card_report = []
    require(not CARD_IDS & runtime_cards.keys(), "Runtime card ID collision")
    require(all(row[19] == "ENEMY_ALL" for skill in sanqian.MERCENARY_ACTIVE_IDS for row in skill_sets[skill]),
            "Build the mercenary Sanqian area-attack baseline first")
    # Partner Singer Arthur & Enid uses the same heal, three buffs and burst sequence.
    partner_heal = role_sets[skill_sets["14307422"][0][49]]
    rich_card = cards_by_id["99873006"][0]
    for combination_index, combination in enumerate(COMBINATIONS):
        attribute, first_name, second_name, character, source_card_id = combination
        art_card = cards_by_id[str(source_card_id)][0]
        require({f"chr10_{art_card[50]}", f"chr20_{art_card[52]}"} <= asset_names,
                f"Card artwork is unavailable: {source_card_id}")
        variant = combination_index // 5
        attributes = attribute.split("_")
        fusion = sum(1 << mod2.ATTRIBUTES.index(item) for item in attributes)
        family_id = min(CARD_IDS) + combination_index
        for job in range(4):
            index = job * 15 + combination_index
            card_id = min(CARD_IDS) + index
            active_id = 98075000 + index * 100
            normal_id, call_id = active_id + 10, active_id + 20
            passive_id, ex_id = active_id + 50, active_id + 60
            job_template_id = (99873001, 99873006, 99873011, 99873016)[job]
            job_card = cards_by_id[str(job_template_id)][0]
            passive_base = passive_sets[job_card[46]][0].copy()
            for tier, original in enumerate(rich_card[41:44]):
                base_ex = passive_sets[original][0]
                ex_skill, ex_roles = build_support_ex(
                    base_ex, support_role_sets[base_ex[49]], ex_id + tier, attribute, tier)
                additions["support_skill.csv"].append(ex_skill)
                additions["support_skill_role.csv"].extend(ex_roles)

            normal_source_attribute = mod2.ATTRIBUTES.index(attributes[0])
            normal_source_card_id = job_template_id + normal_source_attribute
            normal_source = cards_by_id[str(normal_source_card_id)][0]
            source_normal = skill_sets[normal_source[38]][0]
            normal = source_normal.copy()
            normal_roles = role_sets[normal[49]]
            cost = "5" if variant == 2 and job != 0 else "9"
            normal[0], normal[14], normal[49] = str(normal_id), cost, str(normal_id)
            normal[11] = attribute
            normal[3] = normal[3].replace(
                f"{first_name}属性", f"{first_name}{second_name}属性")
            additions["skill_player.csv"].append(normal)
            normal_visual = (sanqian.attack_visual(
                skill_sets, role_sets, NORMAL_ATTACK_SKILL, JOBS[job], normal[13], attribute,
                normal[19]) if normal[7] == "ATTACK" else normal_roles[0])
            for role_index, original_role in enumerate(normal_roles):
                role = original_role.copy()
                role[0] = str(normal_id)
                if role_index == 0:
                    role[1:8] = normal_visual[1:8]
                for parameter in attribute_slots.get(role[8], []):
                    if role[20 + parameter] in attributes:
                        role[20 + parameter] = attribute
                additions["skill_role_player.csv"].append(role)

            active_branches, blessing, active_target, category, call_kind = effects_for(
                job, variant, attribute, templates)
            active_base = (skill_sets[job_card[39]][0] if category[0] == "ATTACK" else source_normal).copy()
            active_base[1] = active_base[2] = "圣王／" + character
            active_base[7], active_base[10], active_base[13] = category
            active_base[11], active_base[12] = attribute, JOBS[job]
            active_base[14], active_base[19] = cost, active_target
            active_text, call_text = description(examples, job, variant, attribute, active_branches[0][0], blessing)
            active_slots = [len(payload) for payload, _ in active_branches]
            if blessing:
                call_visual = sanqian.attack_visual(
                    skill_sets, role_sets, BLESSING_ATTACK_SKILLS[JOBS[job]][variant],
                    JOBS[job], call_kind, attribute, "ENEMY_ALL")
                if (job, variant) in WEAKNESS_SKILLS:
                    call_preview = inline_bless_description(call_text, blessing, active_branches)
                else:
                    # The parent tooltip reads the CALL values from its RANDOM 0 branch.
                    call_preview = re.sub(r"\{(\d+)\}", lambda m: f"{{{int(m[1]) + 50}}}", call_text)
                    active_branches.append((blessing, [("RANDOM", 0)]))
                active_text += "<br>━━祝福━━<br>" + call_preview
            if category[0] == "HEAL":
                require([r[8:10] for r in active_branches[0][0]] == [r[8:10] for r in partner_heal],
                        "Singer C effects must match the native 14307422 animation order")
                active_visual = partner_heal[0]
            elif category[0] == "ATTACK":
                active_visual = sanqian.attack_visual(
                    skill_sets, role_sets, ACTIVE_ATTACK_SKILLS[JOBS[job]][variant],
                    JOBS[job], category[2], attribute, active_target)
            else:
                active_visual = normal_roles[0]
            for branch, (payload, conditions) in enumerate(active_branches):
                visual = call_visual if conditions == [("RANDOM", 0)] else active_visual
                skill, roles = emit(active_base, active_id, active_id + branch, branch, payload,
                                    conditions, active_text if branch == 0 else "", visual, display_for(payload))
                additions["skill_player.csv"].append(skill)
                additions["skill_role_player.csv"].extend(roles)
            if blessing:
                call_base = active_base.copy()
                call_base[1] = call_base[2] = character + "祝福"
                call_base[7], call_base[10], call_base[13] = (
                    "ATTACK", "ATTACK" if call_kind == "PHYSICS" else "SORCERY", call_kind)
                call_base[14], call_base[19] = "0", "ENEMY_ALL"
                skill, roles = emit(call_base, call_id, call_id, 0, blessing, [], call_text,
                                    call_visual, display_for(blessing))
                skill[28:36] = ["ENEMY_ACTION_END", "4", "SELF_PLAY_COST_NUM", "0", "0", "2", "0", ""]
                additions["skill_player.csv"].append(skill)
                additions["skill_role_player.csv"].extend(roles)

            passive_visual = support_role_sets[passive_base[49]][0]
            passive, passive_roles, passive_slots = build_passive(
                passive_base, passive_id, job, attribute, character, templates, passive_visual)
            additions["support_skill.csv"].extend(passive)
            additions["support_skill_role.csv"].extend(passive_roles)

            card = holy_card.copy()
            card[0] = card[1] = str(card_id)
            card[2], card[3] = str(family_id), str(card_id)
            card[4], card[5] = art_card[4], NAME_PREFIX + character
            card[38:44] = [str(normal_id), str(active_id), "", *(str(ex_id + tier) for tier in range(3))]
            card[44], card[45], card[46] = str(call_id) if blessing else "", "", str(passive_id)
            card[50:55], card[58:107] = art_card[50:55], art_card[58:107]
            card[68:76] = [mod2.HOLY_KING_TAG] + [""] * 7
            if len(card) > 114:
                card[114] = "运营发放"
            additions["card.csv"].append(card)

            template = copy.deepcopy(holy_runtime)
            template.update(card_id=card_id, name=NAME_PREFIX + character,
                            same_card_id=family_id, same_support_card_id=card_id,
                            fusion_attributes=fusion, acquisition_text="运营发放")
            runtime["card_templates"].append(template)
            rank = copy.deepcopy(runtime["deck_rank_policy"]["cards"][str(job_template_id)])
            rank["maximum_parameters"] = [12000, 4000, 4000, 2000]
            runtime["deck_rank_policy"]["cards"][str(card_id)] = rank
            runtime["card_sell_extract"]["base_card_ids"][str(card_id)] = family_id
            runtime["card_sell_extract"]["base_rarities"][str(family_id)] = holy_runtime["rarity_rank"]
            card_report.append({"card_id": card_id, "job": JOBS[job], "combination": combination_index + 1,
                                "attribute": attribute, "source_card_id": source_card_id,
                                "artwork_id": int(art_card[50]), "thumbnail_id": int(art_card[52]),
                                "cost": int(cost),
                                "skill_id": active_id, "normal_skill_id": normal_id,
                                "normal_source_skill_id": int(normal_source[38]), "passive_id": passive_id,
                                "call_id": call_id if blessing else 0, "ex_skill_ids": [ex_id, ex_id + 1, ex_id + 2],
                                "active_slots": active_slots,
                                "call_slots": [len(blessing)] if blessing else [],
                                "passive_slots": passive_slots})

    all_skill_rows = tables["skill_player.csv"] + tables["support_skill.csv"]
    all_role_rows = tables["skill_role_player.csv"] + tables["support_skill_role.csv"]
    added_skills = additions["skill_player.csv"] + additions["support_skill.csv"]
    added_roles = additions["skill_role_player.csv"] + additions["support_skill_role.csv"]
    new_ids = {row[0] for row in added_skills + added_roles}
    require(not new_ids & {row[0] for row in all_skill_rows + all_role_rows if row}, "Generated ID collision")
    mod2.validate_programs(
        added_skills, added_roles,
        {row[index] for row in all_skill_rows if len(row) >= 50 for index in (36, 42)},
        {row[8] for row in all_role_rows if len(row) >= 33})

    native_pages = {}
    for row in tables["card_collection.csv"]:
        if row and row[0].isdigit():
            native_pages.setdefault(int(row[0]), [0] * 10)[int(row[1]) - 1] = int(row[2])
    require([native_pages[index + 1] for index in range(len(native_pages))] ==
            runtime["card_collection_pages"], "Collection masters differ")
    new_pages = [sorted(CARD_IDS)[start:start + 10] for start in range(0, 60, 10)]
    for page in new_pages:
        runtime["card_collection_pages"].append(page)
        page_number = len(runtime["card_collection_pages"])
        additions["card_collection.csv"].extend(
            [[str(page_number), str(index + 1), str(card_id), ""]
             for index, card_id in enumerate(page)])
    groups = [group for group in runtime["card_group_profiles"]
              if group["groupid"] == int(mod2.HOLY_KING_TAG)]
    require(len(groups) == 1, "Expected one Holy King group")
    groups[0]["member_cardids"].extend(sorted(CARD_IDS))

    changed = {name: append_rows(originals[name], rows) for name, rows in additions.items()}
    changed["runtime"] = (json.dumps(runtime, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    receipt = {
        "schema": 4, "kind": KIND, "spec_sha256": sha(spec),
        "parent_sanqian_spec_sha256": parent["spec_sha256"],
        "parent_card_ids": sorted(sanqian.CARD_IDS), "source_resource_set": str(source),
        "cards": sorted(card_report, key=lambda card: card["card_id"]), "new_ids": sorted(map(int, new_ids)),
        "all_card_ids": sorted(mod2.CARD_IDS | sanqian.CARD_IDS | CARD_IDS),
        "files": {}, "device_battle_tested": False,
    }
    for folder in dict.fromkeys((card_path.parent, battle_path)):
        shutil.copytree(source / folder, output / folder)
    for name, relative in paths.items():
        backup, target = output / "backup" / relative, output / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(originals[name])
        target.write_bytes(changed[name])
        require(target.read_bytes() == changed[name] and backup.read_bytes() == originals[name],
                "Read-back failed")
        inventory[relative.as_posix()].update(bytes=len(changed[name]), sha256=sha(changed[name]))
        receipt["files"][relative.as_posix()] = {
            "before_sha256": sha(originals[name]), "after_sha256": sha(changed[name]),
            "bytes": len(changed[name])}
    asset_output = output / asset_relative
    asset_output.parent.mkdir(parents=True, exist_ok=True)
    asset_output.write_bytes(asset_raw)
    (output / "backup" / "resource-set-80.json").write_bytes(manifest_raw)
    (output / "backup" / "sanqian-patch.json").write_bytes((source / "patch.json").read_bytes())
    (output / "resource-set.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "patch.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


def emit(base, skill_id, role_id, branch, payload, conditions, description, visual, display):
    row = mod2.skill(base, skill_id, role_id, branch, description, conditions)
    row[4], row[5] = str(display), str(display // 10 + 1)
    roles = []
    for index, original in enumerate(payload):
        role = original.copy()
        role[0] = str(role_id)
        if index == 0:
            role[1:8], role[31] = visual[1:8], "10000"
        roles.append(role)
    return row, roles


def display_for(payload):
    for index, role in enumerate(payload):
        if role[8] in {"ATTACK_AA", "WEAKNESS"}:
            return index * 10 + 1
        if role[8] in {"ATK_BREAK_BY_SELF_PARAM", "DEF_UP_BY_SELF_PARAM"}:
            return index * 10 + 2
    return 1


def build_support_ex(base, source_roles, skill_id, attribute, tier):
    row = base.copy()
    row[0] = row[49] = str(skill_id)
    row[11] = attribute
    percent = (14, 18, 27)[tier]
    row[3] = mod2.support_ex_description(attribute, "DAMAGE_BOOST", percent)
    roles = []
    for source in source_roles:
        role = source.copy()
        role[0] = str(skill_id)
        require(role[8] == "DAMAGE_BOOST" and role[9] == "SELECT" and role[26] == "ALL",
                "Rich support EX must boost all damage for the selected holder")
        role[25] = attribute
        role[21] = str(percent * 10)
        roles.append(role)
    require(len(roles) == 1, "Rich support EX must contain one all-damage effect")
    return row, roles


def build_passive(base, skill_id, job, attribute, character, templates, visual):
    row = base.copy()
    row[0], row[1], row[2] = str(skill_id), "圣王型／" + character, "圣王型／" + character
    row[9], row[11], row[12], row[19] = "PASSIVE", attribute, JOBS[job], "SELF"
    dual_name = "".join(mod2.ELEMENTS[mod2.ATTRIBUTES.index(a)] for a in attribute.split("_"))
    text = ("《常驻发动》<br>己方全员/提升50000点全伤害上限<br>追加EX技能:<br>"
            f"己方全员/提升8%{dual_name}属性的物理＆魔法伤害")
    if job == 0:
        text += "<br>己方全员/属性抗性降低的效果提升50%"
    elif job == 1:
        text += f"<br>己方全员/{dual_name}属性的防御提升效果提升12%"
    elif job == 2:
        text += f"<br>己方全员/{dual_name}属性的伤害降低效果提升12%"
    elif job == 3:
        text += f"<br>己方全员/{dual_name}属性的伤害提升效果提升12%"
    row[3] = text

    def role(function, target, *parameters):
        return mod2.role(templates[function], function, target, *parameters)

    def damage(kind, amount):
        return role("DAMAGE_BOOST", "FRIEND_ALL", 99, amount * 10, 0, 0, 0, attribute, kind, 0, 0)

    def limits():
        result = []
        for parameter in ("ATK", "INT"):
            result.append(role("PARAM_LIMIT_BREAK_FIXED", "FRIEND_ALL", 99, parameter, 1,
                               50000000, 0, 0))
        return result

    def boost(function, parameter):
        return role(function, "FRIEND_ALL", 99, 0, 0, 120, 0, attribute, parameter, 0, 0)

    common = [damage("ALL", 8), *limits()]
    if job == 0:
        effects = common + [role("ATTR_DEF_DOWN_BOOST", "FRIEND_ALL", 99, 0, 0, 500, 0, "NULL", 0, 0)]
    elif job == 1:
        effects = common + [boost("DEF_UP_BOOST", parameter) for parameter in ("DEF", "MDEF")]
    elif job == 2:
        effects = common + [boost("ATK_BREAK_BOOST", parameter) for parameter in ("ATK", "INT")]
    else:
        effects = common + [boost("ATK_UP_BOOST", parameter) for parameter in ("ATK", "INT")]
    require(len(effects) == (4 if job == 0 else 5), "Unexpected passive effect slots")
    row, roles = emit(row, skill_id, skill_id, 0, effects, [], text, visual, 1)
    return [row], roles, [len(roles)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resource-set", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--asset-map", type=Path)
    args = parser.parse_args()
    result = build(args.resource_set, args.output, args.asset_map)
    print(json.dumps({"output": str(args.output), "cards": len(result["cards"]),
                      "spec_sha256": result["spec_sha256"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
