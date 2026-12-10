"""Stage reviewed card CSV patches in platform-specific downloadable resources.

Requires UnityPy (the local investigation environment is also supported).
Never writes to the installed server or client. Does not change skill semantics.
"""

import argparse
from collections import Counter
import copy
import csv
import gzip
import hashlib
import io
import importlib
import json
from pathlib import Path
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_local/modding-python"))
import UnityPy


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def content_id(profile, movie_profile):
    fields = ("name", "bytes", "sha256")
    identity = {
        "platform": profile["platform"],
        "unity_version": profile["unity_version"],
        "catalog_sha256": profile["catalog"]["sha256"],
        "bundles": [{k: row[k] for k in fields} for row in profile["bundles"]],
        "movies": {
            "index_bytes": movie_profile["index"]["bytes"],
            "index_sha256": movie_profile["index"]["sha256"],
            "files": [{k: row[k] for k in fields}
                      for row in sorted(movie_profile["files"], key=lambda r: r["name"])],
        },
    }
    return sha(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode())


def encode_rows(rows, encoding):
    stream = io.StringIO(newline="")
    csv.writer(stream, lineterminator="\n").writerows(rows)
    return stream.getvalue().encode(encoding)


def validate_skill_variants(rows, known_conditions):
    for skill_id, count in Counter(row[0] for row in rows).items():
        require(count <= 5,
                f"Skill {skill_id} has {count} variants; the Windows client supports at most 5")
    for row in rows:
        require(len(row) >= 50, f"Incomplete skill row: {row[0]}")
        for index in (36, 42):
            require(row[index] in known_conditions | {"", "NONE"},
                    f"Skill {row[0]} uses a condition absent from client masters: {row[index]}")


def validate_role_counts(rows):
    for role_id, count in Counter(row[0] for row in rows).items():
        require(count <= 5, f"Role set {role_id} exceeds the client's 5 role slots")


