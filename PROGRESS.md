# Progress

## 当前状态
- 功能分支 `codex/e-deepseek` 基于 `develop` 的 `025236e`（PR #10）；真实 DeepSeek 单回合已由操作者验证。
- 命令行已支持每局 25 次请求、48,000 token 提示与 60,000 token 后停止请求；无 Key 实际走完十回合。
- 本地 Ruff、格式、mypy 与 150 项测试通过；已覆盖耗尽后零额外请求且可走到结局。
- 加载器支持目录扫描与失败隔离，插件事件转成 `core.legacy` 旧回合类型；`get_current_event()` 仍只返回基础事件。
- `docs/plugin-spec.md` 定义 `api_version = "1"`：唯一效果 `cultivation_delta`，每个事件 2–4 个选项，ID 带插件命名空间。
- Web 仍走 `LegacyGameState`，新 Web 与存档迁移未开始。

## 下一步
- C 按契约接示例插件（PR #4），把插件事件接入候选与回合。
- A：筛选边界、移动、世界线与第 3/6/10 年节点。
- D 迁移新版 Web 与存档后，E 联调临时 Key、后备提示、选后零模型调用和刷新恢复，再接内容提案与评审 agent。

## 已知问题
- 基础 10 回合可达性、`time_slots`、权重 0、更多效果和世界线节点未完成。
- 插件加载器尚未接入 Web/回合；公开说明书、独立扩展未落地。
- LICENSE、最终设计文档、发行物、真模型和 Review 闭环待验收。
