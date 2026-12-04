"""Package the reviewed 60-card release without touching installed games or saves."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import zipfile

def require(ok,message):
    if not ok: raise ValueError(message)

def sha(raw): return hashlib.sha256(raw).hexdigest()
def file_sha(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""): h.update(block)
    return h.hexdigest()
def encoded(obj):return (json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode("utf-8")
def safe_name(name):
    p=PurePosixPath(name)
    require(not p.is_absolute() and ".." not in p.parts and "\\" not in name and ":" not in name,f"Unsafe ZIP path {name}")
def read_json(path):return json.loads(path.read_text(encoding="utf-8-sig"))

def build(args):
    repo=Path(__file__).resolve().parents[1]
    output=args.output.resolve()
    require(not output.exists(),"Output already exists; choose a fresh directory")
    require(output.is_relative_to(repo),"Release output must stay inside this workspace")
    git=lambda *a:subprocess.check_output(["git",*a],cwd=repo)
    require(git("branch","--show-current").strip()==b"codex/modded","Expected codex/modded")
    base=git("rev-parse","main").decode().strip()
    generated=args.generated.resolve()
    master=read_json(generated/"resource-set/patch.json")
    require(master["schema"]==2 and len(master["cards"])==60 and not master["deferred_card_ids"],"Incomplete master patch")
    spec=repo/"docs/CARD_MODDING_2.md"
    require(file_sha(spec)==master["spec_sha256"],"Final spec differs from generated patch")
    overrides={}
    for relative,entry in master["files"].items():
        path=generated/"resource-set"/relative
        require(file_sha(path)==entry["after_sha256"],f"Master checksum {relative}")
        overrides["resource-set/"+relative]=path
    overrides["resource-set/resource-set.json"]=generated/"resource-set/resource-set.json"
    platform_receipts={}
    for platform in ("pc","android"):
        receipt=read_json(generated/platform/"receipt.json")
        require(receipt["spec_sha256"]==master["spec_sha256"] and len(receipt["card_ids"])==60,"Platform spec mismatch")
        platform_receipts[platform]=receipt
        for relative,entry in receipt["files"].items():
            path=generated/platform/"overlay"/relative
            require(file_sha(path)==entry["after_sha256"],f"Platform checksum {relative}")
            overrides[relative]=path
    for name in ("kairi-server.exe","kairi-server-linux-amd64","kairi-server-linux-arm64"):
        path=repo/"_local/bin"/name
        require(path.is_file(),f"Missing built server {name}")
        overrides[name]=path

    with zipfile.ZipFile(args.server_update) as original:
        names=original.namelist()
        require(len(names)==len(set(n.casefold() for n in names)),"Duplicate original ZIP entries")
        for name in names:
            safe_name(name)
            require(name not in ("deployment.json","cdn.json") and not name.startswith(("_local/data/","client-data/")),"Author update contains mutable state")
        release= json.loads(original.read("release-manifest.json"))
        require(release["server_version"]=="2.0.4" and release["client_version"]=="2.0.4","Expected author 2.0.4 baseline")
        inventory={r["path"]:r for r in release["files"]}
        baseline=read_json(generated/"resource-set/backup/resource-set.json")
        require(all(inventory.get("resource-set/"+r["path"],{}).get("sha256")==r["sha256"] for r in baseline["files"]),"Author release and master baseline differ")
        output.mkdir(parents=True)
        report={"schema":1,"name":"CardMod2 final 60-card release","base_main":base,
                "source_head":git("rev-parse","HEAD").decode().strip(),"spec_sha256":master["spec_sha256"],
                "server_version":"2.0.4","client_version":"2.0.4","card_ids":sorted(r["card_id"] for r in master["cards"]),
                "client_binaries":"Unmodified author 2.0.4 Windows and signed Android; card changes are delivered by the paired server",
                "platform_content_ids":{p:r["content_id"] for p,r in platform_receipts.items()},
                "device_battle_tested":False,"artifacts":{}}
        for relative,path in overrides.items():
            inventory[relative]={"path":relative,"bytes":path.stat().st_size,"sha256":file_sha(path)}
        release["files"]=sorted(inventory.values(),key=lambda r:r["path"])
        release["resource_set_sha256"]=file_sha(overrides["resource-set/resource-set.json"])
        payload={name:original.read(name) for name in names if not name.endswith("/") and name not in overrides and name!="release-manifest.json"}
        for name,data in payload.items():
            require(name in inventory and sha(data)==inventory[name]["sha256"],f"Original update file not pinned: {name}")
        payload.update({name:path.read_bytes() for name,path in overrides.items()})
        payload["release-manifest.json"]=encoded(release)
        server_zip=output/"KairiseiMA-Server-Update.zip"
        with zipfile.ZipFile(server_zip,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as out:
            for name,data in sorted(payload.items()):out.writestr(name,data)
        with zipfile.ZipFile(server_zip) as check:
            require(set(check.namelist())==set(payload),"ZIP inventory changed")
            for name in check.namelist():
                require(sha(check.read(name))==sha(payload[name]),f"ZIP verification {name}")
        report["server_zip_entries"]=len(payload)
    del payload
    # Preserve the signed originals. No private installation or player data is read.
    for source,name in ((args.windows,"KairiseiMA-Windows.zip"),(args.android,"KairiseiMA-Android.apk")):
        with zipfile.ZipFile(source) as archive:
            require(archive.testzip() is None,f"Invalid original archive {source}")
            for entry in archive.namelist():safe_name(entry)
            if name.endswith(".zip"):
                require(json.loads(archive.read("client-data/client-storage.json"))=={"format":1,"application_id":"local.kairisei.clientrebuild.unity6"},"Client contains non-template storage")
                require(archive.read("client-data/data/local_server.txt").strip()==b"127.0.0.1:26040","Client contains non-template address")
        shutil.copyfile(source,output/name)
        require(file_sha(source)==file_sha(output/name),"Original client copy changed")

    # Include tracked changes and newly added source files without touching Git staging.
    diff=git("diff","--binary","main","--",".")
    untracked=git("ls-files","--others","--exclude-standard","-z").decode().split("\0")
    for name in filter(None,untracked):
        require(name.startswith(("tools/","server/","docs/")),"Unexpected untracked file; review before packaging: "+name)
        result=subprocess.run(["git","diff","--no-index","--binary","--","/dev/null",name],cwd=repo,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        require(result.returncode==1,"Unable to export new source: "+name)
        diff+=result.stdout
    patch=output/"CardMod2-from-main.patch"
    patch.write_bytes(diff)
    index=generated/"release-check.index"
    require(not index.exists(),"Patch validation index already exists")
    env=dict(os.environ,GIT_INDEX_FILE=str(index))
    subprocess.run(["git","read-tree","main"],cwd=repo,env=env,check=True)
    subprocess.run(["git","apply","--cached","--check",str(patch)],cwd=repo,env=env,check=True)
    shutil.copyfile(spec,output/spec.name)
    evidence=output/"verification"
    evidence.mkdir()
    for name in ("python-tests.log","go-test.log","go-card-final.log","go-vet.log","go-full-input.log","build-server.log","build-linux.log","apk-signature.log","apk-version.log","pc-build.log","android-build.log"):
        if (generated/name).is_file():shutil.copyfile(generated/name,evidence/name)
    for platform in ("pc","android"):
        (evidence/(platform+"-receipt.json")).write_bytes(encoded(platform_receipts[platform]))
    (evidence/"master-receipt.json").write_bytes(encoded(master))
    note=f"""# 卡牌魔改2最终配套包

