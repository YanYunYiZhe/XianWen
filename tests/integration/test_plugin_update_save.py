"""插件私有进度能随新版游戏状态保存并继续年度回合。"""

from random import Random

import pytest

from xianwen.core import (
    PluginStateRecord,
    commit_plugin_updates,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.core.state.plugin_updates import InvalidPluginStateUpdateError
from xianwen.web.save import (
    PluginMeta,
    SaveFormatError,
    dump_save,
    load_save,
    load_save_document,
)

_PLUGIN_META = {"alan-example": PluginMeta("0.1.0", "2")}


def test_read_then_write_preserves_plugin_list_and_progress() -> None:
    locked = prepare_turn(start_new_game(), Random(1))
    changed = commit_plugin_updates(
        locked,
        plugin_id="alan-example",
        expected_version=locked.world.core.state_version,
        updates=(
            PluginStateRecord("alan-example", "alan.affinity", 3),
            PluginStateRecord("alan-example", "alan.talked_year", 1),
        ),
    )
    first = dump_save(changed, _PLUGIN_META)

    loaded = load_save_document(first)
    assert loaded.plugins == _PLUGIN_META

    # 读档后再写档只用存档名单：插件目录缺失时名单与进度都不能被清空。
    rewritten = load_save_document(dump_save(loaded.state, loaded.plugins))
    assert rewritten.plugins == _PLUGIN_META
    assert (
        rewritten.state.world.dynamic.plugin_states
        == changed.world.dynamic.plugin_states
    )


def test_plugin_update_survives_save_and_original_event_still_submits() -> None:
    locked = prepare_turn(start_new_game(), Random(1))
    assert locked.pending is not None
    changed = commit_plugin_updates(
        locked,
        plugin_id="alan-example",
        expected_version=locked.world.core.state_version,
        updates=(
            PluginStateRecord("alan-example", "alan.affinity", 3),
            PluginStateRecord("alan-example", "alan.talked_year", 1),
            PluginStateRecord("alan-example", "alan.quest_token_count", 1),
        ),
    )

    restored = load_save(dump_save(changed, _PLUGIN_META))

    assert restored == changed
    assert restored.pending is not None
    result = submit_choice(
        restored,
        restored.pending.seed_id,
        restored.pending.choices[0].choice_id,
        restored.pending.prepared_version,
    )
    assert result.state.world.core.turn == 2


@pytest.mark.parametrize(
    "key",
    ["api_key", "access_token", "password", "client_secret", "alan.quest_token_count"],
)
def test_credentials_rejected_by_commit_and_save(key: str) -> None:
    from dataclasses import replace

    state = start_new_game()
    record = PluginStateRecord("alan-example", key, "sensitive-value")
    with pytest.raises(InvalidPluginStateUpdateError):
        commit_plugin_updates(
            state,
            plugin_id="alan-example",
            expected_version=state.world.core.state_version,
            updates=(record,),
        )
    assert state.world.dynamic.plugin_states == ()
    # 旧状态或外部构造的状态也不能绕过存档检查。
    unsafe = replace(
        state,
        world=replace(
            state.world,
            dynamic=replace(
                state.world.dynamic,
                plugin_states=(record,),
            ),
        ),
    )
    with pytest.raises(SaveFormatError):
        dump_save(unsafe, _PLUGIN_META)
    import json

    payload = json.loads(dump_save(state, _PLUGIN_META))
    payload["plugin_state"] = {"alan-example": {key: "sensitive-value"}}
    with pytest.raises(SaveFormatError):
        load_save(json.dumps(payload))
