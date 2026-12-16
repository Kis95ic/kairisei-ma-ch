"""Append twenty reviewed Holy King Sanqian cards to the final CardMod2 masters."""
import argparse
import copy
import importlib
import json
import shutil
from pathlib import Path

mod2 = importlib.import_module("Build-CardMod2Patch")
require, sha, read_rows, encode_rows = mod2.require, mod2.sha, mod2.read_rows, mod2.encode_rows
CARD_IDS = set(range(99873001, 99873021))
NAME = "圣王型 三千灵变"
KIND = "holy-king-sanqian"
SPEC_PATH = Path(__file__).resolve().parents[1] / "docs/HOLY_KING_SANQIAN.md"
JOBS = ("MERCENARY", "MILLIONAIRE", "THIEF", "SINGER")
SOURCES = (10219001, 10219006, 10219011, 10219016)
COSTS = (9, 5, 9, 5)
MAX_LEVEL = 80
MERCENARY_ACTIVE_IDS = {str(98073000 + element * 100) for element in range(5)}
# Native single-target Millionaire slashes with a follow-up buff, in ATTRIBUTES order.
MILLIONAIRE_SLASH_SKILLS = ("99990170", "92972031", "99990008", "12102252", "92965372")
ATTACK_CRITICAL = 150  # ATTACK_AA p7 is independent of the animation source.
TABLE_FOLDERS = {"card.csv": "cn602-card-master", "card_collection.csv": "cn602-card-master",
                 **{name: "cn602-battle-master" for name in mod2.TABLES[1:]}}
CURE_DOTS = {
    "FIRE": ("BLEED", "裂风"),
    "ICE": ("BURN", "燃烧"),
    "WIND": ("FREEZE", "冰冻"),
    "LIGHT": ("POISON", "中毒"),
    "DARK": ("ELECTRIC", "感电"),
}


def matches_spec_sha256(receipt_hash, current_hash):
    # Receipts from before the build command rename describe the same reviewed skills.
    return receipt_hash == current_hash or (
        receipt_hash == "cc19729a34bc1895f2ca403a3be241ce5b56c6208a8a67a417676121df74318a"
        and current_hash == "bc7919f12f295e5250fbe4af2acb4322e13b2038578631c50e91b1dbd76b3e90"
    )


def grouped(rows):
    result = {}
    for row in rows:
        if row and row[0].isdigit():
            result.setdefault(row[0], []).append(row)
    return result


def attack_visual(skills, roles, skill_id, job, kind, attribute, target):
    """The first role carries the whole sequence, even when piercing precedes the hit."""
    skill = skills[skill_id][0]
    group = roles[skill[49]]
    family = "slash" if job in ("MERCENARY", "MILLIONAIRE") else "magic"
    element = "multi" if "_" in attribute else attribute.lower()
    require(skill[7] == "ATTACK" and skill[12:14] == [job, kind] and skill[19] == target and
            ("_" in skill[11]) == ("_" in attribute) and
            any(r[8] == "ATTACK_AA" and r[28] == kind for r in group) and
            group[0][1].startswith(f"player_skill_{family}_") and
            group[0][3].startswith(f"pl_{family}_{element}_"),
            f"Unexpected {job} {kind} {attribute} {target} attack animation source: {skill_id}")
    return group[0]