本包实装最终MD的12组60张卡，火属性莫德雷德也包含在内。基于本地main提交 {base}（作者2.0.4），源码差异含codex/modded相对main的既有修改及本次新增文件。

本次修订将十组本体普通技能及绝技统一为5C，加拉哈德衍生卡为7C；包含已确认的接近零起步的1–99级线性成长曲线、按等级取值的原生技能描述，以及60张卡和25个祝福／衍生程序的缩略显示修复。珀西瓦尔缩略显示增益点数，兰斯洛特显示降抗点数；其余显示口径见最终MD。

本包移除高文、欧文、卡拉德克、佩里亚丝的队长减费，加入按职业定位的常驻效果；同时保留兰斯洛特追伤与降抗同值、崔斯坦3回合3枚护盾，以及独立被动描述中的能量用词与条件标题整理。版本仍为2.0.4；服务端包沿用作者2.0.4累计更新内容并加入本分支全部魔改，源码补丁完整包含相对上述main的差异。

保留既有修订：加拉哈德衍生卡与兰斯洛特祝福恢复原生物理攻击的斩击动画与优先级；帕罗米德祝福的双攻、双伤害上限均为99级100000，独立被动加入初始抽牌；佩里亚丝取消圆桌检索，盗贼分支保留原降抗并增加全队3回合双攻各250000，佣兵分支物理／魔法增幅各最多10次；珀西瓦尔双攻、双防改为叠加自身当前HP的25%。以上均覆盖五种属性，点数继续按最终MD成长。

