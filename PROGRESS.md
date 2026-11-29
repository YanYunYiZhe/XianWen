# Progress

## 当前状态
- 步骤 1–6 已在 `feat/seed-contract-draft` 落地：筛选、开局、准备、提交、十年结局、AI Mock。
- `prepare_turn` 可注入 `TurnGenerator`；缺省仍走种子后备文本。
- Mock 叙事通过校验后展示；内容提案校验通过后登记，只加版本不加年份。
- 已登记生成事件下一回合进入候选池；本回合仍锁定候选种子。
- 旧 Web 仍走 LegacyGameState；草稿分支尚未合并。

## 下一步
- 或先补换地点/更多事件，让秘境与第二条世界线可玩。
- 或做事件簿摘要、伏笔认证调度。
- 之后再做新版存档与 Web 接入 `GameState`。
- E 可按 `TurnGenerator` 接真实模型，替换 Mock。

## 已知问题
- 世界线切换与第 3/6/10 年重大事件尚未实现。
- 开局默认仍循环村口事件；秘境仍需换地点才能到达。
- 条件 DSL 尚未实现；结算效果类型仍然很窄。
- `default_content_generation_policy()` 只服务 Mock，生产默认值未冻结。
- 新 `GameState` 尚未接入 Web 与存档迁移。
- `AGENTS.md` 引用的插件文档与 `docs/adr/` 当前不存在。
