# Progress

## 当前状态
- 分支 `feat/year-time-slot` 已推送。PR 为 #11，目标 `develop`。
- 每年由世界种子抽取时段。村口北面山径可进入落霞古涧，退回选项回到青石村口。
- 第 3、6、10 年准备时切到 `base.spirit_tide` / `surge`，分别锁定 `base.tide.surge`、`base.tide.return`、`base.tide.ebb`。其他年份切回 `base.main` / `opening`。
- 这三年若没打到灵矿，事件簿追加「北矿三年未顾，矿口又塌了一截。」
- 默认事件池可走完十年：`Random(5)` 为碌碌，`Random(1)` 为入门。Web 仍走 `LegacyGameState`。
- 插件总方案已在 `docs/plugin-prd-v1.md`；A 的可读投影、效果与拒绝规则提案见 `docs/A-插件核心边界提案.md`，待 B/C/D 评审并落实。

## 下一步
- 等 B 复核 PR #11 的文档补丁后再合并。
- B 据 A 的边界提案冻结字段级 SPI；C 用人物关系插件检验，D 负责通用界面与存档。
- D 迁移存档与 Web；E 接主模型；C 按契约接示例插件。

## 已知问题
- 灵潮年会盖过同年到期伏笔的回收锁定；没打中回收仍按过期结清。
- 条件 DSL 未做。插件还不能提交 `move`，也不能改世界线。
- 新 `GameState` 尚未接入 Web 与存档迁移。
- 插件行动、私有状态、界面声明和启用/禁用尚未实现；A 的文档是评审提案，不是已实现接口。
- LICENSE、最终设计文档、发行物、真模型和 Review 闭环待验收。
