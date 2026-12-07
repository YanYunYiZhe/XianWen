# C 岗位工作记录

> 历史阶段材料：保留当时计划或实测，不代表当前完成状态，也不增加本次验收前置条件。当前范围见 [交付文档索引](交付文档索引.md)。
- 岗位：C — 独立扩展（田代文利，GitHub `tian15919`）
- 计划依据：`docs/分工说明.md`、`docs/plugin-spec.md`、`docs/plugin-person-spi.md`
- 更新约定：覆盖更新本节，不追加长日志
- 最后更新：2026-12-07

---
## 交付范围

- `plugins/alan-example`：人物插件（阿岚）。交谈、接委托、交药篓、关系触发事件、终局人物收束。
- `plugins/official-example`：纯事件示例插件（旅行者论道），验证「只有事件、没有面板」也能加载。
- `plugins/map-example`：最小地图插件，目录里只有 `plugin.toml` 与 `ui.json`，数据全部由宿主从核心读。
- 契约测试：`tests/integration/test_alan_example_plugin.py`、`test_map_example_plugin.py`、
  `test_map_person_interlock.py`、`tests/unit/test_map_travel.py`，以及 `test_plugin_quest_platform.py` 里的插件种子用例。
- 契约评审：对 B 的 SPI / 加载器 / 地图契约与 D 的 Web 接线逐条给意见，含两处必须改的 P3。

## 阶段摘要

| 阶段 | PR / 提交 | 结果 |
| --- | --- | --- |
| 1 | #4 | `official-example` 从 v1 迁到 v2（事件字段、选项 `result_hint`、隔离用例）；B 复审后补事件地点与异地测试，合入。 |
| 2 | #22 | `alan-example` 首版：`ui.json` 声明入口/面板/字段/按钮，`people.json` 与 `events.toml` 提供内容；多插件共存时按 ID 断言，避免测试互相干扰。 |
| 3 | #37 | C2 任务链 0.2.0：`accept_quest` / `deliver_herb` 两个人物行动、`quest_status` 等私有字段、`trust_bond` 关系事件门控；`state_schema` 升到 2，旧档按不兼容跳过注册。 |
| 4 | #42 | 地图边界用例：`test_map_travel.py`（年份/回合保持、版本冲突、非法目标）与 `test_map_person_interlock.py`（移动到异地后人物按钮按地点禁用）。 |
| 5 | #45 | `map-example` 地图示例插件：纯声明式，证明「不写宿主页面、不碰核心」也能出现舆图入口并移动。 |
| 6 | #55 | 终局收束 `alan-example.final_bond`：任务书「1 个结局变化」的落地载体，两选项 + 后备文本 + 修为奖励；同时补 `docs/plugin-spec.md` 两处容易踩空的说明。 |
| 7 | #57 | 交付收尾：`docs/分工说明.md` 补成员姓名与 C 侧实施现状，新增本记录。 |
| 8 | #58 | 生成地点 × 插件边界：4 条集成测试（插件事件不越界、生成地点回合可结算、无候选时核心退路成立、`location_ids` 留空即不限地点）；`docs/plugin-spec.md` 补对应两句。 |
| 9 | #59 | `trust_bond` 补 `character_ids`（否则真实叙事里阿岚缺席），并加 `test_every_alan_event_declares_the_character` 守住内容不变量。 |
| 10 | #62 | 交付检查项：`test_plugin_before_after.py`（同 `world_seed = 7`、同 `Random(7)` 的接入前后对比）加 `docs/C-接入前后对比-2026-12-07.md`；本记录增「可现场演示的失败-恢复」。 |

提出并复核关闭的 issue：#32（Web 未传插件种子）、#38（人物行动后顶栏不刷新）、#41（纯 `ui.json` 插件加载不了）。
三条都在 `develop` 上复核后附证据关闭，其中 #41 的第三问由 #46 的契约与 #45 的插件共同解决。

## 本地质量门禁

