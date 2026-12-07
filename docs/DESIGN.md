# 仙闻修仙文字游戏系统设计

实现基线：c17f18b9351f08f33ff3743266eec6378d370f57。正式快照身份见仓库外 release/RELEASE.md。

## 1 项目概述与需求

仙闻面向希望体验短篇中文修仙剧情的单人玩家。玩家在云州青石村口开始，以每次选择推进一年，十次年度选择后获得由实际修为决定的结局。产品通过可核对的状态、事件簿和插件进度，让文字叙事对应真实发生的规则结果。

核心使用场景是“玩家在本机浏览器开始新局，选择年度行动，查看实际后果，并保存、恢复直至结局”。独立扩展在同一入口增加人物交谈、任务和舆图能力；模型服务可扩写叙事并提出结构化内容，但不会决定已应用的效果。

| 需求 | 当前完成条件与核查方式 |
| --- | --- |
| 基础闭环 | 无 Key 可完成十回合；第十次选择后按修为 ≥5 判入门，否则碌碌；结局后拒绝继续结算。 |
| 可恢复 | 刷新或返回首页续局，恢复同一 pending、版本、地点、事件簿与插件进度，不重抽。 |
| 独立扩展 | 声明式目录接入后新增事件/面板/行动；不修改核心或专用页面；可取消勾选另开基础局。 |
| 结果可信 | 效果来自可信种子，提案校验后分配正式 ID；事件簿记录实际变化，展示文字不能反向决定规则。 |
| 失败可解释 | 非法选项、旧版本、坏存档和不可用插件均有明确错误；模型失败回退确定性文本。 |
| 可交付 | 源码、设计文档、测试和许可纳入 Git；独立发行 ZIP、摘要与运行结果写入并列 release。 |

范围边界：本轮不做账号、多人、云存档、自由文字行动、复杂战斗、插件市场与热加载。课程五人分组已获批准，仍按同一基础范围验收，不以人数扩张功能。已有 PRD 的生成世界与伏笔目标大于当前真实模型验收覆盖，未完成项在第八章单列。

本文以 develop 的 c17f18b9351f08f33ff3743266eec6378d370f57 为实现基线，叠加本轮交付文档与打包工具；最终提交和 Tag 身份统一写入仓库外 RELEASE.md，避免在设计报告中自引用最终 SHA。

## 2 总体架构与依赖方向

![图 1  系统总体架构与事实写入边界](figures/architecture.png)

系统采用单进程本机 Web 应用。浏览器提交表单或 JSON，Web 宿主恢复完整快照、装配本局插件和模型会话，再调用核心。插件平台与 AI 均只提供声明、行动计划或内容草案；状态提交由核心完成，Web 随后生成同一版本的存档和页面。

CoreWorldState 是年份、回合、世界线阶段和状态版本的唯一权威来源。核心不依赖 HTTP、浏览器、插件目录扫描或模型端点。动态内容与插件进度放入不可变世界快照；状态迁移失败不产生部分落账。

外部依赖仅包括 Python 包和可选模型服务。FastAPI/Starlette 处理请求，Jinja2 渲染，Pydantic 校验外部结构，HTTPX 调模型，Uvicorn 启动服务。无需数据库：单局数据保存在浏览器 localStorage，便于课程演示和本机复现；代价是无跨设备同步与服务端可信存档。

运行依赖与开发依赖通过 pyproject.toml 和 uv.lock 管理。源码、测试和配置随工程交付，解释器及依赖由 uv 安装；发行包不捆绑现有虚拟环境、IDE 缓存或开发者凭据。

## 3 模块职责与主要接口

