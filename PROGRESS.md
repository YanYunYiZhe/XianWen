# Progress

## 当前状态
- 草稿分支 `feat/seed-contract-draft` 已 rebase 到最新 `develop`，暂不合并。
- 已实现受控内容草案、策略结构、确定性校验和正式 ID 分配。
- 已实现 ValidatedGeneratedContent 到 GeneratedContentStore 的原子登记。
- `core/` 已按 state、events、generation、legacy 分包，原有核心导入入口保持不变。
- Web 仍运行 LegacyGameState 固定事件流程，新 GameState 核心路径尚未接入 Web。
- 拆包后 66 个测试、ruff、format、mypy 和 build 均通过。

## 下一步
- 实现候选种子筛选，从基础与生成内容中选出 2-3 个候选。
- 接入 AI Mock，返回 ContentGenerationDraft 并验证失败回退。
- 补充存档序列化与恢复测试。

## 已知问题
- 条件 DSL 和 `StateRequirement` 求值器尚未实现。
- `StandardEffect` 白名单和数值边界尚未冻结。
- 生成校验仅支持 cultivation_delta 和 luck_delta；种子回合应用仅支持 cultivation_delta。
- 生成事件已能转换为 SeedEvent，下一步实现候选种子筛选。
- 新 `GameState` 的 Web 对接和后续存档迁移尚未完成。
- `AGENTS.md` 引用的 `docs/plugin-prd-v1.md`、`docs/plugin-spec.md` 与 `docs/adr/` 当前不存在。
