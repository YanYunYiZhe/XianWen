# Progress

## 当前状态
- `develop` HEAD `9d8d6d2`：PR #5（插件契约）与 #9（加载器）已合并，GitHub Actions 通过。
- 加载器支持目录扫描与失败隔离，插件事件转成 `core.legacy` 旧回合类型；`get_current_event()` 仍只返回基础事件。
- `docs/plugin-spec.md` 定义 `api_version = "1"`：唯一效果 `cultivation_delta`，每个事件 2–4 个选项，ID 带插件命名空间。
- Web 仍走 `LegacyGameState`，新 Web 与存档迁移未开始。

## 下一步
- C 按契约接示例插件（PR #4），把插件事件接入候选与回合。
- A：筛选边界、移动、世界线与第 3/6/10 年节点。
- D：迁移新版 Web 与存档；E：复核 CI 并接主模型与评审 agent。

## 已知问题
- 基础 10 回合可达性、`time_slots`、权重 0、更多效果和世界线节点未完成。
- 插件加载器尚未接入 Web/回合；公开说明书、独立扩展未落地。
- LICENSE、最终设计文档、发行物、真模型和 Review 闭环待验收。
