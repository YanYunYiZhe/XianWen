# D 岗位工作记录

- 岗位：D — Web 与存档（赵浚乔）
- 计划依据：`docs/分工说明.md`、`docs/plugin-person-spi.md`、`docs/接口文档.md`
- 更新约定：覆盖更新本节，不追加长日志
- 最后更新：2026-12-06

---

## 交付范围

- 浏览器可完成 10 个可玩回合，刷新后用本地存档恢复到同一回合。
- 按 B 冻结的前端 SPI 通用渲染人物面板、按钮和地图面板，不为单个插件写专用页面。
- 新版 `SaveDocument` 保存并恢复插件私有状态，API Key 等凭据不进存档。
- 新增人物或地图插件无需修改页面即可出现入口、渲染面板并提交行动。
- 模型 Key 只在服务端内存保存，按 `(client_id, world_seed)` 归属，不落档、不回显、不写日志。

## 阶段摘要

| 阶段 | PR / 提交 | 结果 |
| --- | --- | --- |
| 1 | #3 `d9b1cb5` | 开始页、回合页、结算页与第一版存档；E 复查通过。 |
| 2 | #15 `e6eac1f` | 新版 `GameState` 接管 Web；存档按 E 意见补齐字段、结构与凭据校验。 |
| 3 | #16 `b594c13` | `localStorage["xianwen.save"]` 本地续局；开始页显示「继续游戏」。 |
| 4 | #19 `57f97d5` | 卷轴布局、顶栏、事件簿对话框与按年份筛选。 |
| 5 | #21 `91cebff` | `build_panel_view` 与 `POST /game/panel`；插件 HTML/JS 不执行。 |
| 6 | #24 `72e5aab` | 嵌套插件存档 v3；读档沿用存档名单；旧格式明确拒绝。 |
| 7 | #25 `9be3d36` | `POST /game/plugins/actions`；原地更新面板、版本与存档。 |
| 8 | #26 `66a2ea9` | 开始页锁定本局插件；读档比对 api/state_schema/人物进度；reason 区分 missing/incompatible/not_enabled。 |
| 9 | #33 `8d551b2` | `plugins.toml` 非法时回退空名单，不再 500。 |
| 10 | #40 `b758f65` | 顶栏「首页」、足迹/已见人物、写回 guard；#30 修复并关闭。 |
| 11 | #47 / #49 | 只读用量与 Key 注入：`(client_id, world_seed)` 会话、`/game/model/status`、`/game/model/key`、设置弹窗；预算在发请求前并入存档基线。 |
| 12 | #51 | 地图 Web 接线：`list_plugin_entries`、面板按 `kind` 分派、`execute_map_move`、地图页与原地刷新；C 浏览器实测通过。 |
| 13 | 收尾 | 浏览器验收、README、本记录与交付清单更新。 |

## 本地质量门禁

各阶段交付前均执行以下命令，退出码为 0：

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

- #24：249 passed
- #25：261 passed
- #26：281 passed
- #33：314 passed
- #40：317 passed
- #47 末：370 passed
- #49 末：379 passed
- #51 末：424 passed
- 收尾：**427 passed**（1 条第三方 Starlette/httpx 弃用警告）

## Review 处理记录（收到的意见）

- E（#24）：保留存档名单与进度、旧格式明确拒绝 → 已在 `9bf5832` 落实。
- E（#25）：改用 `execute_person_action`、写档用存档名单、补错误码测试 → 已在 `90af561` 落实。
- C（#26）：missing 语义优先级、进度保留验证 → 已在 `0f80302`、`ceeedfd` 落实。
- B（#26）：静态名单路径、`state_schema`、进度类型/范围、根目录缺失、坏档勾选项 → 已修复；坏配置 500 → #33。
- C（#43）：会话键、预算基线、Key 传输日志面、淘汰可见性、插件边界 → 文档逐条补清。
- E（#43）：`client_id` 用 `crypto.randomUUID()`、`usage` 写回归属、环境变量续档 → 已补。
- E（#47）：存档用量需在发请求前生效 → 回归 `test_stored_usage_blocks_request_before_budget_check`。
- E（#49）：换 Key 与准备回合的并发窗口 → 复制用量与发布新会话放进同一临界区，补两条时序回归。
- C（#51）：自定义投影键、`expected_version=0` 500、`not_enabled` 原因丢失、原地刷新旧状态 → 全部修复并补回归。
- C（#45）：插件声明与 #46 契约一致，D 已 Approve；默认名单等 #45 合入后再加。

## Review 记录（D 给出的意见）

- #8：共享 Web/health 夹具与无 Key 无出网回合验证。
- #14/#17：2 条建议；无阻断。
- #27：建议拆开「会话丢失」与「预算耗尽」用例。
- #28：建议事件簿记录 `action.id` 与 `target_id`。
- #34：指出 `content_status` 跨回合残留、结算测试可能空转、孤儿事件选项仍可点。
- #37：Web/存档侧无阻断；指出好感 +1 溢出 meter、重复交付提示、英文状态显示。
- #41：确认地图 Web 接法可行、存档无需新字段。
- #48：人物登记、原子提交、旧档升级、Key 整合均无阻塞；提醒 action_id 规则与 pending 登记边界。
- #51：C 的浏览器实测通过；P3 建议已落实 move 声明校验。

## 当前状态

- D 的 Web 相关 PR 已全部合并：#43、#47、#49、#51；#45 地图插件也已合入。
- 浏览器验收通过：开始页 Key 输入、设置弹窗会话/用量、开局、选项结算、进入下一年、阿岚交谈。
- 地图由 C 实测通过：待选事件封锁、结算后前往、原地刷新、年份/回合不变、人物插件地点联动。
- 本地门禁 427 passed；Ruff、mypy 全 0。

## 下一步

1. 在 `plugins/plugins.toml` 的 `enabled` 加 `"map-example"` 并更新过时注释。
2. 默认勾选验收：开始页应默认勾选「云州舆图」，顶栏人物在前、地图在后。
3. 若 C 请求，复核 #37 的 Web 兼容性。
4. 有 Key 时做一次真实 DeepSeek 试玩；无 Key 继续后备文本验收。
5. 对照 `docs/项目交付模板与检查清单.md` 做最终自检。

## 已知问题

- 地图插件已合入，但默认名单尚未加入，需在开始页手动勾选。
- 真实 DeepSeek 调用尚未验收；pytest 有第三方弃用警告。
- README 的成员姓名仍需组长按 `docs/分工说明.md` 统一填写。