| 代码目录 | 职责、输入与输出 |
| --- | --- |
| core/state/ | PlayerState、WorldSnapshot、ChronicleEntry、PendingTurn、ForeshadowBook；维护不可变数据及受控迁移。 |
| core/events/ | 开局、候选筛选、年度准备与结算、地图移动、世界线调度和结局；输入旧状态/请求，输出新快照或明确异常。 |
| core/generation/ | ContentGenerationDraft 校验、引用改写、正式 ID 分配与原子登记；非法草案整体拒绝。 |
| plugins/（包） | 扫描清单、注册种子、校验人物/地图声明、准备并执行受限行动、投影通用面板；不自行推进年度。 |
| ai/ | DeepSeekTurnGenerator、MockTurnGenerator 与会话预算；接收候选和只读摘要，返回叙事/内容草案。 |
| web/ | 请求适配、本局名单、模型会话、存档信封和错误映射；成功后才返回同版页面与存档。 |
| templates/、static/ | Jinja2 通用页面与原生 JS；显示状态、提交行动、更新面板并保存到 localStorage。 |
| plugins/（工程根） | alan-example、map-example、official-example 独立内容目录；仅依赖公开格式与 SPI。 |
| core/legacy/ | 保留旧兼容实现与迁移测试，当前网页主流程已使用新 GameState。 |

### 关键调用约定

```text
start_new_game(*, world_seed: int = 0) -> GameState
prepare_turn(state, rng, seeds=None, generator=None, policy=None) -> GameState
submit_choice(state, event_id, choice_id, expected_version, seeds=None, ...)
    -> SeedTurnResult
```

prepare_turn 在已有 pending 时原样返回，不重复请求模型。submit_choice 核对锁定事件、选项、版本和可信指纹，效果只从可信种子读取。插件通过 execute_person_action 或 execute_map_move 组合计划与核心提交；公开导入入口为 xianwen.core 与 xianwen.plugins，细分核心文件路径不是插件 API。

接口的完整参数、错误和扩展结构详见 docs/接口文档.md 与 docs/plugin-person-spi.md；本文摘录当前实现，不将计划字段写成已实现功能。

## 4 扩展机制与独立接入示例

当前使用纯数据声明式插件。加载器按根目录和本局启用名单发现目录，校验 plugin.toml、内容与 UI 声明后注册为 SeedPluginRegistry。命名空间、版本和引用错误只影响相应扩展；不执行任意插件 Python/HTML/JS。

```text
[plugin]
id = "alan-example"
name = "山间人情"
version = "0.2.0"
api_version = "2"
```

阿岚扩展由非核心负责人 C 实现：content/events.toml 提供事件，content/people.json 声明人物、私有字段与条件/更新，ui.json 声明人物入口、好感 meter、任务文本和按钮。三个行动为 talk、accept_quest、deliver_herb；好感初值 2，上限 5，第四年起可交付，修为谢礼 +2 且仅一次。

地图示例只有 plugin.toml 与 ui.json，以 kind=map_view、data_source=map 读取核心地点表；不自带地点数据。宿主通过相同面板/行动入口分派，移动成功后位置和版本更新，年份与回合不变。

```text
POST /game/plugins/actions
{"save":"<完整存档 JSON 字符串>","request":{
  "plugin_id":"alan-example","panel_id":"people",
  "action_id":"talk","target_id":"alan-example.alan",
  "expected_version":1}}
```

以上版本 1 仅为请求形状示例，实际必须读取当前存档版本。成功响应携带新存档、版本、结果文本与面板；旧版本返回 stale_version，条件失败返回 condition_not_met，均保留原状态。Web 错误状态映射以接口文档为准。

接入方式：将发行的独立扩展 ZIP 解压到宿主工程根目录，确认形成 plugins/<id>/，重启并在开始页勾选新开一局；不需修改核心或专用页面。禁用以取消勾选新局演示，存量局按存档名单运行。兼容性由 api_version、state_schema、包版本和锁定内容指纹共同判定；没有自动迁移所有旧 schema 的承诺。

## 5 关键业务流程与失败分支

![图 2  年度准备、玩家提交与保存流程](figures/turn-flow.png)

新局先建立权威世界与基础内容，Web 根据本局插件名单登记公开人物；年度准备合并基础、生成与兼容插件种子，按地点、年份、时段、状态及权重筛选。第 3、6、10 年固定灵潮具有调度优先级，关系事件达标仅意味着可入候选，不保证当年抽中。

模型只在尚未锁定的准备阶段参与。叙事非法则退回种子文本；内容草案合法才登记，正式 ID 和引用在核心统一改写。锁定 pending 后，刷新或恢复均继续同一展示。玩家提交时从可信种子查效果，修为下限钳位后将实际变化写入事件簿，再处理到期后果和十回合结局。