追加修订：高文原检索条件替换为全队圣剑解放增加20%；卡拉德克取消检索，改为全队3回合双伤害上限各提升50000、魔法伤害提升50000（99级基础值），原条件下分别为基础的2倍／3倍。

崔斯坦独立被动在自身主卡组本属性卡至少5张时，改为己方全员受到对应属性的物理与魔法伤害减免10%；火版防护风属性，其他属性版本按最终MD对应。自身防御提升强化与初始抽牌保持原有范围。

本轮修订：莫德雷德普遍减费门槛降至原始能量4；加拉哈德、加雷斯、帕罗米德加入自身原始能量≥4的卡牌减1，基础／强化档及非队长均生效。加拉哈德移除全队物攻+50000，强化档物理伤害上限改为+50000；加雷斯按确认移除强化档全队HP上限+12000，保留初始抽牌及原有降抗／双降攻强化。莫德雷德与贝德维尔在原始能量合计≥15时同时叠攻与七次攻击；两者均100%连携成长、攻击前降抗1200000，炽热时削热20%替换圣剑＋50%。强化被动改为所有系列原始能量≥9减2。崔斯坦按任意出卡1／2／3枚采用15%／18%／21%魔攻叠防，祝福任意出卡≥2枚触发。均覆盖五种属性。

本次EX修订：60张魔改卡的满档EX由22%改为27%（15张）、32%改为37%（45张），同步描述和实际效果。满档仍在忠诚度100%时生效，较低忠诚度档位保持原值。满档EX为这60张卡单独配置，不影响共用原EX的其他卡牌。

## 文件
- KairiseiMA-Server-Update.zip：作者2.0.4累计更新内容，加上本次60张卡的服务端主表、PC与Android各自的热更新资源、重新编译的Windows/Linux amd64/Linux arm64服务端。
- KairiseiMA-Windows.zip：作者2.0.4完整Windows客户端，程序与原包一致。
- KairiseiMA-Android.apk：作者2.0.4原签名完整APK，文件与原包一致。
- CARD_MODDING_2.md：唯一最终技能说明，含等级公式和槽数。
- CardMod2-from-main.patch：相对上述main的源码补丁，已通过git apply --cached --check。
- SHA256SUMS.txt、release.json、verification：文件校验与构建验证记录。

## 更新
1. 先备份服务端存档和部署配置，停止服务端。
2. 在已有作者2.0.0完整服务端（或其后2.0.x版本）根目录解压覆盖服务端更新包。本包合入作者2.0.4累计更新；不能当作首次安装的完整资源包。包内不含deployment.json、cdn.json、玩家存档或数据库。
3. 启动服务端，确认客户端连接的是这个服务端。两平台delivery的content_id均已改变，客户端重新登录时应重新取得对应目录与主数据资源。远程CDN部署需要同步本次platform资源及目录，避免仍命中旧CDN数据。
4. Windows更新：保留原client-data整个文件夹，再替换其余程序文件。ZIP内client-data仅为作者空白初始模板，已有用户不要用模板覆盖自己的数据。
5. Android更新：APK保留作者签名，可覆盖同签名安装；已经安装作者2.0.4时无须重装。手机应连接可访问的服务端IP，不能使用电脑的127.0.0.1。
6. 本次魔改由配套服务端下发；只替换Windows程序或APK、仍连接未更新服务端，不会获得新技能。

