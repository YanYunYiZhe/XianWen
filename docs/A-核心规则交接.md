# A 核心规则交接（步骤 1–7）

> 历史阶段材料：保留当时计划或实测，不代表当前完成状态，也不增加本次验收前置条件。当前范围见 [交付文档索引](交付文档索引.md)。

- 日期：2026-11-30
- 角色：A（核心规则）
- 分支：`feat/seed-contract-draft`（相对 `origin/feat/seed-contract-draft` 超前 6 个提交，**未推远程、未开 PR**）
- 最新提交：`be6256e` `feat: 实现事件簿模板摘要与伏笔到期调度`
- 本文件用途：新开对话后先读本文，再读 `PROGRESS.md` 与 `AGENTS.md`。不要从 `master` 直接改功能。

## 1. 一句话

新版 `GameState` 回合管线在核心侧已打通到步骤 7（筛选 → 开局 → 准备 → 提交 → 十年结局 → AI Mock → 事件簿/伏笔）。浏览器仍走旧 `LegacyGameState` / `new_game()`，玩家现在网页里玩不到这套新规则。

## 2. 新对话建议怎么开

1. 确认在分支 `feat/seed-contract-draft`，工作区干净。
2. `uv run ruff check .`、`uv run mypy src`、`uv run pytest`（上次全绿，约 123 passed）。
3. 先问用户下一步做哪一件：换地点/世界线，或步骤 8 存档，或步骤 9 接 Web。不要默认全做。
4. 继续「先讲例子、确认后再改文件」；提交仅在用户明确要求时做；不要 push。
5. 公开接口变更同步 `docs/接口文档.md`；契约变更同步 `docs/契约文档.md`；流程/边界同步 `docs/设计说明.md`；会话结束覆盖写 `PROGRESS.md` 三节。

## 3. 本线已落地的步骤

| 步骤 | 做什么 | 关键入口 |
| --- | --- | --- |
| 1 | 按地点/世界线/阶段/`StateRequirement` 筛选，最多 3 个候选 | `select_candidate_seeds` / `is_seed_eligible` |
| 2 | 2 地点 + 3 种子；开局在村口 | `start_new_game`、`BASE_SEEDS` |
| 3 | 锁定待选回合，刷新不重抽 | `prepare_turn`、`PendingTurn` |
| 4 | 提交选择；效果只来自种子；修为下限 0 | `submit_choice` → `apply_seed_choice` |
| 5 | 第 10 次结算后结束；修为 ≥ 5 入门，否则碌碌 | `MAX_TURNS`、`ending_id` |
| 6 | 可注入 Mock：叙事校验失败回退；内容校验通过才登记，只加版本不加年 | `TurnGenerator`、`xianwen.ai.mock.MockTurnGenerator` |
| 7 | 事件簿模板摘要；伏笔认证/到期进候选；打完记 `resolved` | `build_fallback_summary`、`certify_foreshadow`、`build_prepare_candidates` |

本线相关提交（新→旧）：

- `be6256e` 事件簿模板摘要与伏笔到期调度
- `1e2a019` AI Mock 与生成事件入池
- `a5c0287` 十年上限与两个基础结局
- `7584c9e` 锁定回合提交与修为下限
- `5af572d` 基础种子筛选、开局与回合锁定

## 4. 关键代码边界（不要打破）

- 依赖方向：`state ← events ← generation`。`xianwen.core` 是统一导入入口。
- `CoreWorldState` 是年份/回合/世界线/版本唯一权威；AI、插件、Web 不得直接改。
- 展示文字 ≠ 效果。`PendingTurn` 和叙事草稿没有 effects。
- `prepare_turn` 已有 pending 则原样返回（幂等），避免刷新重抽、重复登记。
- 本回合生成的事件下一回合才进池，不能立刻当成本回合选项。
- 内容登记：`validate_content_generation` → 正式 ID → `commit_generated_content`（版本 +1，年/回合不变）。
- 未知 `conditions` **失败关闭**（非空即不合格）。门槛用 `required_state` / `location_ids` / `worldline_id`。
- 旧 Web 路径：`new_game()` / `apply_choice()` / `LegacyGameState` **不要改来接新规则**，留给步骤 9 另接。
- Mock 在 `xianwen.ai`，核心只认 `TurnGenerator` / `ForeshadowAssessor` 协议。真实 LLM 是 E 的活。

## 5. 已澄清、按此实现的规则

