# Progress

## 当前状态
- 已实现筛选、基础开局、`prepare_turn()` 与 `submit_choice()`。
- 提交选择会核对待选回合，效果只从 SeedEvent 读取，修为下限为 0。
- 结算后 pending 为空，不自动锁定下一回合；旧 Web 仍走 LegacyGameState。
- 草稿分支 `feat/seed-contract-draft` 仍未合并。

## 下一步
- 实现回合上限、世界线迁移和结局判定，使 10 次选择能走完一局。
- 步骤 5 前再补事件或换地点效果，否则只能重复村口两条。
- 之后再接 AI Mock、事件簿/伏笔完善、新版存档与 Web。

## 已知问题
- 条件 DSL 尚未实现；带 `conditions` 的事件当前不能进入候选池。
- 生成校验仅支持 cultivation_delta 和 luck_delta；种子回合应用仅支持 cultivation_delta。
- 新 `GameState` 的 Web 对接和后续存档迁移尚未完成。
- `AGENTS.md` 引用的 `docs/plugin-prd-v1.md`、`docs/plugin-spec.md` 与 `docs/adr/` 当前不存在。
