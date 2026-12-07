# Review 闭环记录

核查日期：2026-12-07；材料基线为 `develop` 的 `c17f18b9351f08f33ff3743266eec6378d370f57`。本记录整理已有 GitHub PR、Review、评论与提交，不代替成员实际审查，也不新增或代发他人意见。

## 证据口径

- 身份对应关系由组长确认，见 README 成员表；平台署名表示该账号发布了记录，不自动证明其是否亲自核对 AI 输出。
- 对注明 Codex/AI 辅助的意见保留这一事实；没有依据的个人核验不补写为已完成。
- “已合并”和“所有审查人均在最终 head 上复核”是不同事实。明确列出审查 SHA 与合并 SHA，后续追加集成提交不能冒充已经审过。
- 以下各 PR 正文包含问题/范围，PR 分支、提交列表和合并事件保留在平台，完整 SHA 可通过链接定位。

## 1. 人物 SPI：A/C/D 对 B 的契约评审（#14）

作者 B（ToMaTo0304）。[PR #14](https://github.com/YanYunYiZhe/XianWen/pull/14) 从人物 SPI 草案推进到首轮契约冻结。

1. C 指出版面声明位置、版本来源、人物默认状态、条件原因、存档信封等语义缺口；D 提出 slot/排序、panel_id、prepared_version、存档结构与 HTTP 错误映射要求。[C 首轮意见](https://github.com/YanYunYiZhe/XianWen/pull/14#issuecomment-7318223868)、[D 首轮意见](https://github.com/YanYunYiZhe/XianWen/pull/14#issuecomment-7320086769)。
2. B 在 `28087c9` 明确版本与存档交接，在 `9fb9a0e` 补兼容升级，最终 `4c66851` 对齐启停配置。A 明确交谈不耗年度、同步 pending 版本及原子提交边界。
3. C 与 A 均在 `4c66851` 发布 APPROVED。A 的文字明确注明“按本人请求，由 Codex 辅助核查并提交”，仅认可契约，不能当作运行时实现完成。
4. 合并至 develop。结论：已取得具体意见、更新提交及更新后的批准；AI 辅助的实际人工核对由账号持有人负责。

## 2. 年度插件事件：B 对 A 的四项缺陷复审（#34）

作者 A（YanYunYiZhe）。[PR #34](https://github.com/YanYunYiZhe/XianWen/pull/34) 接入年度插件种子并展示生成结果与结算变化。

1. B 在 `8c5cdf4` 指出锁定奖励被插件升级替换、`gen` 来源误判、修为净变化漏算伏笔扣减、诊断回调异常污染登记四项问题。[原始意见](https://github.com/YanYunYiZhe/XianWen/pull/34#issuecomment-7434274812)。
2. A 在 `f47c48a` 修复：增加锁定内容指纹/来源、依据已登记生成事件判归属、用结算前后差值展示净变化、隔离诊断回调，并补回归；`f663d18` 补兼容边界说明。
3. B 在 `f663d18` 发布 APPROVED，明确四项均修复，记录本地 331 项及静态检查通过；C 也复验，并指出拒绝结算造成的旧局继续限制。[C 复验](https://github.com/YanYunYiZhe/XianWen/pull/34#issuecomment-7434699138)。
4. 后续同步 develop/地图依赖后合并。结论：四项缺陷的意见—修复—复核已闭合；旧锁定插件不兼容时保留原档并拒绝继续是已声明限制，不写成无缝迁移。

## 3. 人物任务：D 提问题、C 修复、B 复核（#37）

作者 C（tian15919）。[PR #37](https://github.com/YanYunYiZhe/XianWen/pull/37) 添加任务链、一次性修为奖励和关系事件门槛。

1. D 审查 `5fbaa6a`：满好感 5 时交付再 +1 会导致存档兼容检查失败；重复交付原因及英文任务状态也需调整。虽然平台状态为 APPROVED，正文仍要求修改，不能只看批准标签。
2. C 删除任务行动的好感增量，保留 talk 的上限守卫，修正条件顺序及中文状态；当前 PR 提交记录对应 `f274e02`，说明/测试后续至 `b58a8f3`。[作者处理与实测](https://github.com/YanYunYiZhe/XianWen/pull/37#issuecomment-7435123968)。评论中的旧 head `963eb48` 是当时记录，经历历史整理后以 PR 当前提交列表为定位依据。
3. B 在 `b58a8f3` APPROVED：满好感能交付、只领奖一次、提示修正、门槛符合契约；记录 316 项测试及静态检查通过。
4. A 后续以 `f2a935e` 集成最新 develop 后合并。结论：问题由 D 提出，更新后由 B 复核；不冒写 D 曾对更新 SHA 再次批准。

## 4. 地图 Web：B 要求修改、D 修复、B/C 复核（#51）

作者 D（zhangbanbanzbb）。[PR #51](https://github.com/YanYunYiZhe/XianWen/pull/51) 将地图声明接入通用面板和行动通路。

1. B 在 `405a41b` 发布 CHANGES_REQUESTED：合法自定义投影键使页面空白、expected_version=0 导致 500、未启用插件缺 reason、移动后旧地点和侧栏未刷新。[自定义键](https://github.com/YanYunYiZhe/XianWen/pull/51#discussion_r4817004483)、[非法版本](https://github.com/YanYunYiZhe/XianWen/pull/51#discussion_r4817004491)、[原地刷新](https://github.com/YanYunYiZhe/XianWen/pull/51#discussion_r4817004501)。
2. D 在 `503d4a6` 统一声明到 Web 字段映射、校验异常返回 400、保留未启用 reason、同步刷新两处位置与地点行；新增回归。[作者逐条回应](https://github.com/YanYunYiZhe/XianWen/pull/51#issuecomment-7458441925)。
3. B 在 `503d4a6` APPROVED，明确四条复核通过；C 也在同一 SHA APPROVED，真实浏览器验证待选封锁、结算后移动、原地刷新、人物地点互锁和下一回合。[C 实测及补充意见](https://github.com/YanYunYiZhe/XianWen/pull/51#issuecomment-7458880220)。
4. C 另提 move.id/label 缺少验证，D 在 `e6bb765` 增加校验并回应；not_enabled 保留 404，有依据说明不改。[处理结果](https://github.com/YanYunYiZhe/XianWen/pull/51#issuecomment-7459108553)。合并前未查到针对该追加 SHA 的新批准，故仅把前四条标为复核闭合，追加校验写为已修、待明确再复核。

## 5. E 的具体审查及后续处理（#48）

作者 A；[PR #48](https://github.com/YanYunYiZhe/XianWen/pull/48) 提供只读世界摘要与插件人物登记/互动经历。

1. E（iirenezhu）在 `b5a379f` 发布 COMMENTED：核对人物登记、互动和异常隔离，要求确认旧 herb_talk 因指纹变化拒绝结算的兼容行为，并补说明或回归；真实模型承接仍待试玩。
2. A 在 `fb90370` 增加旧锁定阿岚事件升级/恢复回归，`21d8879` 补升级说明，最终 head 为 `c1fc299`。
3. D/C 在 `c1fc299` APPROVED；D 明确复核旧档 409、状态保持、恢复旧版完成回合、再升级登记的路径。
4. 结论：E 已留下具体审查意见，作者有处理，另有成员复核并合并；未查到 E 对修复后 SHA 的再次复核，不能标为“E 本人闭环已完成”。真实模型生成地点验证仍与本记录分开。

## 6. E 的实现被 D 审查（#27）

[PR #27](https://github.com/YanYunYiZhe/XianWen/pull/27)：D 在 `2a9c6e2` 指出预算测试可能空转，建议区分低用量下一回合继续请求和预算耗尽不请求。E 回复已补预算延续测试，提交 `dfdce71`，随后合并。[作者回应](https://github.com/YanYunYiZhe/XianWen/pull/27#issuecomment-7406497136)。未查到 D 对更新提交的二次复核，按“已处理、原审查人再复核待补”记录。

## 平台审查 SHA 与合并身份

下表每个 SHA 都可在对应 PR 的提交/合并事件中追溯；APPROVED 仅覆盖其审查 SHA。

| PR | 更新提交 | Review 账号、状态及审查 SHA | 合并 Commit |
| --- | --- | --- | --- |
| [#14](https://github.com/YanYunYiZhe/XianWen/pull/14) | [`4c668518df2bcddc2cd096e40eb4eeaa8ddfb1e6`](https://github.com/YanYunYiZhe/XianWen/commit/4c668518df2bcddc2cd096e40eb4eeaa8ddfb1e6) | `tian15919` APPROVED / `4c668518df2bcddc2cd096e40eb4eeaa8ddfb1e6`<br>`YanYunYiZhe` APPROVED / `4c668518df2bcddc2cd096e40eb4eeaa8ddfb1e6` | `7d377cabe12d6f912016badc3fb18b39948dc153` |
| [#34](https://github.com/YanYunYiZhe/XianWen/pull/34) | [`f47c48aac74699ef127bd8b040fea1280f27d0c9`](https://github.com/YanYunYiZhe/XianWen/commit/f47c48aac74699ef127bd8b040fea1280f27d0c9) | `zhangbanbanzbb` APPROVED / `8c5cdf47968631a9dddcb700e43ce6618f69d2aa`<br>`ToMaTo0304` APPROVED / `f663d18334625b63561c8218b6efc11e049694c9` | `b787ead6e0ae8b10e121245537475471bfcb314d` |
| [#37](https://github.com/YanYunYiZhe/XianWen/pull/37) | [`f274e02fb894d40b5f5250949e04153eaa106509`](https://github.com/YanYunYiZhe/XianWen/commit/f274e02fb894d40b5f5250949e04153eaa106509) | `zhangbanbanzbb` APPROVED / `5fbaa6ae893dba208c7bf8d732da167691dd4a29`<br>`ToMaTo0304` APPROVED / `b58a8f3b03d232c8038e919de7eb70ad78e2a53b` | `c4ee21a61c1599576c191a63efe9b18daef015b9` |
| [#51](https://github.com/YanYunYiZhe/XianWen/pull/51) | [`503d4a6bfcf611b22cde7dd753df684394ab06c9`](https://github.com/YanYunYiZhe/XianWen/commit/503d4a6bfcf611b22cde7dd753df684394ab06c9) | `ToMaTo0304` CHANGES_REQUESTED / `405a41b4abdbc7aef5a738bd95a1a125b2121a61`<br>`ToMaTo0304` APPROVED / `503d4a6bfcf611b22cde7dd753df684394ab06c9`<br>`tian15919` APPROVED / `503d4a6bfcf611b22cde7dd753df684394ab06c9` | `5bcbf24d2ed23d03d898a155bb1b500f56511ef6` |
| [#48](https://github.com/YanYunYiZhe/XianWen/pull/48) | [`fb90370e59a5899f107c0f5483adfd2502f4cd09`](https://github.com/YanYunYiZhe/XianWen/commit/fb90370e59a5899f107c0f5483adfd2502f4cd09) | `iirenezhu` COMMENTED / `b5a379f854d02bf4882d4e40a59b848c3d8eea4b`<br>`zhangbanbanzbb` APPROVED / `c1fc299522e61eaa089b8305365229c7378bfee7`<br>`tian15919` APPROVED / `c1fc299522e61eaa089b8305365229c7378bfee7` | `b1c02a5ba60f8a3faf9eff20171d872b07dcaaac` |
| [#27](https://github.com/YanYunYiZhe/XianWen/pull/27) | [`dfdce71465616376ea6c2f10722b4d5f3355af5d`](https://github.com/YanYunYiZhe/XianWen/commit/dfdce71465616376ea6c2f10722b4d5f3355af5d) | `zhangbanbanzbb` APPROVED / `2a9c6e2b658a603d55c2566943aafd9fd4f9d7c7` | `65c64ec7fa862371e3a56805cb5c7974cd48b4b8` |

## 最终交付前尚需本人补验

1. 五人逐一确认 README 的个人贡献和审查对应关系；对使用 AI 辅助发布的 Review，由实际成员确认已阅读、理解和核对。
2. E 对 #48 更新后的回归与升级说明补一次本人复核；D 对 #27 的新预算测试补一次本人复核。如现有平台另有记录，提供链接即可更正本表。
3. #51 追加校验提交 `e6bb765` 如需声称“最终 head 全量复核”，由实际审查人补验；本次不会代替成员发布。
4. A 的 AI 事件提案采用与亲自核验已于 2026-12-07 获本人确认；其余四位仍待提供/确认，不把产品调用 AI 的测试等同于开发者验证 AI 建议的个人经历。