1. 未知 `conditions`：失败关闭（A）。
2. 基础内容：3 条已评审种子 + 村口开局。
3. 修为下限：在提交时钳到 ≥ 0，不是步骤 2 做。
4. `prepare_turn` 与 `submit_choice` 分两步；提交后不自动准备下一回合。
5. 本步 AI 用 Mock，不调真模型。
6. 显示文本与效果分离。
7. 伏笔提案：**不自动埋**。必须由调用方给 `submit_choice(..., proposal=, assessor=)`，不递就不认证。
8. 伏笔到期：回收事件（匹配 `tags` 或 `base.foreshadow.mist_returns`）进入本回合 **2–3 条候选**，仍可能抽到日常；不独占整年。准备时把本回到期 ID 记在 `pending` 上。
9. `default_foreshadow_policy()`：总分 ≥ 60，活跃最多 2 条，到期 ≤ 提出回合+10 且不超过第 10 年。数字以后可改。
10. 打中本回回收记 `resolved`。没打中则这些 ID 记 `expired`，修为再减 1，事件簿写实际变化。尚未到期的伏笔不动。结局前用同一规则清掉剩余 `certified` 与 `due`。
11. 认证失败、叙事失败、内容失败：**不中断回合**（选择和修为仍生效）。
12. 事件簿记录钳位后的实际效果。修为 0 选择请求 -1 时，状态仍为 0，账本金额为 0。种子选项上的请求效果保持原值。
13. 世界线只能由 `switch_worldline` 修改。`advance_world` 不能改世界线 ID 或阶段。第 3、6、10 年准备时切到 `base.spirit_tide` / `surge`，并分别锁定 `base.tide.surge`、`base.tide.return`、`base.tide.ebb`。其他年份切回 `base.main` / `opening`。这三年若本回没打到 `base.spirit_mine`，事件簿另写「北矿三年未顾，矿口又塌了一截。」

## 6. 待解决 / 未做

### 6.1 仍属 A、建议下一对话只选一件

- 换地点和世界线排期已在 `feat/year-time-slot` 完成，尚未提交、未开 PR。
- **步骤 8**：存档信封从 `LegacyGameState` 升到完整 `GameState`（pending、生成内容、chronicle、foreshadows）。与 D 协作。
- **步骤 9**：Web 改调 `start_new_game` / `prepare_turn` / `submit_choice`。与 D 协作；A 守接口。
- 结算效果仍几乎只有 `cultivation_delta`。声望、标记、死亡、突破未做。
- 条件 DSL 未实现。
- 功能分支尚未 PR 到 `develop`。

### 6.2 已知缺口（规则已定但玩法不完整）

- 同一回有多条到期伏笔时，过期后果仍只扣 1 点修为。这条还没有单独测试。
- 生产默认的内容策略 / 伏笔阈值未冻结。
- 事件簿无 AI 润色；无 `CharacterMemory`。
- `AGENTS.md` 引用的插件文档与 `docs/adr/` 当前不存在（不是本线引入的）。

### 6.3 别人的活，A 只守边界

- E：真模型、超时、重试、Key；实现 `TurnGenerator`；真实第二评审模型已取消，保留核心测试接口。
- D：页面展示事件簿公开摘要、存档 UI。
- B：插件加载器与 `ContentRegistry`。
- C：示例扩展包。

## 7. 新对话不要默认重做的事

- 不要重写步骤 1–7，除非测试红了或用户点名修。
- 不要把 Mock 换成真 LLM。
- 不要为了接 Web 去改 `new_game()` 语义；应新接 `GameState` 接口。
- 不要自动为井台闲谈写死伏笔提案。
- 不要把到期年改回「整年只能打回收」。

## 8. 主要文件

- 筛选：`src/xianwen/core/events/selection.py`
- 基础内容：`src/xianwen/core/events/base_content.py`
- 开局：`src/xianwen/core/events/start.py`
- 准备：`src/xianwen/core/events/prepare.py`、`pool.py`、`turn_generator.py`
- 提交：`src/xianwen/core/events/submit.py`、`seed_turn.py`
- 结局：`src/xianwen/core/events/endings.py`
- 事件簿摘要：`src/xianwen/core/events/chronicle_text.py`
- 伏笔：`src/xianwen/core/events/foreshadow.py`、`src/xianwen/core/state/foreshadow.py`
- Mock：`src/xianwen/ai/mock.py`
- 测试：`tests/unit/test_prepare_turn.py`、`test_prepare_turn_ai.py`、`test_submit_choice.py`、`test_endings.py`、`test_foreshadow.py`

接口/契约/设计以仓库内三份文档的「已实现」小节为准。
