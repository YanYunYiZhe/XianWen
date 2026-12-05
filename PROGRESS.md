## 当前状态
- 基线 `origin/develop` `8d551b2`（PR33 已合并）；工作分支 `feat/map-plugin-contract` 在此基线上补地图插件契约。
- 地图插件可以只有 `plugin.toml` + `ui.json`：没有 `events.toml`、没有 `people.json` 也能加载并进导航。
- 地图面板数据只来自核心：`BASE_LOCATIONS` 加 `dynamic.locations`，当前位置取 `player.location_id`，查询不写状态。
- 移动只走核心端口 `plugins/map_host.py::core_move_player`；平台只做前置复核与结果契约校验。
- 人物与纯事件插件保持兼容：`plugins/` 下阿岚与 official-example 原样加载，`LoadedSeedPlugin.person` 语义不变。
- 本地 331 项测试、ruff、mypy 全部通过；新增 19 条地图契约测试（`tests/unit/test_map_plugin_contract.py`）。
- 样例 `examples/map-example/` 可直接复制进 `plugins/`；投影形状与错误码见 `docs/plugin-spec.md` 第 13 节。

## 下一步
- 网络恢复后推送分支并开 PR；本机当前无法访问 GitHub（代理节点返回 502）。
- 请 C 按 `examples/map-example` 改自己的地图插件；D 按 `docs/接口文档.md` 3.26 接页面与 `/game/plugins/map/move`。
- PR39 合入后核对 `move_player(state, *, target_location_id, expected_version)` 签名，不一致只改 `core_move_player`。
- D 接入地图页面后，把顶栏入口从 `list_plugin_ui` 换成 `list_plugin_entries`。
- PR31 回归测试仍需同步最终基线后合并。

## 已知问题
- 核心尚无 `move_player`（PR39 未合并），浏览器点“前往”得到 503 `map_unavailable`，状态不变。
- 地图面板暂无 HTML 模板与路由，属 D 的页面范围；平台只提供投影与移动请求形状。
- PR34/35/37 未合入，跨分支契约冲突仍待 A 统一处理。
- 本机 GitHub 不可达（TLS 被重置），推送与查看 PR41 详情需先恢复网络。