def texts(job, element, guard, cure_name):
    gate = f"【自身/{element}/2枚以上】\n且【4连携】"
    active = (
        f"敌全体/物理/{{21}}点{element}属性伤害\n物理攻击力2000%的4次攻击\n"
        "无视100%物理防御\n威力随连携数提升(100%)\n"
        f"敌全体/3回合/降低{{12}}点{element}属性抗性\n己方全员/圣剑解放增加{{31}}%\n"
        "【任意敌人处于炽热状态】取代【己方全员/圣剑解放增加】\n敌全体/热度削减20%\n"
        f"{gate}\n攻击次数变更为7次\n将魔法攻击力的2000%叠加至物理攻击的威力",
        f"敌单体/物理/{{1}}点{element}属性伤害\n物理攻击力2500%的7次攻击\n"
        f"己方全员/3回合/付与3枚对{guard}属性全护盾\n"
        f"己方全员/3回合/{element}属性的物理攻击与魔法攻击的伤害增幅20%（各最多10次）\n"
        f"{gate}\n己方全员抽牌+4",
        f"敌单体/魔法/{{21}}点{element}属性伤害\n魔法攻击力2000%的4次攻击\n"
        "无视100%魔法防御\n威力随连携数提升(100%)\n"
        f"敌全体/3回合/降低{{12}}点{element}属性抗性\n己方全员/圣剑解放增加{{31}}%\n"
        "【任意敌人处于炽热状态】取代【己方全员/圣剑解放增加】\n敌全体/热度削减20%\n"
        f"{gate}\n攻击次数变更为7次\n将物理攻击力的2000%叠加至魔法攻击的威力",
        "己方全员/3回合/提升{2}点全伤害\n将当前血量的50%叠加至全伤害提升的威力\n"
        f"{gate}\n己方全员/3回合/提升{{71}}点全伤害上限\n自身/付与祝福(设置4回合)",
    )[job]
    call = ("【祝福对象/2枚以上/敌方行动后发动】\n"
            "己方全员/圣剑解放增加{1}%\n"
            "【任意敌人处于炽热状态】取代【己方全员/圣剑解放增加】\n敌全体/热度削减20%\n"
            "己方全员/解除能量封印、卡牌封印\n"
            f"己方全员/解除黑暗、{cure_name}\n己方全员/解除物理＆魔法伤害降低") if job == 3 else ""
    if call:
        active += "\n━━祝福━━\n" + call.replace("{1}", "{101}")
    ex = f"己方全员/提升15%{element}属性的物理＆魔法伤害"
    passive = (f"《常驻发动》\n己方全员/提升{mod2.PASSIVE_HP}点血量上限\n"
               f"追加EX技能:\n{ex}\n【本卡牌编为队长时】\n"
               "自身/[卡牌系列:圣王型]卡牌的能量减少1\n"
               "自身/[卡牌系列:圆桌骑士]卡牌的能量减少1\n"
               "自身/[能量5]以上的卡牌能量减少2")
    return tuple(text.replace("\n", "<br>") for text in (active, passive, call))


