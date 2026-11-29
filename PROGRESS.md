# Progress

## 当前状态
- 已实现筛选、基础地点/3 条种子、`start_new_game()` 与 `prepare_turn()`。
- `GameState.pending` 锁定本回合事件和展示文字；再次准备不重抽。
- 开局准备后只会出现村口事件；不推进年份，不应用效果。
- 旧 `new_game()` / Web 固定事件流程未改。
- 草稿分支 `feat/seed-contract-draft` 仍未合并。

## 下一步
- 实现 `submit_choice()`：核对 pending、调用 `apply_seed_choice()`、清掉待选。
- 步骤 4 同时把修为钳在 ≥0。
- 步骤 5 前再补事件或换地点效果，否则 10 回合只能重复村口两条。

## 已知问题
- 条件 DSL 尚未实现；带 `conditions` 的事件当前不能进入候选池。
- `cultivation_delta` 尚无下限；开局修为 0 时选强撑选项会变成负数。
- 生成校验仅支持 cultivation_delta 和 luck_delta；种子回合应用仅支持 cultivation_delta。
- 新 `GameState` 的 Web 对接和后续存档迁移尚未完成。
- `AGENTS.md` 引用的 `docs/plugin-prd-v1.md`、`docs/plugin-spec.md` 与 `docs/adr/` 当前不存在。