失败分支：版本冲突拒绝重放；插件升级改变锁定规则时保留原档并返回 409，不从展示文字重建奖励。恢复锁定时的原插件可继续，无法恢复则另开新局。生成地点暂缺合格事件时补 base.travel_rest，歇息或返村均无属性奖励，防止移动后年度卡死。

## 6 数据模型、配置与 AI 契约

| 结构 | 存放内容与不变量 |
| --- | --- |
| GameState | 玩家、世界快照、事件簿、伏笔账本、pending 与结束信息组成完整不可变局面。 |
| CoreWorldState | 世界种子、年份、回合、世界线、阶段、状态版本；普通迁移不能擅改核心调度字段。 |
| DynamicWorldState | 已登记地点、人物、生成内容与插件命名空间私有进度；正式 ID 必须可解析。 |
| PendingTurn | 锁定 seed_id、展示选项、prepared_version、来源插件与种子指纹；显示不携带可信执行权。 |
| ChronicleEntry | 记录事件/选项、实际效果、地点人物与年度；摘要不能重写实际选择或效果。 |
| SaveDocument v3 | game、plugin_state、plugin_versions、usage；严格字段与白名单类型恢复，拒绝凭据。 |
| 插件状态信封 | 按 plugin_id 保存 version、api_version、state_schema、character_state；不兼容保留旧进度。 |

AI 生成契约区分草案、校验结果与提交。默认生产效果策略收窄到 cultivation_delta 1–2；单选项至多一个效果，总效果预算受控，无数值效果可为空。新地点、人物、事件和选项先校验引用，再分配 gen.* 正式 ID，成功登记的内容随存档保存，并从后续年度进入候选。

只读世界摘要限制地点/人物各至多 5 个、近期历史至多 3 条，优先当前候选相关实体；不包含 Key、插件私有键值或隐藏伏笔真相。摘要提供事实依据，不能保证模型叙事语义始终正确。

配置入口：plugins/plugins.toml 指定默认勾选；XIANWEN_PLUGIN_ROOT 覆盖插件根目录；XIANWEN_MODEL_API_KEY 可作为服务端默认 Key。玩家 Key 只保存在服务端内存，按 client_id 与 world_seed 定位会话，不写入页面、存档或日志。模型预算为 25 次/60,000 token，48,000 提醒；超时或用量未知时保守停用并后备。

本机 localStorage 与 client_id 不是安全认证或防作弊机制。当前用途为单人本机运行；多人共享部署必须另加会话所有权与隔离。

## 7 测试与质量控制

本轮在 Windows、Python 3.12 和锁定依赖下验证基线：456 项测试全部通过，无跳过；mypy 检查 66 个源文件通过。Ruff 检查、格式检查和 uv build 已在上一阶段通过，本轮最终快照还将执行同一门禁，结果以仓库外发布记录为准。

| 场景 | 实际测试与主要断言 |
| --- | --- |
| 正常年度闭环 | test_default_playthrough.py、test_web.py：十回合、两种核心结局、继续与恢复。 |
| 生成边界 | test_generation_validation.py：合法引用改写、未知地点/禁用效果/越界奖励拒绝；test_generation_commit.py：原子登记。 |
| 人物与任务 | test_alan_example_plugin.py：好感上限、接取/交付、一次性谢礼与状态往返。 |
| 接入前后 | test_plugin_before_after.py：同 world_seed=7 与 Random(7)，差集只来自插件事件，人物入口由插件决定。 |
| 地图交界 | test_map_example_plugin.py、test_map_person_interlock.py：移动不耗年度，待选禁止，异地交谈拒绝。 |
| 生成地点继续 | test_generated_location_recovery.py：正式地点引用、移动/读档、无事件退路；test_plugin_generated_location_boundary.py：插件地点限制。 |
| 模型失败/用量 | test_deepseek.py、test_web.py：MockTransport 模拟响应、超时、预算、Key 不回显和读档用量。 |

```text
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv build
```

CI 位于 .github/workflows/ci.yml，push/PR 对 develop 和 master 执行安装、Lint、格式、类型、测试与构建。实现基线的真实成功运行编号为 47783385499；后续本地文档提交没有自动继承该提交的远程 CI 结果。

