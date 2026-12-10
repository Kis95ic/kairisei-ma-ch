# 本仓库的分支约定

- 日常开发、魔改、文档和工作流修改统一在 `codex/modded` 分支进行。修改前先检查当前分支。
- `origin` 指向自己的 fork：`https://github.com/Kis95ic/kairisei-ma-ch.git`。
- `upstream` 指向原作者：`https://github.com/kuuhaku1314/kairisei-ma-ch.git`，仅用于拉取，禁止向其推送。
- `main` 专用于同步原作者的 `main`。不要在 `main` 提交魔改，也不要将 `codex/modded` 合并进 `main`。
- GitHub 默认分支使用 `codex/modded`，使该分支中的 `.github/workflows/sync-upstream.yml` 能按计划执行，同时保持 `main` 不包含本仓库的配置提交。
- 自动同步计划为每小时第 17 分钟，也支持在 GitHub Actions 中手动运行。它只更新 GitHub 上的 `main`，不会自动修改本机文件或开发分支。
- GitHub 定时任务可能延迟；公开仓库长期无活动（60 天）时可能被停用。可在 Actions 页面重新启用；同步冲突或权限错误需要人工处理。

## 卡牌技能调整

- 新增或魔改卡牌时，按[卡牌技能槽规范](docs/CARD_SKILL_SLOTS.md)选用效果、写技能描述并核算槽位。新遇到的原生效果须先核对行为和槽数，补入规范后再使用。
- 卡牌魔改只使用现有技能效果、条件和槽位，禁止修改战斗结算逻辑。
- 方案超出原生槽位限制时，先由用户调整效果或槽位分配。

## 累计发布包

- 卡牌累计更新按 `release/CardBalance80-2.0.4-20261208` 的正式发布结构打包，不只归档客户端资源补丁。
- 发布目录应包含可覆盖现有服务端的 `KairiseiMA-Server-Update.zip`，内含 Windows amd64、Linux amd64、Linux arm64 服务端程序、完整服务端资源主表、PC 与 Android 平台资源及部署脚本。
- 同一发布目录包含发布说明、相对基线源码补丁、相关卡牌设计文档、`release.json`、`SHA256SUMS.txt` 和构建／测试／资源回读验证记录。
- 发布前校验服务端资源清单、PC／Android 内容 ID、归档文件校验和及源码补丁；设备验收未执行时在发布说明中明确记录。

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
