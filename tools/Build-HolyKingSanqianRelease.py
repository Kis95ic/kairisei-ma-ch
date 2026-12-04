"""Package an independently reversible Sanqian overlay for the reviewed hotfix."""
import argparse
import importlib
import json
from pathlib import Path
import subprocess
import zipfile

patch = importlib.import_module("Build-HolyKingSanqianPatch")
release = importlib.import_module("Build-CardMod2Release")
require, sha, encoded = release.require, release.sha, release.encoded


def rebase_overlay(overlay, backup, previous_release, baseline_sha256):
    """Produce a checked delta after applying prior Sanqian releases in order."""
    chain = previous_release if isinstance(previous_release, (list, tuple)) else [previous_release]
    installed = backup.copy()
    for source in chain:
        with zipfile.ZipFile(source) as archive:
            names = archive.namelist()
            require(len(names) == len(set(n.casefold() for n in names)), "Duplicate previous ZIP names")
            receipt = json.loads(archive.read("release.json"))
            require(receipt.get("kind") == patch.KIND and set(receipt["card_ids"]) == patch.CARD_IDS and
                    receipt["baseline_update_sha256"] == baseline_sha256 and
                    bool(receipt["files"]) and receipt["files"].keys() <= overlay.keys(),
                    "Previous release does not match this Sanqian baseline")
            for name, pin in receipt["files"].items():
                old = archive.read("overlay/" + name)
                require(sha(old) == pin["after_sha256"] and sha(installed[name]) == pin["before_sha256"],
                        "Previous release checksum differs: " + name)
                installed[name] = old
    changed = {name: raw for name, raw in overlay.items() if raw != installed[name]}
    previous = {name: installed[name] for name in changed}
    require(changed, "Previous release already contains these resources")
    return changed, previous