测试有效性演示已在临时副本复现：删掉阿岚事件 character_ids 后出现 1 failed / 16 passed，恢复后 17 passed。失败断言直接指出 herb_talk 缺少人物引用。最终发行物还需解压后按 README 安装，并以真实本机 HTTP 跑健康检查、十回合、续档及插件操作；这些属于制品验证，不用开发目录的结果代替。

## 8 设计取舍、当前局限与后续计划

### 8.1 规则确定性与模型表现力

选择“代码结算、模型提案”而不是直接接受模型生成完整状态。好处是奖励、年份和引用能确定性验证，断网仍可玩，测试不依赖随机自然语言；代价是效果与提案格式受限，扩展新规则需同步核心、接口和契约。

### 8.2 声明式插件与任意代码插件

采用字段、条件、更新和面板白名单，通用 Web 无需为阿岚写专页；新增能力可作为独立目录分发。代价是当前不允许插件自带地点表，也没有完整结局扩展 SPI。人物 final_bond 是第九年可候选的收束事件，不改变核心结局 ID；十年灵潮优先调度使其不能简单放在第十年。

### 8.3 浏览器存档与服务端数据库

localStorage 降低部署和演示成本，完整快照便于恢复及测试；代价是无云同步、无服务端反作弊，清除浏览器数据即失去进度。未来若增加多人或云存档，应先建立用户身份、服务端授权和串行提交边界。

### 8.4 指纹拒绝与无缝旧档迁移

完整可信种子指纹防止旧选项结算时奖励被新版插件替换。规则变化时拒绝并保留原档，比静默换事件更可信；代价是玩家可能需要恢复旧版插件或新开局。当前未实现自动迁移任意旧插件结构。

### 8.5 已实现与尚未验收的边界

已实现：模型叙事/内容适配器、核心内容校验登记、生成地点退路、人物任务与地图、存档往返、伏笔确定性认证/到期后果与 Mock 评分接口。尚未接入：真实第二评审模型自动产出并评审伏笔的 Web 全链路。不能将 Mock 测试写为真实多 agent 产品闭环。

真实模型已有叙事、生成事件和人物的历史实测；真实生成地点的正式 ID 与续档证据仍缺。固定合法提案自动化已覆盖地图移动与继续，但不证明真实服务一定生成地点。其他四位成员的个人 AI 核验确认、部分原审查人的更新后复核仍待补齐。

因此可以交付可运行候选物与完整设计说明，正式课程发布是否 RELEASE 应依据这些剩余条件决定；不得用本报告的存在代替真实性验收。

## 9 五位成员详细任务分工与协作

团队名称：说书人。五人身份由组长确认。每位成员承担代码或测试任务，并须能解释一条完整运行路径及一个他人接口；审查配对不是把全部责任交给某一个人。

| 成员 | 实质任务与可核对入口 |
| --- | --- |
| 顾婷婷 A<br>2024302111441<br>YanYunYiZhe | 核心状态分层、种子准备/提交、效果与内容登记、事件簿、伏笔/结局、地图移动与生成地点恢复。代表 PR #7/#34/#39/#48/#56；审查 B 的 #14 核心边界与版本契约。 |
| 田梦婷 B<br>2024302111144<br>ToMaTo0304 | 插件加载/启停、公开人物与地图 SPI、行动校验、私有状态及标准奖励接线、故障隔离。代表 PR #14/#23/#28/#46；对 #34/#51 提出具体缺陷并复审修复。 |
| 田代文利 C<br>2024302111238<br>tian15919 | 不改核心，独立实现阿岚、纯事件与舆图插件；编写契约/交界/接入前后测试及作者说明。代表 PR #22/#37/#45/#58/#62；从实际插件使用者角度审查 #14/#46/#51。 |
| 赵浚乔 D<br>2024302111033<br>zhangbanbanzbb | 新版 Web 回合、localStorage、存档信封、通用人物/地图面板与行动路由、模型设置/用量显示。代表 PR #15/#24/#25/#49/#51；审查 E 的 #27 和 C 的 #37。 |
| 朱开滢 E<br>2024302111438<br>iirenezhu | 工程与 CI 基线、DeepSeek 叙事/受控生成、预算与后备、Mock 与联调测试报告。代表 PR #1/#12/#27/#54；审查 A 的 #48，要求旧档升级回归。发布组织由本轮交付工具支持，最终决定仍属团队。 |

