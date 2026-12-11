# 本仓库的分支约定

- 日常开发、魔改、文档和工作流修改统一在 `codex/modded` 分支进行。修改前先检查当前分支。
- `origin` 指向自己的 fork：`https://github.com/Kis95ic/kairisei-ma-ch.git`。
- `upstream` 指向原作者：`https://github.com/kuuhaku1314/kairisei-ma-ch.git`，仅用于拉取，禁止向其推送。
- `main` 专用于同步原作者的 `main`。不要在 `main` 提交魔改，也不要将 `codex/modded` 合并进 `main`。
- GitHub 默认分支使用 `codex/modded`，使该分支中的 `.github/workflows/sync-upstream.yml` 能按计划执行，同时保持 `main` 不包含本仓库的配置提交。
- 自动同步计划为每小时第 17 分钟，也支持在 GitHub Actions 中手动运行。它只更新 GitHub 上的 `main`，不会自动修改本机文件或开发分支。
- GitHub 定时任务可能延迟；公开仓库长期无活动（60 天）时可能被停用。可在 Actions 页面重新启用；同步冲突或权限错误需要人工处理。

## 卡牌技能调整

- 新增或魔改卡牌时，按技能槽规范选用效果、核算槽位，按技能描述规范编写和验收文案。新遇到的原生效果须先核对行为和槽数，补入规范后再使用。[卡牌技能槽规范](docs/CARD_SKILL_SLOTS.md) · [卡牌技能描述规范](docs/CARD_SKILL_DESCRIPTION.md)
- 卡牌魔改只使用现有技能效果、条件和槽位，禁止修改战斗结算逻辑。
- 方案超出原生槽位限制时，先由用户调整效果或槽位分配。

## 累计发布包

- 发布目录包含可覆盖现有服务端根目录的 `KairiseiMA-Server-Update.zip`。ZIP 根目录包含 Windows amd64、Linux amd64、Linux arm64 服务端程序、部署脚本和 `release-manifest.json`。`resource-set/` 包含完整的服务端卡牌与战斗主表、运行时数据及 `resource-set.json`。`platform/pc/` 和 `platform/android/` 分别包含 master bundle、catalog、delivery 和本次更新所需的配套资源。保留相对于服务端根目录的部署路径。
- ZIP 同级包含 `README.md`、相对基线的源码补丁、相关卡牌设计文档与技能规范、`release.json`、`SHA256SUMS.txt`、`verification/`。`README.md` 写明适用版本、变更内容、覆盖安装及回退步骤。`release.json` 记录源码基线、卡牌 ID、两平台内容 ID、文件校验和及验收状态。`verification/` 保存构建、测试、资源回读和补丁校验记录。
- 发布前按服务端资源清单核对主表及资源文件，回读 PC／Android 的主表并校验内容 ID，核对 ZIP 与随包文件的 SHA-256，并在干净基线上验证源码补丁可应用。发布说明记录 PC／Android 的卡组界面、技能详情与实际战斗验收状态。

## 日常开发

```powershell
git switch codex/modded
git pull --ff-only
# 完成修改并检查后，选择需要提交的文件。
git add <文件路径>
git commit -m "说明本次修改"
git push
```

需要将原作者的新代码纳入魔改分支时，先提交或妥善保存当前工作，再执行：

```powershell
git fetch upstream
git switch codex/modded
git merge upstream/main
# 解决冲突并完成测试后推送。
git push
```

不要自动将上游更新合并到魔改分支。保留现有魔改，按需合并并验证兼容性。
