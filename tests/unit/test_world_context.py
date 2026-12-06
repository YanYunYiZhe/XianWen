"""世界事实投影、模型输入以及已有实体生成链路。"""

import json
from dataclasses import FrozenInstanceError, asdict, replace
from random import Random

import httpx
import pytest

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import (
    BASE_SEEDS,
    ChronicleEntry,
    build_world_context,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.core.state.world_state import (
    CharacterRecord,
    LocationRecord,
    PluginStateRecord,
)
from xianwen.web.save import dump_save, load_save


def _history(index):
    return ChronicleEntry(
        id=f"entry.{index}",
        year=index,
        turn=index,
        event_id=f"base.story.{index}",
        choice_id="decline",
        location_id=f"base.place{index}",
        involved_character_ids=(f"base.person{index}",),
        summary="选择拒绝帮助，未获奖励。",
        applied_effects=(),
        summary_source="fallback",
    )


def test_context_is_bounded_factual_read_only_and_excludes_private_data():
    state = start_new_game()
    state = replace(
        state,
        player=replace(state.player, location_id="base.village"),
        chronicle=tuple(_history(i) for i in range(1, 8)),
        world=replace(
            state.world,
            dynamic=replace(
                state.world.dynamic,
                locations=(
                    *state.world.dynamic.locations,
                    *(
                        LocationRecord(f"base.place{i}", f"地方{i}", "长" * 300)
                        for i in range(1, 9)
                    ),
                ),
                characters=tuple(
                    CharacterRecord(f"base.person{i}", f"人物{i}", "村民", "长" * 300)
                    for i in range(1, 9)
                ),
                plugin_states=(PluginStateRecord("example", "hidden", "do-not-send"),),
            ),
        ),
    )
    candidate = replace(
        BASE_SEEDS[0],
        character_ids=tuple(f"base.person{i}" for i in range(1, 9)),
        location_ids=tuple(f"base.place{i}" for i in range(1, 9)),
    )
    before = asdict(state)
    context = build_world_context(state, (candidate,))
    assert context.locations[0].id == "base.village"
    assert context.locations[0].visited
    assert len(context.locations) == len(context.characters) == 5
    assert context.characters[0].id == "base.person1"
    assert context.characters[0].encountered
    assert [entry.year for entry in context.recent_experiences] == [5, 6, 7]
    assert all(entry.choice_id == "decline" for entry in context.recent_experiences)
    assert all(len(place.description) <= 160 for place in context.locations)
    serialized = json.dumps(asdict(context), ensure_ascii=False)
    assert "do-not-send" not in serialized
    assert "foreshadows" not in serialized
    assert "plugin_states" not in serialized
    assert asdict(state) == before
    serializable = replace(
        state,
        world=replace(
            state.world, dynamic=replace(state.world.dynamic, plugin_states=())
        ),
    )
    assert (
        build_world_context(load_save(dump_save(serializable)), (candidate,)) == context
    )
    with pytest.raises(FrozenInstanceError):
        context.year = 100


def test_registered_candidate_person_is_not_claimed_as_encountered():
    state = start_new_game()
    state = replace(
        state,
        world=replace(
            state.world,
            dynamic=replace(
                state.world.dynamic,
                characters=(CharacterRecord("base.doctor", "医者"),),
            ),
        ),
    )
    candidate = replace(BASE_SEEDS[0], character_ids=("base.doctor",))
    context = build_world_context(state, (candidate,))
    assert context.characters[0].encountered is False


@pytest.mark.parametrize("known_person", [True, False])
def test_world_context_reaches_model_and_reuses_existing_entities_after_reload(
    known_person,
):
    seed = BASE_SEEDS[0]
    state = start_new_game()
    prepared = prepare_turn(state, Random(0), seeds=(seed,))
    assert prepared.pending is not None
    # Decline the first opportunity; the model must receive that actual choice.
    declined_id = seed.choices[-1].id
    state = submit_choice(
        prepared, seed.id, declined_id, prepared.pending.prepared_version, seeds=(seed,)
    ).state
    state = replace(
        state,
        world=replace(
            state.world,
            dynamic=replace(
                state.world.dynamic,
                characters=(CharacterRecord("base.doctor", "医者"),),
            ),
        ),
    )
    seed = replace(seed, character_ids=("base.doctor",))
    mock = MockTurnGenerator()
    proposal = mock.generate_content(seed)
    assert proposal is not None
    proposal = replace(
        proposal,
        locations=(),
        characters=(),
        events=(
            replace(
                proposal.events[0],
                location_id="base.village",
                character_ids=("base.doctor" if known_person else "base.unknown",),
            ),
        ),
    )
    requests = []

    def respond(request):
        request_body = json.loads(request.content)
        user = json.loads(request_body["messages"][1]["content"])
        requests.append(user)
        assert (
            user["world_context"]["recent_experiences"][-1]["choice_id"] == declined_id
        )
        assert user["world_context"]["recent_experiences"][-1]["applied_effects"] == []
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 100},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    **asdict(mock.generate_narrative((seed,))),
                                    "content_draft": asdict(proposal),
                                }
                            )
                        },
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        generator = DeepSeekTurnGenerator(client, "test-key")
        generated_state = prepare_turn(
            state, Random(0), seeds=(seed,), generator=generator
        )
        assert (
            prepare_turn(generated_state, Random(1), generator=generator)
            is generated_state
        )
    assert len(requests) == generator.calls == 1
    if not known_person:
        assert generator.content_status == "内容提案未通过核心校验，未登记"
        assert not generated_state.world.dynamic.generated_content.events
        return
    assert generator.content_status == "内容提案已登记"
    assert len(generated_state.world.dynamic.characters) == 1
    assert generated_state.world.dynamic.locations == state.world.dynamic.locations
    generated = generated_state.world.dynamic.generated_content
    assert (
        len(generated.events) == 1
        and not generated.characters
        and not generated.locations
    )
    assert generated_state.pending is not None
    settled = submit_choice(
        generated_state,
        seed.id,
        declined_id,
        generated_state.pending.prepared_version,
        seeds=(seed,),
    ).state
    restored = load_save(dump_save(settled))
    # Third year is a fixed tide; inspect the generated definition directly for reuse.
    definition = json.loads(
        restored.world.dynamic.generated_content.events[0].definition
    )
    assert definition["location_id"] == "base.village"
    assert definition["character_ids"] == ["base.doctor"]
    tide = prepare_turn(restored, Random(0))
    assert tide.pending is not None
    restored = submit_choice(
        tide,
        tide.pending.seed_id,
        tide.pending.choices[0].choice_id,
        tide.pending.prepared_version,
    ).state
    followup = prepare_turn(restored, Random(0), seeds=())
    assert followup.pending is not None
    assert followup.pending.seed_id == generated.events[0].id
    result = submit_choice(
        followup,
        followup.pending.seed_id,
        followup.pending.choices[0].choice_id,
        followup.pending.prepared_version,
        seeds=(),
    )
    assert result.state.player.cultivation == restored.player.cultivation + 1