Review 闭环保留“问题—分支/PR—具体意见—修复/回应—更新提交—复核—合并”的链条。#51 有 CHANGES_REQUESTED 后修复再 APPROVED；#37 的好感溢出由 D 提出、C 修、B 复核。#48 中 E 的意见已获 A 修复及 D/C 复核，但未查到 E 对更新提交的本人再复核；#27 同样不能冒写 D 已再次检查。

A 已本人确认：采用 AI 提议的事件提案/核心校验登记方案，并亲自核对合法提案、未知地点及越界效果测试。其余成员的个人 AI 使用事实在 README 保留待本人提供/确认；C 岗位记录已有自述，最终表述仍待本人确认。AI 辅助 Review 不替代真实成员阅读、理解与复核责任。

## 10 独立扩展交付与可追溯发布

交付命名采用“说书人_仙闻”，组长确认没有课程组号。最终外层 ZIP 内分 project/ 与 release/：project 是具有独立 .git 的完整工程；release 保存可运行发行 ZIP、独立扩展 ZIP、RELEASE.md 与摘要清单。Git 历史通过独立 clone 保存，不能把指向开发工作区的 .git 文本文件当作交付历史。

| 产物 | 用途与运行方式 |
| --- | --- |
| project/docs/DESIGN.docx | 本报告，连同源码进入 Git；docs/DESIGN.md 为可维护文字源，figures 为两张结构图。 |
| xianwen-0.1.0-course.1.zip | 解释型运行目录：src、plugins、pyproject/lock、README、许可与所需资源。解压后 uv sync --frozen，再启动 Uvicorn；首次安装需包源网络。 |
| xianwen-extensions-0.1.0-course.1.zip | 独立 plugins/ 目录及安装说明、许可、内容摘要。解压到宿主根目录即可选择新局使用，不改核心源码。 |
| release/RELEASE.md | 记录最终完整 SHA、附注 Tag 及目标、工作区/检查/CI 真实状态、制品摘要、安装/HTTP 实测与 RELEASE/HOLD 决定。 |
| release/SHA256SUMS.txt | 发行物与扩展包内容摘要；不把摘要当作来源或软件质量证明。外层 ZIP 摘要在包外另记，避免自包含循环。 |

版本沿用项目 0.1.0；course.1 是首轮课程交付候选标识，不能冒称 1.0 稳定版。提交代码、文档、公开运行说明后再打本地附注 Tag，记录 Tag 目标与最终 Commit 一致。尚未得到远程 Review/CI 的本地提交应如实写明，不推送或宣布公开稳定发布。

自检路径：在全新目录解压，检查 Git 对象、Tag 与工作区；执行锁定依赖安装、完整门禁与构建；启动真实本机 HTTP 服务，验证首页、/health、十回合、第五回合续档和结局，再验证人物交谈、重复拒绝、插件禁用/故障和地图封锁/移动。独立扩展须在移除宿主原插件的副本中只用扩展 ZIP 恢复，再比对核心文件摘要不变。

发布决定：本轮目标是产出并实测完整候选材料。由于个人 AI 核验/部分 Review 再复核、真实生成地点与真实伏笔评审仍有缺口，RELEASE.md 应写 HOLD 并列清原因；这是验收状态，不影响按实际完成部分检查可运行候选。

### 参考与证据入口

任务书：《开源软件生态与开发技术》课程大作业任务书（组长提供的最新 DOCX）；仓库 docs/项目交付模板与检查清单.md。实现依据：docs/接口文档.md、契约文档.md、plugin-spec.md、plugin-person-spi.md。历史实测：阶段四联调测试报告-2026-12-07.md、C_record.md、C-接入前后对比-2026-12-07.md。

[实现基线与 GitHub 历史](https://github.com/YanYunYiZhe/XianWen/tree/c17f18b9351f08f33ff3743266eec6378d370f57)

[基线真实成功 CI（47783385499）](https://github.com/YanYunYiZhe/XianWen/actions/runs/47783385499)