def append_holyking_table(name, raw, baseline, patched, new_ids, card_ids=None, role_rules=()):
    """Accept only the reviewed round-table baseline and the new append-only rows."""
    mod2 = importlib.import_module("Build-CardMod2Patch")
    sanqian = importlib.import_module("Build-HolyKingSanqianPatch")
    prefix = baseline + (b"\n" if baseline and not baseline.endswith(b"\n") else b"")
    require(patched.startswith(prefix), f"Existing server rows changed: {name}")
    additions = mod2.read_rows(patched[len(prefix):])
    require(additions, f"No appended rows: {name}")
    baseline_rows = mod2.read_rows(baseline)
    old_rows = mod2.read_rows(raw)
    if name == "skill_player.csv" and card_ids is None:
        # The published hotfix predates this one approved native-description cleanup.
        lines = raw.splitlines(keepends=True)
        for i, line in enumerate(lines):
            key = line.split(b",", 1)[0]
            if key.isdigit() and key.startswith(b"93"):
                lines[i] = line.replace("原始能量".encode(), "能量".encode())
        raw = b"".join(lines)
    elif name == "skill_player.csv":
        # The distributed 80-card package has single-target mercenary Sanqian.
        # Accept exactly that difference from the group-attack server baseline.
        if old_rows != baseline_rows:
            for row in old_rows:
                if row and row[0] in sanqian.MERCENARY_ACTIVE_IDS and row[19] == "ENEMY_ONE":
                    row[19] = "ENEMY_ALL"
                    row[3] = row[3].replace("敌单体/物理/", "敌全体/物理/", 1)
            require(old_rows == baseline_rows, f"Unreviewed platform baseline: {name}")
            raw = baseline
    elif name == "card.csv" and card_ids is not None and old_rows != baseline_rows:
        # The distributed 80-card bundle still groups Sanqian EX by job.
        legacy = {int(row[0]): row for row in old_rows if row and row[0].isdigit()
                  and int(row[0]) in sanqian.CARD_IDS}
        revised = {int(row[0]): row for row in baseline_rows if row and row[0].isdigit()
                   and int(row[0]) in sanqian.CARD_IDS}
        require(legacy.keys() == revised.keys() == sanqian.CARD_IDS, "Missing Sanqian cards")
        replacements = {}
        for card_id, row in legacy.items():
            old_family = min(sanqian.CARD_IDS) + (card_id - min(sanqian.CARD_IDS)) // 5 * 5
            require(row[3] in (str(old_family), str(card_id)),
                    f"Unexpected Sanqian support family: {card_id}")
            replacement = row.copy()
            replacement[3] = str(card_id)
            require(replacement == revised[card_id], f"Unreviewed Sanqian card difference: {card_id}")
            if row != replacement:
                replacements[card_id] = replacement
        raw = mod2.replace_cards(raw, replacements, legacy)
    require(mod2.read_rows(raw) == baseline_rows, f"Unreviewed platform baseline: {name}")
    card_ids = sanqian.CARD_IDS if card_ids is None else card_ids
    if name == "card.csv":
        require(len(additions) == len(card_ids) and {int(r[0]) for r in additions} == card_ids,
                "Unexpected new cards")
    elif name == "card_collection.csv":
        require(len(additions) == len(card_ids) and {int(r[2]) for r in additions} == card_ids,
                "Unexpected collection rows")
    else:
        require(all(r[0] in new_ids for r in additions), f"Unexpected appended skill IDs: {name}")
        require(not any(r and r[0] in new_ids for r in old_rows), f"Already patched: {name}")
        if name in {"skill_player.csv", "support_skill.csv"}:
            validate_skill_variants(additions, {r[i] for r in old_rows if len(r) >= 50 for i in (36, 42)})
        else:
            validate_role_counts(additions)
            known = {r[8] for r in old_rows if len(r) >= 33} | set(role_rules)
            require(all(r[8] in known for r in additions), f"Effect absent from platform master: {name}")
    return raw + (b"\n" if raw and not raw.endswith(b"\n") else b"") + patched[len(prefix):]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--platform", choices=("pc", "android"), default="pc")
    parser.add_argument("--master-patch", required=True, type=Path,
                        help="reviewed CardMod2, Holy King Sanqian or dual-attribute 9C resource set")
    args = parser.parse_args()
    server, output = args.server_dir.resolve(), args.output.resolve()
    require(not output.exists(), "Output must be a new directory")
    require(not output.is_relative_to(server), "Output must be outside the installation")
    platform = server / "platform" / args.platform
    profile = json.loads((platform / "delivery.json").read_text(encoding="utf-8-sig"))
    require(profile["platform"] == ("StandaloneWindows64" if args.platform == "pc" else "Android"), "Unexpected platform profile")
    require(profile["artifact_root"] == ".", "Expected the portable package layout")
    movie = json.loads((platform / profile["movies"]["file"]).read_text(encoding="utf-8-sig"))
    require(content_id(profile, movie) == profile["content_id"], "Original content ID mismatch")
    bundle_rows = [r for r in profile["bundles"] if r["name"] == "main_c/container.dat"]
    require(len(bundle_rows) == 1, "Expected one master bundle")
    bundle = bundle_rows[0]
    require(bundle.get("file") == "bundles/main_c/container.dat", "Unexpected bundle transport")
    original = (platform / bundle["file"]).read_bytes()
    require(sha(original) == bundle["sha256"] and len(original) == bundle["bytes"],
            "Original master bundle differs from its manifest")
    require(f"{zlib.crc32(original):08X}" == bundle["crc32"], "Original bundle CRC mismatch")
    catalog_bytes = (platform / profile["catalog"]["file"]).read_bytes()
    require(sha(catalog_bytes) == profile["catalog"]["sha256"], "Original catalog hash mismatch")
    catalog = gzip.decompress(catalog_bytes)

    master_patch = args.master_patch.resolve()
    patch_receipt = json.loads((master_patch / "patch.json").read_text(encoding="utf-8"))
    mod2 = importlib.import_module("Build-CardMod2Patch")
    holyking = patch_receipt.get("schema") == 3 and patch_receipt.get("kind") == "holy-king-sanqian"
    dual_cards = patch_receipt.get("schema") == 4 and patch_receipt.get("kind") == "holy-king-dual-9c"
    if dual_cards:
        dual = importlib.import_module("Build-HolyKingDual9CPatch")
        sanqian = importlib.import_module("Build-HolyKingSanqianPatch")
        require(patch_receipt["spec_sha256"] == sha(dual.SPEC_PATH.read_bytes()) and
                patch_receipt["parent_sanqian_spec_sha256"] == sha(sanqian.SPEC_PATH.read_bytes()),
                "Expected the reviewed dual-attribute and Sanqian specifications")
        card_ids = dual.CARD_IDS
        preserved_card_ids = mod2.CARD_IDS | sanqian.CARD_IDS
        require({row["card_id"] for row in patch_receipt["cards"]} == card_ids and
                set(patch_receipt["all_card_ids"]) == card_ids | preserved_card_ids and
                all(98075000 <= i < 98081000 for i in patch_receipt["new_ids"]),
                "Unexpected dual-attribute card or skill inventory")
        scope = f"{args.platform} resources for 60 Holy King dual-attribute cards and mercenary Sanqian area attacks"
    elif holyking:
        sanqian = importlib.import_module("Build-HolyKingSanqianPatch")
        require(sanqian.matches_spec_sha256(patch_receipt.get("spec_sha256"), sha(sanqian.SPEC_PATH.read_bytes())) and
                patch_receipt.get("baseline_round_table_spec_sha256") == mod2.SPEC_SHA256,
                "Expected the reviewed Holy King Sanqian specification")
        require({r["card_id"] for r in patch_receipt["cards"]} == sanqian.CARD_IDS,
                "Unexpected Holy King Sanqian card inventory")
        require(all(98073000 <= i <= 98074999 for i in patch_receipt["new_ids"]), "Unexpected new ID range")
        card_ids = sanqian.CARD_IDS
        preserved_card_ids = mod2.CARD_IDS
        scope = f"{args.platform} append-only resources for 20 Holy King Sanqian cards"
    else:
        require(patch_receipt.get("schema") == 2 and patch_receipt.get("spec_sha256") == mod2.SPEC_SHA256,
                "Expected the reviewed CardMod2 patch")
        require({r["card_id"] for r in patch_receipt["cards"]} == mod2.CARD_IDS,
                "Unexpected CardMod2 card inventory")
        card_ids = mod2.CARD_IDS
        preserved_card_ids = []
        scope = f"{args.platform} resources for all 60 final CardMod2 cards"
    require(not patch_receipt.get("deferred_card_ids"), "Incomplete final patch")
    source = master_patch / "_local/control/server"
    table_folders = {
        "card.csv": "cn602-card-master",
        "skill_player.csv": "cn602-battle-master",
        "skill_role_player.csv": "cn602-battle-master",
        "support_skill.csv": "cn602-battle-master",
        "support_skill_role.csv": "cn602-battle-master",
    }
    if holyking or dual_cards:
        table_folders = sanqian.TABLE_FOLDERS
    source_rows = {}
    source_pins = {}
    for name, folder in table_folders.items():
        path = source / folder / name
        raw = path.read_bytes()
        relative = path.relative_to(master_patch).as_posix()
        require(sha(raw) == patch_receipt["files"][relative]["after_sha256"], f"Patch checksum mismatch: {name}")
        backup = master_patch / "backup" / relative
        require(sha(backup.read_bytes()) == patch_receipt["files"][relative]["before_sha256"], f"Backup checksum mismatch: {name}")
        source_pins["resource-set/" + relative] = sha(raw)
        source_rows[name] = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    card = [r for r in source_rows["card.csv"] if r and r[0] == "10219001"]
    require(len(card) == 1 and (card[0][39], card[0][46]) == ("93000000", "93000050"),
            "Expected the matching 60-card master tables")

    env = UnityPy.load(original)
    role_rules = set()
    if dual_cards:
        for obj in env.objects:
            if obj.type.name == "TextAsset":
                asset = obj.read()
                if asset.m_Name == "skill_role_param_rule.csv":
                    role_rules.update(row[0] for row in csv.reader(io.StringIO(asset.m_Script)) if row)
                    break
    before = {o.path_id: sha(o.get_raw_data()) for o in env.objects}
    changed, expected = {}, {}
    new_ids = {str(i) for i in patch_receipt["new_ids"]}
    for obj in env.objects:
        if obj.type.name != "TextAsset":
            continue
        asset = obj.read()
        name = asset.m_Name
        if name not in table_folders:
            continue
        require(name not in expected, f"Duplicate table {name}")
        raw = asset.m_Script.encode("utf-8", "surrogateescape")
        # Preserve UTF-8 and every unrelated record rather than replacing whole tables.
        encoding = "utf-8"
        decoded = raw.decode(encoding)
        require(decoded.encode(encoding) == raw, f"Encoding mismatch in {name}")
        old_rows = list(csv.reader(io.StringIO(decoded)))
        require(not any(r and r[0] in new_ids for r in old_rows), f"Already patched: {name}")
        if holyking or dual_cards:
            relative = Path("_local/control/server") / table_folders[name] / name
            updated = append_holyking_table(name, raw, (master_patch / "backup" / relative).read_bytes(),
                                            (master_patch / relative).read_bytes(), new_ids,
                                            card_ids=card_ids if dual_cards else None, role_rules=role_rules)
        elif name == "card.csv":
            backup_rows = mod2.read_rows((master_patch / "backup/_local/control/server/cn602-card-master/card.csv").read_bytes())
            originals = {card_id: mod2.unique_row(old_rows, card_id) for card_id in mod2.CARD_IDS}
            replacements = {}
            for card_id, original_card in originals.items():
                baseline_card = mod2.unique_row(backup_rows, card_id)
                require(original_card == baseline_card, f"Unreviewed client card difference: {card_id}")
                replacements[card_id] = mod2.unique_row(source_rows[name], card_id)
            updated = mod2.replace_cards(raw, replacements, originals)
        else:
            additions = [r for r in source_rows[name] if r and r[0] in new_ids]
            require(additions, f"No patch rows in {name}")
            if name in {"skill_player.csv", "support_skill.csv"}:
                conditions = {r[i] for r in old_rows if len(r) >= 50 for i in (36, 42)}
                validate_skill_variants(additions, conditions)
            else:
                validate_role_counts(additions)
                known_functions = {r[8] for r in old_rows if len(r) >= 33}
                require(all(r[8] in known_functions for r in additions), "Effect absent from platform master")
            updated = raw + (b"\n" if not raw.endswith(b"\n") else b"") + encode_rows(additions, encoding)
        expected[name] = updated
        asset.m_Script = updated.decode("utf-8", "surrogateescape")
        asset.save()
        changed[obj.path_id] = name
    require(expected.keys() == table_folders.keys(), "All target tables must be updated")
    rebuilt = next(iter(env.files.values())).save(packer="original")
    check = UnityPy.load(rebuilt)
    after = {o.path_id: sha(o.get_raw_data()) for o in check.objects}
    require(before.keys() == after.keys(), "Bundle object inventory changed")
    require({i for i in before if before[i] != after[i]} == set(changed),
            "Unrelated bundle objects changed")
    verified = set()
    for obj in check.objects:
        if obj.path_id in changed:
            asset = obj.read()
            require(asset.m_Script.encode("utf-8", "surrogateescape") == expected[asset.m_Name],
                    f"Round-trip failed: {asset.m_Name}")
            verified.add(asset.m_Name)
    require(verified == expected.keys(), "Missing round-trip tables")

    old_profile = copy.deepcopy(profile)
    bundle["bytes"], bundle["sha256"], bundle["crc32"] = len(rebuilt), sha(rebuilt), f"{zlib.crc32(rebuilt):08X}"
    catalog_lines = catalog.splitlines(keepends=True)
    indices = [i for i, line in enumerate(catalog_lines) if line.startswith(b"<b>,main_c/container.dat,")]
    require(len(indices) == 1, "Expected one master catalog entry")
    index = indices[0]
    fields = catalog_lines[index].rstrip(b"\r\n").split(b",")
    fields[2], fields[4] = bundle["crc32"].encode(), str(bundle["bytes"]).encode()
    catalog_lines[index] = b",".join(fields) + b"\n"
    rebuilt_catalog = gzip.compress(b"".join(catalog_lines), mtime=0)
    profile["catalog"]["bytes"], profile["catalog"]["sha256"] = len(rebuilt_catalog), sha(rebuilt_catalog)
    profile["content_id"] = content_id(profile, movie)
    require(profile["content_id"] != old_profile["content_id"], "Content version did not change")

    files = {
        f"platform/{args.platform}/bundles/main_c/container.dat": rebuilt,
        f"platform/{args.platform}/catalog.dat": rebuilt_catalog,
        f"platform/{args.platform}/delivery.json": (json.dumps(profile, ensure_ascii=False, indent=2) + "\n").encode(),
    }
    receipt = {
        "card_ids": sorted(card_ids),
        "preserved_card_ids": sorted(preserved_card_ids),
        "spec_sha256": patch_receipt["spec_sha256"],
        "scope": scope,
        "old_content_id": old_profile["content_id"],
        "content_id": profile["content_id"],
        "source_master_sha256": source_pins,
        "changed_text_assets": sorted(expected),
        "unchanged_bundle_objects": len(before) - len(changed),
        "client_schema_compatible": True,
        "known_limit": "Schema and resource checks do not replace in-game display and battle verification.",
        "files": {},
    }
    for relative, data in files.items():
        old = (server / relative).read_bytes()
        target = output / "overlay" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        backup = output / "backup" / relative
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(old)
        require(target.read_bytes() == data and backup.read_bytes() == old, "Written-file verification failed")
        receipt["files"][relative] = {"before_sha256": sha(old), "after_sha256": sha(data), "bytes": len(data)}
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
