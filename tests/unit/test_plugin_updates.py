"""插件私有状态与年度事件共享核心版本的提交边界。"""

from dataclasses import replace
from random import Random

import pytest

from xianwen.core import (
    InvalidPluginStateUpdateError,
    PluginStateRecord,
    StandardEffect,
    StateVersionConflictError,
    commit_plugin_updates,
    prepare_turn,
    start_new_game,
    submit_choice,
)


def test_plugin_update_preserves_locked_event_and_can_submit_original_choice() -> None:
    locked = prepare_turn(start_new_game(world_seed=1), Random(1))
    assert locked.pending is not None
    before = locked.pending
    other = PluginStateRecord("other", "quest.stage", 2)
    old_favor = PluginStateRecord("alan-example", "alan.affinity", 2)
    locked = replace(
        locked,
        world=replace(
            locked.world,
            dynamic=replace(locked.world.dynamic, plugin_states=(other, old_favor)),
        ),
    )
    updates = (
        PluginStateRecord("alan-example", "alan.affinity", 3),
        PluginStateRecord("alan-example", "alan.talked_year", 1),
    )

    changed = commit_plugin_updates(
        locked,
        plugin_id="alan-example",
        expected_version=locked.world.core.state_version,
        updates=updates,
    )

    assert changed.world.dynamic.plugin_states == (other, *updates)
    assert changed.world.core.state_version == locked.world.core.state_version + 1
    assert changed.world.core.year == locked.world.core.year
    assert changed.world.core.turn == locked.world.core.turn
    assert changed.world.core.time_slot == locked.world.core.time_slot
    assert changed.world.core.worldline_id == locked.world.core.worldline_id
    assert changed.pending == replace(
        before, prepared_version=changed.world.core.state_version
    )
    assert locked.pending == before
    with pytest.raises(StateVersionConflictError):
        commit_plugin_updates(
            changed,
            plugin_id="alan-example",
            expected_version=locked.world.core.state_version,
            updates=updates,
        )
    result = submit_choice(
        changed,
        before.seed_id,
        before.choices[0].choice_id,
        changed.pending.prepared_version,
    )
    assert result.state.world.core.turn == locked.world.core.turn + 1
    assert result.state.pending is None


@pytest.mark.parametrize(
    "updates",
    [
        (PluginStateRecord("other", "affinity", 3),),
        (
            PluginStateRecord("alan-example", "affinity", 3),
            PluginStateRecord("alan-example", "affinity", 4),
        ),
        (PluginStateRecord("alan-example", "affinity", 2**53),),
        (PluginStateRecord("alan-example", "affinity", 1.5),),
        (PluginStateRecord("alan-example", "bad\nkey", 3),),
    ],
)
def test_invalid_batch_keeps_original_state(
    updates: tuple[PluginStateRecord, ...],
) -> None:
    original = start_new_game()
    with pytest.raises(InvalidPluginStateUpdateError):
        commit_plugin_updates(
            original,
            plugin_id="alan-example",
            expected_version=original.world.core.state_version,
            updates=updates,
        )
    assert original.world.dynamic.plugin_states == ()
    assert original.world.core.state_version == 1


@pytest.mark.parametrize(
    "reward",
    [
        StandardEffect("move", target_id="base.secret_realm"),
        StandardEffect("cultivation_delta", amount=True),
        StandardEffect("cultivation_delta", amount=3),
        StandardEffect("cultivation_delta", target_id="another", amount=2),
    ],
)
def test_invalid_reward_cannot_commit_claim_flag(reward: StandardEffect) -> None:
    original = start_new_game()
    with pytest.raises(
        InvalidPluginStateUpdateError, match="invalid plugin cultivation"
    ):
        commit_plugin_updates(
            original,
            plugin_id="alan-example",
            expected_version=1,
            updates=(PluginStateRecord("alan-example", "alan.reward_claimed", True),),
            reward=reward,
        )
    assert original == start_new_game()


def test_core_records_plugin_reward_without_assuming_a_person_quest() -> None:
    original = start_new_game()
    reward = StandardEffect("cultivation_delta", amount=2)
    changed = commit_plugin_updates(
        original,
        plugin_id="cave-exploration",
        expected_version=original.world.core.state_version,
        updates=(PluginStateRecord("cave-exploration", "visited", True),),
        reward=reward,
    )

    (entry,) = changed.chronicle
    assert entry.event_id == "plugin-action.cave-exploration"
    assert entry.choice_id == "reward"
    assert entry.summary == "获得修为 +2。"
    assert entry.applied_effects == (reward,)
    assert changed.player.cultivation - original.player.cultivation == 2


def test_update_without_pending_does_not_prepare_an_event() -> None:
    original = start_new_game()
    changed = commit_plugin_updates(
        original,
        plugin_id="alan-example",
        expected_version=1,
        updates=(PluginStateRecord("alan-example", "flag", True),),
    )
    assert changed.pending is None
    assert changed.world.core.state_version == 2


def test_ended_game_and_stale_pending_cannot_commit_plugin_state() -> None:
    original = start_new_game()
    ended = replace(original, ended=True, ending_id="base.ending.mundane")
    update = (PluginStateRecord("alan-example", "flag", True),)
    with pytest.raises(InvalidPluginStateUpdateError):
        commit_plugin_updates(
            ended, plugin_id="alan-example", expected_version=1, updates=update
        )
    locked = prepare_turn(original, Random(1))
    assert locked.pending is not None
    inconsistent = replace(
        locked,
        pending=replace(
            locked.pending, prepared_version=locked.world.core.state_version + 1
        ),
    )
    with pytest.raises(InvalidPluginStateUpdateError):
        commit_plugin_updates(
            inconsistent,
            plugin_id="alan-example",
            expected_version=inconsistent.world.core.state_version,
            updates=update,
        )
