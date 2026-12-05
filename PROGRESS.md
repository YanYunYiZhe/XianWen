## 当前状态
- 基线为 `origin/develop` `8d551b2`（#33 已合并）；地图契约在 `feat/map-plugin-contract`。
- 地图插件可以只有 `plugin.toml` + `ui.json`：没有 `events.toml`、没有 `people.json` 也能加载并进导航（`list_plugin_entries`）。
- 地图面板数据只来自核心 `get_map_view`（只遍历 `dynamic.locations`），核心没有该入口时按同一规则本地投影；查询不写状态。
- 移动只走核心端口 `plugins/map_host.py::core_move_player`，已按 PR39 真实签名 `move_player(state, target_location_id, *, expected_version) -> MapMoveResult` 接线并解包 `result.state`；平台只做前置复核与结果契约校验。
- 人物与纯事件插件保持兼容：阿岚与 official-example 原样加载，`LoadedSeedPlugin.person` 语义不变。
- 本地地图分支覆盖加载、地图投影、移动错误、人物兼容与 #39 接缝。
- 样例 `examples/map-example/` 可直接复制进 `plugins/`；投影形状与错误码见 `docs/plugin-spec.md` 第 13 节。

## 下一步
- 在 GitHub 上开 PR（分支已推送），描述里说明本实现取代 PR44 的 `provider="core.map"` 路线。
- C 的 #45 按 `examples/map-example` 调整声明。D 按接口文档 3.26 复用 `/game/plugins/actions`，根据面板数据源分派。
- D 接入地图页面后，把顶栏入口从 `list_plugin_ui` 换成 `list_plugin_entries`。
- PR31 回归测试仍需同步最终基线后合并。

## 已知问题
- PR39 未合并进 develop 时，浏览器点“前往”得到 503 `map_unavailable`，状态不变（接缝已按 PR39 写好，合并后即可用）。
- 地图面板暂无 HTML 模板与路由，属 D 的页面范围；平台只提供投影与移动请求形状。
- PR35/37 未合入，跨分支契约冲突仍待 A 统一处理。