每次交付前执行，退出码为 0：

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```

- `827b06b`（#45 合并前基线）：**436 passed**
- `cb8acdc`（#54 之后）：**440 passed**
- #55 合并后：**444 passed**
- `41ccab6`（#56 生成地点退路之后）：**448 passed**
- #58 合并后：**452 passed**
- #59 合并后：**453 passed**
- #62 分支上（新增 3 条对比用例后）：**456 passed**
- 地图相关五个测试文件单跑：49 passed
- 真实页面十回合联调：默认三插件跑满 10 回合进结局页，含「待选时移动被拒 409」「结算后移动保留年份」「第 5 回合存档恢复」。

## Review 处理记录（收到的意见）

- B（#4）：迁移后缺事件地点与异地用例 → 补 `location_ids` 与「异地不候选」断言。
- B（#22）：事件与面板字段对齐、README 写清数值边界 → 已改。
- D（#37）：好感 `+1` 会溢出 meter、重复交付提示、英文状态显示 → 好感只由 `talk` 增长且带上限守卫；状态文案改中文；一次性奖励用 `reward_claimed` 兜住。
- B（#45）：地图插件的面板键、`move` 声明与 #46 契约对齐 → 按契约改成 `locations_key/current_key/blocked_key` 与 `move.id/label`。
- B（#46）：`move` 字段未校验空值 → 由 D 在 #51 的 `e6bb765` 落实（模板空 label 回退「前往」）。

## Review 记录（C 给出的意见）

- #14（人物 SPI 草案）：字段与按钮语义、面板只读边界。
- #18 / #23（人物行动与执行入口）：行动前置条件、原子提交与错误码。
- #24 / #25（Web 联调与插件行动路由）：存档嵌套信封、原地刷新与版本号。
- #26（开始页锁定插件）：名单回退与不兼容提示的区分。
- #34：`content_status` 跨回合残留、结算用例可能空转、孤儿事件选项仍可点。
- #46（地图核心契约）：指出纯 `ui.json` 插件加载不了的三处缺口，落成 issue #41。
- #48（世界摘要与插件人物）：**APPROVE**，附两条 P3 —— ①`character_ids` 未在契约里写明是「AI 可见性开关」；
  ②`register_plugin_characters` 在已有 pending 时仍改写 `prepared_version`，建议 early-return。
- #51（地图 Web 接线）：**APPROVE**，附两条 P3 —— ①`_map_web_view` 未校验 `move.id/label`；②`not_enabled` 返回 404；
  并用浏览器走通「开局 → 舆图 → 封锁态 → 结算 → 前往 → 原地刷新 → 人物面板 → 回到回合」全链路。
- #45：合并后把「地图插件进默认名单」的两处改动与 436 passed 结果贴进评论，D 采纳为 #53。
- #56（生成地点退路，合入后复核）：插件作者视角确认插件事件不越界、生成地点回合可结算、核心 `base.travel_rest` 退路成立；
  附两条 P3 —— ①插件事件 `location_ids` 留空会顶掉核心退路，契约没写；②`_resolve_event_locations` 是「当前回合地点优先」，
  PR 说明写的却是「继承来源限制」。详见 #56 评论。

## 关键决策与 AI 核验

- **插件不自带地点**：契约规定地点只来自核心，`plugins/map-example` 与 `alan-example` 都只引用 `base.village`。
  任务书里「新增 1 个地点」因此不在 C 的代码范围，已在 `docs/分工说明.md` 的实施现状里写明。
- **不改核心结局**：`final_bond` 只做插件层人物收束，结局 id 始终由 `resolve_ending` 按修为判定。
- **收束放第 9 年**：首版按第 10 年写，实测被 `TIDE_BY_YEAR`（3/6/10 年灵潮独占）挡掉，`prepare_turn` 直接返回灵潮事件，
  候选池完全不参与；改成 `min_year = 9` 才有运行路径。这条差异写进了事件注释、README 与 C2 设计文档。
- **AI 核验方式**：文案与测试草稿由 AI 起草，数值、字段名与门控语义逐条对照源码与契约复核；
  上面「第 10 年触发」就是 AI 起初的判断被实测否掉的例子，最终以 `base.tide.ebb` 的实际选种结果为准。

## 当前状态

- C 侧 PR 全部合并：#4、#22、#37、#42、#45、#55、#57、#58、#59、#60、#61、#62；无 open PR。
- `develop` 上插件三个（`alan-example` 0.2.0 / `official-example` / `map-example`）默认启用，开始页默认勾选。
- 全量 456 passed；Ruff、mypy 全 0。

## 下一步

1. 契约若新增「插件状态门控」或「结局 SPI」，把 `final_bond` 的门控从年份升级为好感/任务进度，并让收束进入终局画面。
2. 若开放插件地点注册，把 `alan-example.herb_hut` 从设计稿变成真实地点。
3. 有 Key 时与 E 一起做一次真实模型下的插件事件验收（插件事件在真实叙事里是否带出人物）。

## 可现场演示的失败-恢复

交付检查清单要求「一个可使测试失败的小错误及恢复方法（可现场演示）」。
下面两条都在本地验过：改一行 → 对应用例失败 → `git checkout` 还原后重新通过。

**A. 拆掉核心退路补位（插件 × 生成地点）**

```bash
python - <<'PY'
import pathlib
p = pathlib.Path("src/xianwen/core/events/pool.py")
p.write_text(p.read_text(encoding="utf-8").replace(
    "return (*pool, TRAVEL_REST)", "return pool"), encoding="utf-8")
PY
uv run pytest tests/integration/test_plugin_generated_location_boundary.py -q
# → 1 failed：test_generated_location_without_seed_falls_back_to_rest_with_plugin_seeds
git checkout -- src/xianwen/core/events/pool.py
uv run pytest tests/integration/test_plugin_generated_location_boundary.py -q
# → 4 passed
```

**B. 删掉事件的人物声明（`character_ids` 不变量）**

```bash
python - <<'PY'
import pathlib
p = pathlib.Path("plugins/alan-example/content/events.toml")
s = p.read_text(encoding="utf-8")
s = s.replace('character_ids = ["alan-example.alan"]', 'character_ids = []', 1)
p.write_text(s, encoding="utf-8")
PY
uv run pytest tests/integration/test_alan_example_plugin.py -q
# → 1 failed：test_every_alan_event_declares_the_character
git checkout -- plugins/alan-example/content/events.toml
uv run pytest -q
# → 456 passed
```

两条都只碰一行，失败信息直接指向被破坏的契约；`git checkout -- <file>` 即恢复，不需要备份。

## 已知问题

- 事件侧读不到插件私有状态，`final_bond` / `trust_bond` 的触发门槛只能用年份、地点与玩家标记表达。
- `trust_bond` 曾漏写 `character_ids`（真实叙事里阿岚会缺席而面板照常显示），已在 #59 补上并加不变量用例；
  代价只是已锁定该事件的旧档会 409。插件里 `character_ids` 的漏写不会报错，新增事件时靠测试兜住。
- 十回合联调走的是后备文本，真实 DeepSeek 叙事下的插件事件表现尚未验收。
- 插件内容在 #55 / #59 有改动但没有升版本号（仍是 `0.2.0`）：`ui.json` 的 `plugin_version`、SPI 样例与三份设计文档都写着 0.2.0，
  升版需要同步五处，交付期风险大于收益；指纹校验只针对已锁定的待选回合，不影响正确性。