## 已确认的规则
- 珀西瓦尔独立被动HP上限增益为全等级固定12000；加雷斯的该项增益已移除。
- 帕罗米德99级最高档HP增益为100000；珀西瓦尔祝福和佩里亚丝富豪档也为100000。
- 欧文奋起：满足主卡组条件时开局赋予全队，整场战斗各可发动1次，恢复各自30%HP；没有9回合到期。
- 主体、祝福、衍生卡分别遵守5分支／每分支5槽／最多2直接条件；独立被动保留基础／强化2档，高文、欧文、卡拉德克、佩里亚丝均改为无队长条件的2个分支。
- 上述四组删除队长减费，新增强化档均为15%的职业支援。佩里亚丝两档均提供全队HP上限＋12000、本属性恢复效果强化15%、开局圣剑解放＋15%；自身主卡组圆桌至少2张时，额外提供全队双降攻效果减免各15%。
- 兰斯洛特追加伤害与降抗各级同值，99级普通／强化为240000／1200000。
- 崔斯坦全队对应属性全护盾改为3回合、3枚，游戏内描述不展示阈值说明。
- 崔斯坦强化档独立被动的对应属性物理／魔法减伤10%作用于全队；条件仍为自身主卡组本属性卡至少5张。
- 加拉哈德选非富豪时，全队本属性物理／魔法伤害各增幅20%，持续3回合、各最多10次；选富豪时仅向所选对象发衍生卡。加拉哈德衍生卡为7C物理刀、敌全体4段；兰斯洛特祝福为敌全体7段物理攻击。两者CALL使用原生物理攻击动画与优先级。
- 帕罗米德祝福双攻与双上限各为G(100000,L)，持续3回合；基础／强化独立被动均含初始抽牌。
- 佩里亚丝所有分支均取消圆桌检索；选盗贼时保留敌全体3回合降抗R(1200000,L)，另使全队双攻各提升R(250000,L)、持续3回合；选佣兵时全队本属性物理／魔法伤害各增幅20%，持续3回合、各最多10次。
- 珀西瓦尔出卡时双攻、双防各为200×L＋自身当前HP×25%，持续4回合。
- 高文仅在自身本属性出卡至少2张时，为全队加槽20，替换原圆桌检索，4连携时仍只加20。
- 卡拉德克取消圆桌检索，双伤害上限与魔攻均按R(50000,L)成长，原本属性2张／4连携条件各额外增加1倍基础值，降抗和全队加槽20继续保留。
- 攻击与降抗使用卡牌属性；防护属性按最终MD的火→风、冰→火、风→冰、光→暗、暗→光对应。

## 验证范围
验证项目与结果以verification中的本次构建日志为准；文件生成与校验不等同于设备战斗实测。
尚未完成Windows客户端界面和Android真机战斗验收。保留原客户端程序不代表本次60张卡已经过真机实战验证。

## 回退
停服后恢复更新前备份的服务端主表、resource-set.json、两平台资源与delivery/catalog、release-manifest.json及服务端程序。客户端重新登录取得旧版资源。不要删除玩家存档或client-data。
"""
    (output/"安装说明.md").write_text(note,encoding="utf-8")
    for path in sorted(output.rglob("*")):
        if path.is_file():
            report["artifacts"][path.relative_to(output).as_posix()]={"bytes":path.stat().st_size,"sha256":file_sha(path)}
    (output/"release.json").write_bytes(encoded(report))
    entries=sorted(p for p in output.rglob("*") if p.is_file())
    (output/"SHA256SUMS.txt").write_text("".join(file_sha(p)+"  "+p.relative_to(output).as_posix()+"\n" for p in entries),encoding="utf-8")
    print(json.dumps({"output":str(output),"base_main":base,"server_entries":report["server_zip_entries"],"packages":[{"name":p.name,"bytes":p.stat().st_size,"sha256":file_sha(p)} for p in entries if p.suffix in (".zip",".apk",".patch")]},ensure_ascii=False,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("server-update","windows","android","generated","output"):p.add_argument("--"+name,type=Path,required=True)
    build(p.parse_args())