def test_context_injection_failure_uses_existing_fallback():
    class BrokenContextGenerator(MockTurnGenerator):
        def set_world_context(self, context):
            raise ValueError("context failure")

    seed = BASE_SEEDS[0]
    prepared = prepare_turn(
        start_new_game(), Random(0), seeds=(seed,), generator=BrokenContextGenerator()
    )
    assert prepared.pending is not None
    assert prepared.pending.scene_text == seed.fallback_scene_text
    assert not prepared.world.dynamic.generated_content.events


def test_context_is_consumed_once_and_not_reused_for_direct_calls():
    seed = BASE_SEEDS[0]
    seen = []

    def respond(request):
        payload = json.loads(json.loads(request.content)["messages"][1]["content"])
        seen.append(payload["world_context"])
        narrative = MockTurnGenerator().generate_narrative((seed,))
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 100},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(asdict(narrative)),
                        },
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        generator = DeepSeekTurnGenerator(client, "test-key")
        generator.set_world_context(build_world_context(start_new_game(), (seed,)))
        generator.generate_narrative((seed,))
        generator.generate_narrative((seed,))
    assert seen[0]["year"] == 1
    assert seen[1] is None


def test_candidate_locations_take_priority_over_three_recent_experiences():
    state = start_new_game()
    state = replace(
        state,
        chronicle=tuple(_history(i) for i in range(1, 4)),
        world=replace(
            state.world,
            dynamic=replace(
                state.world.dynamic,
                locations=(
                    *state.world.dynamic.locations,
                    *(
                        LocationRecord(f"base.place{i}", f"地方{i}")
                        for i in range(1, 7)
                    ),
                ),
            ),
        ),
    )
    seeds = (
        replace(BASE_SEEDS[0], location_ids=("base.place4", "base.place5")),
        replace(BASE_SEEDS[1], location_ids=("base.place5", "base.place6")),
    )
    context = build_world_context(state, seeds)
    assert [p.id for p in context.locations] == [
        state.player.location_id,
        "base.place4",
        "base.place5",
        "base.place6",
        "base.place3",
    ]
    assert not context.locations[1].visited