def build(generated, baseline_update, output, previous_release=None):
    repo = Path(__file__).resolve().parents[1]
    previous_releases = (list(previous_release) if isinstance(previous_release, (list, tuple))
                         else [previous_release] if previous_release else [])
    generated, output = generated.resolve(), output.resolve()
    require(not output.exists() and output.is_relative_to(repo) and
            not output.is_relative_to(generated) and not generated.is_relative_to(output),
            "Output must be a new workspace directory outside the generated resources")
    require(subprocess.check_output(["git", "branch", "--show-current"], cwd=repo).strip() == b"codex/modded",
            "Expected codex/modded")
    master = release.read_json(generated / "resource-set/patch.json")
    require(master.get("schema") == 3 and master.get("kind") == patch.KIND and
            {c["card_id"] for c in master["cards"]} == patch.CARD_IDS and
            master["spec_sha256"] == sha(patch.SPEC_PATH.read_bytes()), "Unreviewed Sanqian masters")
    overlay, backup, evidence = {}, {}, {"master-receipt.json": encoded(master)}
    for relative, pin in master["files"].items():
        release.safe_name(relative)
        raw = (generated / "resource-set" / relative).read_bytes()
        require(sha(raw) == pin["after_sha256"], f"Master checksum: {relative}")
        overlay["resource-set/" + relative] = raw
    require(len(overlay) == 7, "Expected six CSVs and the runtime master")
    manifest = (generated / "resource-set/resource-set.json").read_bytes()
    overlay["resource-set/resource-set.json"] = manifest
    receipts = {}
    for platform in ("pc", "android"):
        receipt = release.read_json(generated / platform / "receipt.json")
        require(receipt["spec_sha256"] == master["spec_sha256"] and
                set(receipt["card_ids"]) == patch.CARD_IDS and
                set(receipt["preserved_card_ids"]) == patch.mod2.CARD_IDS and
                set(receipt["changed_text_assets"]) == set(patch.TABLE_FOLDERS), "Platform scope differs")
        require(len(receipt["files"]) == 3, "Expected bundle, catalog and delivery")
        receipts[platform] = receipt
        evidence[platform + "-receipt.json"] = encoded(receipt)
        for relative, pin in receipt["files"].items():
            release.safe_name(relative)
            require(relative.startswith("platform/" + platform + "/"), "Wrong platform path")
            raw = (generated / platform / "overlay" / relative).read_bytes()
            require(sha(raw) == pin["after_sha256"], f"Platform checksum: {relative}")
            overlay[relative] = raw
    with zipfile.ZipFile(baseline_update) as archive:
        names = archive.namelist()
        require(len(names) == len(set(n.casefold() for n in names)), "Duplicate baseline ZIP names")
        for name in names:
            release.safe_name(name)
        original_release = archive.read("release-manifest.json")
        metadata = json.loads(original_release)
        require(metadata["server_version"] == metadata["client_version"] == "2.0.4", "Expected 2.0.4 baseline")
        inventory = {r["path"]: r for r in metadata["files"]}
        baseline_manifest = json.loads(archive.read("resource-set/resource-set.json"))
        reviewed_manifest = release.read_json(generated / "resource-set/backup/resource-set.json")
        actual = {r["path"]: r for r in baseline_manifest.pop("files")}
        reviewed = {r["path"]: r for r in reviewed_manifest.pop("files")}
        require(baseline_manifest == reviewed_manifest and actual.keys() == reviewed.keys(), "Baseline resource inventory differs")
        for path, pin in reviewed.items():
            if actual[path] != pin:
                require(path == "_local/control/server/cn602-battle-master/skill_player.csv", "Unreviewed resource difference: " + path)
        for relative, raw in overlay.items():
            if relative in names:
                old = archive.read(relative)
            else:
                # The cumulative update pins but omits this unchanged base-install table.
                require(relative == "resource-set/_local/control/server/cn602-card-master/card_collection.csv",
                        "Baseline ZIP lacks a required changed file: " + relative)
                old = (generated / "resource-set/backup" / relative.removeprefix("resource-set/")).read_bytes()
            require(sha(old) == inventory[relative]["sha256"], "Baseline ZIP checksum: " + relative)
            if relative.startswith("platform/"):
                platform = relative.split("/")[1]
                require(sha(old) == receipts[platform]["files"][relative]["before_sha256"], "Platform baseline differs")
            elif relative != "resource-set/resource-set.json":
                path = relative.removeprefix("resource-set/")
                expected = (generated / "resource-set/backup" / path).read_bytes()
                if path.endswith("/skill_player.csv"):
                    old_rows = patch.read_rows(old)
                    for row in old_rows:
                        if len(row) >= 50 and row[0].startswith("93"):
                            row[3] = row[3].replace("原始能量", "能量")
                    require(old_rows == patch.read_rows(expected), "Unreviewed round-table descriptions")
                else:
                    require(old == expected, "Server baseline differs: " + relative)
            backup[relative] = old
            inventory[relative] = {"path": relative, "bytes": len(raw), "sha256": sha(raw)}
        metadata["files"] = sorted(inventory.values(), key=lambda r: r["path"])
        metadata["resource_set_sha256"] = sha(manifest)
        overlay["release-manifest.json"] = encoded(metadata)
        backup["release-manifest.json"] = original_release
    baseline_sha256 = release.file_sha(baseline_update)
    if previous_releases:
        overlay, backup = rebase_overlay(overlay, backup, previous_releases, baseline_sha256)
    report = {"schema": 1, "kind": patch.KIND, "spec_sha256": master["spec_sha256"],
              "source_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo).decode().strip(),
              "baseline_update_sha256": baseline_sha256,
              "card_ids": sorted(patch.CARD_IDS), "device_battle_tested": False,
              "content_ids": {p: r["content_id"] for p, r in receipts.items()},
              "files": {name: {"before_sha256": sha(backup[name]), "after_sha256": sha(raw), "bytes": len(raw)}
                        for name, raw in overlay.items()}}
    if previous_releases:
        report["previous_release_chain_sha256"] = [release.file_sha(p) for p in previous_releases]
        report["previous_release_sha256"] = report["previous_release_chain_sha256"][-1]
    payload = {"overlay/" + name: raw for name, raw in overlay.items()}
    payload.update({"backup/" + name: raw for name, raw in backup.items()})
    payload.update({"verification/" + name: raw for name, raw in evidence.items()})
    for name in ("battle-test.log", "python-tests.log", "go-test.log", "go-vet.log", "verification.json", "skill-details.md"):
        if (generated / name).is_file():
            payload["verification/" + name] = (generated / name).read_bytes()
    payload["HOLY_KING_SANQIAN.md"] = patch.SPEC_PATH.read_bytes()
    payload["release.json"] = encoded(report)
    baseline_note = ("适用基线：已经按顺序安装 " + " → ".join(p.name for p in previous_releases) +
                     " 的服务端。本包只更新该版本之后变化的文件，不能跳过上述前置补丁。"
                     if previous_releases else
                     "适用基线：CardMod2-2.0.4-20261202-hotfix5 的配套服务端。保留原60张圆桌；仅同步其已批准的‘原始能量’→‘能量’描述整理。")
    payload["README.md"] = f"""# 圣王型 三千灵变：独立追加补丁

20张终阶卡：佣兵99873001–005、富豪006–010、盗贼011–015、歌姬016–020；每组火、冰、风、光、暗。通过现有后台搜索“圣王型 三千灵变”领取。

{baseline_note} 此包不是首次安装包，也不含新的客户端程序或APK。

费用修复：普通技能改为新卡专用定义，原效果保持；普通／觉醒费用统一为佣兵9C、富豪7C、盗贼9C、歌姬5C。只计本卡队长减费时，战斗中分别为6C／4C／6C／2C。其他圆桌卡及其共用技能不变。已领取的新卡不用重新领取。

普通技能描述修复：四职业、五属性共20张新卡均移除来源卡残留的“初始抽牌”一行。旧版本只有这行描述，没有对应的初始抽牌效果；该描述清理不改变普通技能效果、费用或HP被动。

佣兵／盗贼绝技修订（火、冰、风、光、暗全部覆盖）：单体450000＋主攻击力2000%的4次攻击，无视100%对应防御，连携成长100%；攻击前敌全体3回合本属性降抗1200000。基础／强化均为全队圣剑＋50%，任意存活敌人炽热时以敌全体削热20%替换。自身本属性2枚且4连携时，改为7次并逐段叠加另一攻击力2000%。移除佣兵双伤害上限提升、盗贼双降攻及魔攻4000%强化；富豪、费用和被动保持。点数为80级值，沿用原等级成长。

歌姬五属性祝福改为【祝福对象/2枚以上/敌方行动后发动】：祝福对象当回合出卡至少2张，不限属性或类别，包含施放本卡，不含Sphere或其他玩家出卡。未满足条件时不发动，4回合设置期限照常减少；圣剑30与解除效果保持。

安装前停止服务端并备份。先按 release.json 的 before_sha256 核对现有同路径文件；不一致时不要覆盖。将 overlay 文件夹内的内容复制到配套服务端根目录；不要把 backup 文件夹当作更新内容。远程CDN需要同时更新两平台 bundle、catalog、delivery。重新登录客户端获取新主表。不会自动发卡，不修改存档、数据库或部署配置。

回退：停服后恢复 backup 内的同路径文件，再重新登录。backup 来自指定基线；不要删除或覆盖玩家数据。Windows客户端和Android APK无需替换，卡牌内容由配套服务端下发。

已执行的验证见 verification。PC／Android资源重新解析及服务器战斗测试不等同于客户端界面或真机实战验收；本包尚未完成这两项设备验收。佣兵／歌姬HP被动为全等级固定全队上限＋12000，主卡非队长也生效，不含初始抽牌。
""".encode()
    payload["SHA256SUMS.txt"] = ("".join(f"{sha(raw)}  {name}\n" for name, raw in sorted(payload.items()))).encode()
    output.mkdir(parents=True)
    target = output / (output.name + ".zip")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, raw in sorted(payload.items()):
            archive.writestr(name, raw)
    with zipfile.ZipFile(target) as archive:
        require(set(archive.namelist()) == set(payload), "ZIP inventory changed")
        for name, raw in payload.items():
            require(archive.read(name) == raw, "ZIP read-back mismatch: " + name)
    for name in ("README.md", "release.json", "HOLY_KING_SANQIAN.md"):
        (output / name).write_bytes(payload[name])
    (output / "SHA256SUMS.txt").write_text(f"{release.file_sha(target)}  {target.name}\n", encoding="utf-8")
    return {"output": str(target), "bytes": target.stat().st_size, "files_changed": len(overlay), "sha256": release.file_sha(target)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generated", type=Path, required=True)
    parser.add_argument("--baseline-update", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous-release", type=Path, action="append",
                        help="prior Sanqian ZIP; repeat in installation order to emit the delta from the final version")
    args = parser.parse_args()
    print(json.dumps(build(args.generated, args.baseline_update, args.output, args.previous_release), ensure_ascii=False))
