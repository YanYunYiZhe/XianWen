"""插件私有进度能随新版游戏状态保存并继续年度回合。"""

from random import Random

from xianwen.core import (
    PluginStateRecord,
    commit_plugin_updates,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.web.save import dump_save, load_save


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
        ),
    )

    restored = load_save(dump_save(changed))

    assert restored == changed
    assert restored.pending is not None
    result = submit_choice(
        restored,
        restored.pending.seed_id,
        restored.pending.choices[0].choice_id,
        restored.pending.prepared_version,
    )
    assert result.state.world.core.turn == 2
