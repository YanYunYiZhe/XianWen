# Progress

## 当前状态
- `develop` HEAD `f892710`：新版核心步骤 1–7 与 A–E 分工文档已就位。
- PR #5（插件契约）和 #9（加载器）已 rebase 到 `f892710`，GitHub Actions 通过，待 Review 合并。
- 加载器、注册表和测试改用 `core.legacy` 旧回合接口；`get_current_event()` 仍只返回基础事件。
- Web 仍走 `LegacyGameState`，新 Web 与存档迁移未开始。

## 下一步
- C 复审 PR #5；合并后再 rebase #9，`docs/plugin-spec.md` 会随 #5 进入 `develop`。
- A、C 审核 #9；加载器合并后 C 再接示例插件（PR #4）。
- A：筛选边界、移动、世界线与第 3/6/10 年节点。

## 已知问题
- 基础 10 回合可达性、`time_slots`、权重 0、更多效果和世界线节点未完成。
- 插件加载器尚未接入 Web/回合；公开说明书、独立扩展未落地。
- LICENSE、最终设计文档、发行物、真模型和 Review 闭环待验收。