def programs(job, element, active_base, passive_base, templates, visual):
    index = job * 5 + element
    active_id = 98073000 + index * 100
    passive_id, call_id = active_id + 50, active_id + 20 if job == 3 else 0
    attribute, guard = mod2.ATTRIBUTES[element], mod2.GUARDS[element]
    cure_function, cure_name = CURE_DOTS[attribute]
    active_text, passive_text, call_text = texts(
        job, mod2.ELEMENTS[element], mod2.ELEMENTS[mod2.ATTRIBUTES.index(guard)], cure_name)
    a, p = active_base.copy(), passive_base.copy()
    for base in (a, p):
        base[1] = base[2] = "圣王／三千灵变"
        base[11], base[12] = attribute, JOBS[job]
    a[14], a[19] = str(COSTS[job]), ("ENEMY_ALL", "ENEMY_ONE", "ENEMY_ONE", "USER_ALL")[job]
    a[7], a[10] = ("PARAM_UP", "SUPPORT") if job == 3 else ("ATTACK", "SORCERY" if job == 2 else "ATTACK")
    a[13] = "MAGIC" if job in (2, 3) else "PHYSICS"
    p[9], p[19] = "PASSIVE", "SELF"
    rows, effects, passive_rows, passive_effects = [], [], [], []

    def r(fn, target, *args, chain=0):
        return mod2.role(templates[fn], fn, target, *args, chain=chain)

    def fixed(fn, param, amount, turns=3, grow=True):
        b, q = mod2.growth(amount, max_level=MAX_LEVEL) if grow else (amount, 0)
        return r(fn, "FRIEND_ALL", turns, param, 1, b * 1000, q * 1000, 0)

    def pair(fn, params, amount, **kwargs):
        return [fixed(fn, param, amount, **kwargs) for param in params]

    def resistance(fn, amount):
        b, q = mod2.growth(amount, max_level=MAX_LEVEL)
        return r(fn, "ENEMY_ALL" if fn == "ATTR_DEF_DOWN" else "FRIEND_ALL",
                 3, 0, 0, b, q * 1000, attribute if fn == "ATTR_DEF_DOWN" else guard)

    def gauge(amount):
        return r("BURST_GAUGE_QUICK_UP", "FRIEND_ALL", amount, 0)

    def attack(amount, rate, hits):
        b, q = mod2.growth(amount, max_level=MAX_LEVEL)
        return r("ATTACK_AA", "SELECT", b, q * 1000, rate * 10, 0, hits,
                 "INT" if job == 2 else "ATK", ATTACK_CRITICAL, attribute,
                 "MAGIC" if job == 2 else "PHYSICS", chain=100 if job in (0, 2) else 20)

    def emit(dest, roles, base, skill_id, role_id, branch, payload, conditions, text, animation, display):
        s = mod2.skill(base, skill_id, role_id, branch, text, conditions)
        s[4], s[5] = str(display), str(display // 10 + 1)
        for i, original in enumerate(payload):
            e = original.copy()
            e[0] = str(role_id)
            if i == 0:
                e[1:8], e[31] = animation[1:8], "10000"
            roles.append(e)
        dest.append(s)
        return s

    attr_two = ("SELF_OTHER_PLAY_ATTR", attribute, 1)
    chain_four = ("DECK_COMBO_COUNT", 4, 0)
    hot = mod2.HEAT_CONDITION
    variants = [(False, False, []), (True, False, [attr_two, chain_four])]
    if job in (0, 2):
        # The final branch masks the A+H branch below four chains, expressing A+B+H
        # using only the client's two native conditions per branch.
        variants += [(False, True, [hot]), (True, True, [attr_two, hot]),
                     (False, True, [hot, ("DECK_COMBO_COUNT", 0, 3)])]
    for n, (strong, heated, conditions) in enumerate(variants):
        if job in (0, 2):
            payload = [r("ATK_OP_PIERCING", "SELECT", 100, 0)]
            if strong:
                payload.append(r("ATK_OP_DAMAGE_INCREASE", "SELF", 0, 0, 20000, 0, "INT" if job == 0 else "ATK", 0))
            payload += [resistance("ATTR_DEF_DOWN", 1200000), attack(450000, 2000, 7 if strong else 4),
                        mod2.heat_reduction(templates) if heated else gauge(50)]
        elif job == 1:
            b, q = mod2.growth(1000000, max_level=MAX_LEVEL)
            payload = [attack(450000, 2500, 7),
                       r("ATTACK_BARRIER_APPOINT_ATTR", "FRIEND_ALL", 3, b, q, 3, "ALL", guard)]
            payload += [r("DAMAGE_BOOST_COUNT2", "FRIEND_ALL", 3, 10, 200, 0, attribute, kind)
                        for kind in ("PHYSICS", "MAGIC")]
            if strong:
                payload.append(r("DEAL_BONUS", "FRIEND_ALL", 4))
        else:
            payload = [r("ATK_UP_BY_SELF_PARAM", "FRIEND_ALL", 3, parameter, "HP", 500, 0, 1250, 0)
                       for parameter in ("ATK", "INT")]
            if strong:
                payload += pair("PARAM_LIMIT_BREAK_FIXED", ("ATK", "INT"), 250000)
            payload += [r("BLESS", "SELF", 4, 0, 1)]
        require(len(payload) == (3 + 2 * int(strong) if job == 3 else 4 + int(strong)), "Unexpected active slot count")
        display = next((i * 10 + 1 for i, effect in enumerate(payload) if effect[8] == "ATTACK_AA"), 2)
        emit(rows, effects, a, active_id, active_id + n, n, payload, conditions,
             active_text if n == 0 else "", visual, display)

    if job == 3:
        payload = [gauge(30)] + [r("DEBUFF_RELEASE_ONE", "FRIEND_ALL", 100, 0, *pair)
                                for pair in (("COST_BLOCK", "CARD_SEAL"), ("DARKNESS", "NULL"),
                                             (cure_function, "NULL"), ("ATK_BREAK_BY_ATK", "ATK_BREAK_BY_INT"))]
        call_base = a.copy()
        call_base[1] = call_base[2] = "三千灵变祝福"
        call_base[7], call_base[14], call_base[19] = "PER_SUCCESS", "0", "SELF"
        call = emit(rows, effects, call_base, call_id, call_id, 0, payload, [], call_text, visual, 1)
        call[28:36] = ["ENEMY_ACTION_END", "4", "SELF_PLAY_COST_NUM", "0", "0", "2", "0", ""]
        emit(rows, effects, call_base, call_id, call_id + 1, 1,
             [mod2.heat_reduction(templates)] + payload[1:], [hot], "", visual, 1)
        # The native tooltip queries CALL numbers through a never-executed extend.
        emit(rows, effects, a, active_id, active_id + 2, 0, payload, [("RANDOM", 0)], "", visual, 1)

    for leader in (False, True):
        payload = [r("DAMAGE_BOOST", "FRIEND_ALL", 99, 150, 0, 0, 0, attribute, "ALL", 0, 0),
                   fixed("ATK_UP_FIXED", "MAX_HP", mod2.PASSIVE_HP, turns=99, grow=False)]
        if leader:
            payload += [r("NEED_COST_DOWN", "SELF", 99, 1, "ALL", "NULL", "NULL", tag, 0, 0, 0)
                        for tag in (mod2.HOLY_KING_TAG, mod2.ROUND_TABLE_TAG)]
            payload += [r("NEED_COST_DOWN", "SELF", 99, 2, "ALL", "NULL", "NULL", 0, 5, 0, 0)]
        emit(passive_rows, passive_effects, p, passive_id, passive_id + int(leader), int(leader), payload,
             [("OWNER_CARD_DECK_INDEX", 1)] if leader else [], passive_text if not leader else "",
             templates["passive_visual"], 1)
    return rows, effects, passive_rows, passive_effects, call_id


def append_rows(raw, additions):
    return raw + (b"\n" if raw and not raw.endswith(b"\n") else b"") + encode_rows(additions)


def build(source, output):
    source, output = source.resolve(), output.resolve()
    require(not output.exists() and not output.is_relative_to(source) and not source.is_relative_to(output),
            "Output must be new and outside source")
    parent = json.loads((source / "patch.json").read_text(encoding="utf-8"))
    require(parent.get("schema") == 2 and parent.get("spec_sha256") == mod2.SPEC_SHA256 and
            {c["card_id"] for c in parent["cards"]} == mod2.CARD_IDS, "Expected the reviewed final 60-card baseline")
    manifest_raw = (source / "resource-set.json").read_bytes()
    manifest = json.loads(manifest_raw)
    inventory = {entry["path"]: entry for entry in manifest["files"]}
    card_path = Path(manifest["entrypoints"]["cn-combat-card-master"])
    battle_path = Path(manifest["entrypoints"]["cn-combat-master-root"])
    runtime_path = Path(manifest["entrypoints"]["cn-card-master"])
    paths = {name: (card_path.parent if folder == "cn602-card-master" else battle_path) / name
             for name, folder in TABLE_FOLDERS.items()}
    paths["runtime"] = runtime_path
    originals = {}
    for name, relative in paths.items():
        require(not relative.is_absolute() and ".." not in relative.parts and (source / relative).resolve().is_relative_to(source), "Unsafe resource path")
        raw = (source / relative).read_bytes()
        entry = inventory[relative.as_posix()]
        require(sha(raw) == entry["sha256"] and len(raw) == entry["bytes"], f"Baseline checksum mismatch: {name}")
        if name in mod2.TABLES:
            require(parent["files"][relative.as_posix()]["after_sha256"] == sha(raw), f"Unreviewed CardMod2 baseline: {name}")
        originals[name] = raw
    tables = {name: read_rows(raw) for name, raw in originals.items() if name != "runtime"}
    cards_by_id = grouped(tables["card.csv"])
    require(not CARD_IDS & set(map(int, cards_by_id)), "New card ID collision")
    skill_sets = grouped(tables["skill_player.csv"])
    passive_sets = grouped(tables["support_skill.csv"])
    role_sets = grouped(tables["skill_role_player.csv"])
    support_roles = grouped(tables["support_skill_role.csv"])
    templates = {r[8]: r for r in reversed(tables["skill_role_player.csv"] + tables["support_skill_role.csv"]) if len(r) >= 33}
    art, holy = cards_by_id["99973004"][0], cards_by_id["10263033"][0]
    require(art[50] == art[52] == "99973002" and holy[68] == mod2.HOLY_KING_TAG, "Card template identity changed")
    asset_path = source / manifest["entrypoints"]["cn-asset-map"]
    assets = json.loads(asset_path.read_text(encoding="utf-8"))
    names = {a["name"].lower() for a in assets["catalog_assets"]}
    require({"chr10_99973002", "chr20_99973002"} <= names, "Sanqian artwork is unavailable")
    additions = {name: [] for name in TABLE_FOLDERS}
    report_cards = []
    for job, start in enumerate(SOURCES):
        for element in range(5):
            index, card_id = job * 5 + element, 99873001 + job * 5 + element
            ref = cards_by_id[str(start + element)][0]
            base_card = cards_by_id[str((10219001, 10219001, 10219031, 10219036)[job] + element)][0]
            active_base = skill_sets[base_card[39]][0]
            passive_base = passive_sets[ref[46]][0]
            templates["passive_visual"] = support_roles[passive_base[49]][0]
            if job == 3:
                visual = role_sets[active_base[49]][0]
            else:
                visual_id = MILLIONAIRE_SLASH_SKILLS[element] if job == 1 else active_base[0]
                visual = attack_visual(skill_sets, role_sets, visual_id, JOBS[job],
                                       "MAGIC" if job == 2 else "PHYSICS", mod2.ATTRIBUTES[element],
                                       "ENEMY_ONE" if job == 1 else active_base[19])
            program = programs(job, element, active_base, passive_base, templates, visual)
            for name, values in zip(mod2.TABLES[1:], program[:4]):
                additions[name].extend(values)
            # Card details read the normal skill's cost, independently of the awakened skill.
            normal_id = 98073010 + index * 100
            require(len(skill_sets[ref[38]]) == 1, "Expected one source normal-skill branch")
            normal = skill_sets[ref[38]][0].copy()
            normal_roles = role_sets[normal[49]]
            normal[0], normal[14], normal[49] = str(normal_id), str(COSTS[job]), str(normal_id)
            normal[3] = normal[3].replace("<br>初始抽牌", "")
            additions["skill_player.csv"].append(normal)
            for original_role in normal_roles:
                normal_role = original_role.copy()
                normal_role[0] = str(normal_id)
                additions["skill_role_player.csv"].append(normal_role)
            card = holy.copy()
            card[0] = card[1] = str(card_id)
            card[2], card[3] = "99873001", str(card_id)
            card[4], card[5] = art[4], NAME
            card[38:44] = [str(normal_id), program[0][0][0], *ref[40:44]]
            card[44], card[45], card[46] = str(program[4]) if program[4] else "", "", program[2][0][0]
            card[50:55], card[58:107] = art[50:55], art[58:107]
            card[68:76] = [mod2.HOLY_KING_TAG] + [""] * 7
            if len(card) > 114:
                card[114] = "运营发放"
            additions["card.csv"].append(card)
            report_cards.append({"card_id": card_id, "job": JOBS[job], "attribute": mod2.ATTRIBUTES[element],
                                 "source_card_id": start + element, "skill_id": 98073000 + index * 100,
                                 "normal_skill_id": normal_id, "normal_source_skill_id": int(ref[38]),
                                 "passive_id": 98073050 + index * 100, "call_id": program[4],
                                 "ex_skill_id": int(ref[43]),
                                 "active_slots": [sum(effect[0] == branch[49] for effect in program[1])
                                                  for branch in program[0] if branch[0] == program[0][0][0]],
                                 "passive_slots": [2, 5]})
    new_ids = {r[0] for name in mod2.TABLES[1:] for r in additions[name]}
    old_ids = {r[0] for name in mod2.TABLES[1:] for r in tables[name] if r}
    require(not new_ids & old_ids, "New skill or role ID collision")
    all_skills = tables["skill_player.csv"] + tables["support_skill.csv"]
    all_roles = tables["skill_role_player.csv"] + tables["support_skill_role.csv"]
    mod2.validate_programs(additions["skill_player.csv"] + additions["support_skill.csv"],
                          additions["skill_role_player.csv"] + additions["support_skill_role.csv"],
                          {r[i] for r in all_skills if len(r) >= 50 for i in (36, 42)},
                          {r[8] for r in all_roles if len(r) >= 33})
    runtime = json.loads(originals["runtime"])
    original_templates = {c["card_id"]: c for c in runtime["card_templates"]}
    require(not CARD_IDS & original_templates.keys(), "Runtime card ID collision")
    holy_template = original_templates[10263033]
    for item in report_cards:
        card_id, element = item["card_id"], mod2.ATTRIBUTES.index(item["attribute"])
        template = copy.deepcopy(holy_template)
        template.update(card_id=card_id, name=NAME, same_card_id=99873001,
                        same_support_card_id=card_id, fusion_attributes=1 << element,
                        acquisition_text="运营发放")
        runtime["card_templates"].append(template)
        rank = copy.deepcopy(runtime["deck_rank_policy"]["cards"][str(item["source_card_id"])])
        rank["maximum_parameters"] = [12000, 4000, 4000, 2000]
        runtime["deck_rank_policy"]["cards"][str(card_id)] = rank
        runtime["card_sell_extract"]["base_card_ids"][str(card_id)] = 99873001
    runtime["card_sell_extract"]["base_rarities"]["99873001"] = holy_template["rarity_rank"]
    groups = [g for g in runtime["card_group_profiles"] if g["groupid"] == int(mod2.HOLY_KING_TAG)]
    require(len(groups) == 1, "Expected one Holy King group")
    groups[0]["member_cardids"].extend(sorted(CARD_IDS))
    native_pages = {}
    for row in tables["card_collection.csv"]:
        if row and row[0].isdigit():
            native_pages.setdefault(int(row[0]), [0] * 10)[int(row[1]) - 1] = int(row[2])
    require([native_pages[i + 1] for i in range(len(native_pages))] == runtime["card_collection_pages"], "Collection masters differ")
    for page in (sorted(CARD_IDS)[:10], sorted(CARD_IDS)[10:]):
        runtime["card_collection_pages"].append(page)
        additions["card_collection.csv"].extend([[str(len(runtime["card_collection_pages"])), str(i + 1), str(cid), ""] for i, cid in enumerate(page)])
    changed = {name: append_rows(originals[name], rows) for name, rows in additions.items()}
    changed["runtime"] = (json.dumps(runtime, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    receipt = {"schema": 3, "kind": KIND, "spec_sha256": sha(SPEC_PATH.read_bytes()),
               "baseline_round_table_spec_sha256": mod2.SPEC_SHA256, "source_resource_set": str(source),
               "cards": report_cards, "new_ids": sorted(map(int, new_ids)), "files": {},
               "device_battle_tested": False}
    for folder in dict.fromkeys((card_path.parent, battle_path)):
        shutil.copytree(source / folder, output / folder)
    for name, relative in paths.items():
        backup, target = output / "backup" / relative, output / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(originals[name])
        target.write_bytes(changed[name])
        require(target.read_bytes() == changed[name] and backup.read_bytes() == originals[name], "Read-back failed")
        inventory[relative.as_posix()].update(bytes=len(changed[name]), sha256=sha(changed[name]))
        receipt["files"][relative.as_posix()] = {"before_sha256": sha(originals[name]), "after_sha256": sha(changed[name]), "bytes": len(changed[name])}
    (output / "backup/resource-set.json").write_bytes(manifest_raw)
    (output / "backup/round-table-patch.json").write_bytes((source / "patch.json").read_bytes())
    (output / "resource-set.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "patch.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resource-set", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.resource_set, args.output)
    print(json.dumps({"output": str(args.output), "cards": len(result["cards"]), "spec_sha256": result["spec_sha256"]}, ensure_ascii=False))
