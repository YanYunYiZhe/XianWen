"""审核发现的锁定规则、来源、净修为与诊断隔离回归。"""

import html
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path
from random import Random

import pytest

from xianwen.ai.mock import MockForeshadowAssessor, MockTurnGenerator
from xianwen.core import (
    BASE_SEEDS,
    InvalidSeedTurnError,
    prepare_turn,
    start_new_game,
    submit_choice,
)
from xianwen.core.state.foreshadow import ForeshadowProposal
from xianwen.plugins import load_seed_plugins
from xianwen.web.plugins import PLUGIN_ROOT_ENV
from xianwen.web.save import PluginMeta, dump_save, load_save


def _page_state(response):
    match = re.search(r'name="save" value="([^"]*)"', response.text)
    assert match
    return load_save(html.unescape(match.group(1)))


@pytest.mark.parametrize("change_version", [False, True])
def test_locked_plugin_rule_change_is_rejected_without_rewriting_save(
    tmp_path, monkeypatch, client, change_version
):
    root = Path(__file__).resolve().parents[2]
    plugin = tmp_path / "official-example"
    shutil.copytree(root / "plugins" / "official-example", plugin)
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(tmp_path))
    registry = load_seed_plugins(tmp_path)
    seed = registry.events[0]
    state = prepare_turn(start_new_game(), Random(0), seeds=(seed,))
    meta = {"official-example": PluginMeta("0.2.0", "2")}
    saved = dump_save(state, meta)
    events = plugin / "content" / "events.toml"
    original = events.read_text(encoding="utf-8")
    events.write_text(
        original.replace("cultivation_delta = 1", "cultivation_delta = 2"),
        encoding="utf-8",
    )
    if change_version:
        manifest = plugin / "plugin.toml"
        manifest.write_text(
            manifest.read_text(encoding="utf-8").replace("0.2.0", "0.2.1"),
            encoding="utf-8",
        )
    changed_seed = load_seed_plugins(tmp_path).events[0]
    with pytest.raises(InvalidSeedTurnError, match="content has changed"):
        submit_choice(
            state,
            seed.id,
            "talk",
            state.pending.prepared_version,
            seeds=(changed_seed,),
        )
    for endpoint in ("/game/resume", "/game/choice"):
        response = client.post(
            endpoint,
            data={
                "save": saved,
                "event_id": seed.id,
                "choice_id": "talk",
                "expected_version": state.pending.prepared_version,
            },
        )
        assert response.status_code == 409
        assert "内容已改变" in response.text
        assert _page_state(response) == state
        assert "0.2.0" in response.text
    events.write_text(original, encoding="utf-8")
    resumed = client.post("/game/resume", data={"save": saved})
    assert resumed.status_code == 200
    assert _page_state(resumed) == state


def test_generated_event_not_owned_by_plugin_named_gen(monkeypatch, client):
    from xianwen.plugins import SeedPluginRegistry

    monkeypatch.setattr(
        "xianwen.web.plugins.load_registry", lambda **kw: SeedPluginRegistry()
    )
    seed = BASE_SEEDS[0]
    initial = prepare_turn(
        start_new_game(), Random(0), seeds=(seed,), generator=MockTurnGenerator()
    )
    initial = submit_choice(
        initial,
        seed.id,
        seed.choices[0].id,
        initial.pending.prepared_version,
        seeds=(seed,),
    ).state
    from xianwen.core import move_player

    initial = move_player(
        initial,
        "gen.location.1.1",
        expected_version=initial.world.core.state_version,
    ).state
    state = prepare_turn(initial, Random(0), seeds=())
    assert state.pending.seed_id.startswith("gen.event.")
    saved = dump_save(state, {"gen": PluginMeta("1.0", "2")})
    resumed = client.post("/game/resume", data={"save": saved})
    assert resumed.status_code == 200
    assert _page_state(resumed) == state
    result = client.post(
        "/game/choice",
        data={
            "save": saved,
            "event_id": state.pending.seed_id,
            "choice_id": state.pending.choices[0].choice_id,
            "expected_version": state.pending.prepared_version,
        },
    )
    assert result.status_code == 200


@pytest.mark.parametrize("illegal", [False, True])
def test_diagnostic_failure_never_changes_core_commit_or_fallback(illegal):
    class BadDiagnostic(MockTurnGenerator):
        def record_content_result(self, accepted):
            raise RuntimeError("diagnostic only")

        def generate_content(self, seed):
            draft = super().generate_content(seed)
            return replace(draft, derived_from_seed_id="unknown") if illegal else draft

    seed = BASE_SEEDS[0]
    state = prepare_turn(
        start_new_game(), Random(0), seeds=(seed,), generator=BadDiagnostic()
    )
    assert state.pending is not None
    assert bool(state.world.dynamic.generated_content.events) == (not illegal)


def test_result_reports_net_cultivation_including_foreshadow_lapse(client):
    seed = BASE_SEEDS[0]
    state = prepare_turn(start_new_game(), Random(0), seeds=(seed,))
    proposal = ForeshadowProposal(
        source_event_id=seed.id,
        source_choice_id=seed.choices[0].id,
        content="雾中留有异声。",
        payoff_tags=("mist",),
        proposed_due_turn=2,
    )
    state = submit_choice(
        state,
        seed.id,
        seed.choices[0].id,
        state.pending.prepared_version,
        seeds=(seed,),
        proposal=proposal,
        assessor=MockForeshadowAssessor(),
    ).state
    for i in range(50):
        prepared = prepare_turn(state, Random(i), seeds=(seed,))
        if prepared.pending.seed_id == seed.id:
            break
    assert prepared.pending.seed_id == seed.id
    response = client.post(
        "/game/choice",
        data={
            "save": dump_save(prepared),
            "event_id": seed.id,
            "choice_id": seed.choices[0].id,
            "expected_version": prepared.pending.prepared_version,
        },
    )
    assert response.status_code == 200
    result = _page_state(response)
    assert result.player.cultivation == state.player.cultivation
    assert "本年修为：0" in response.text


def test_old_pending_fields_load_with_safe_defaults():
    state = prepare_turn(start_new_game(), Random(0), seeds=(BASE_SEEDS[0],))
    document = json.loads(dump_save(state))
    fields = document["game"]["fields"]["pending"]["fields"]
    fields.pop("source_plugin_id")
    fields.pop("seed_fingerprint")
    restored = load_save(json.dumps(document))
    assert restored.pending.seed_fingerprint is None
    assert restored.pending.seed_id == state.pending.seed_id


def test_alan_character_reference_upgrade_preserves_locked_old_save(
    tmp_path, monkeypatch, client
):
    root = Path(__file__).resolve().parents[2]
    plugin = tmp_path / "alan-example"
    shutil.copytree(root / "plugins" / "alan-example", plugin)
    monkeypatch.setenv(PLUGIN_ROOT_ENV, str(tmp_path))
    events = plugin / "content" / "events.toml"
    upgraded = events.read_text(encoding="utf-8")
    old = upgraded.replace('character_ids = ["alan-example.alan"]\n', "")
    assert old != upgraded
    events.write_text(old, encoding="utf-8")
    registry = load_seed_plugins(tmp_path)
    seed = next(seed for seed in registry.events if seed.id == "alan-example.herb_talk")
    state = prepare_turn(start_new_game(), Random(0), seeds=(seed,))
    meta = {"alan-example": PluginMeta(registry.plugins[0].version, "2", 2)}
    saved = dump_save(state, meta)
    assert state.pending is not None
    payload = {
        "save": saved,
        "event_id": seed.id,
        "choice_id": "listen",
        "expected_version": state.pending.prepared_version,
    }

    events.write_text(upgraded, encoding="utf-8")
    changed = next(
        seed
        for seed in load_seed_plugins(tmp_path).events
        if seed.id == "alan-example.herb_talk"
    )
    assert changed.character_ids == ("alan-example.alan",)
    with pytest.raises(InvalidSeedTurnError, match="content has changed"):
        submit_choice(
            state, seed.id, "listen", state.pending.prepared_version, seeds=(changed,)
        )
    for endpoint in ("/game/resume", "/game/choice"):
        response = client.post(endpoint, data=payload)
        assert response.status_code == 409
        assert "内容已改变" in response.text
        assert _page_state(response) == state

    # Restore the original plugin, finish the locked turn, then upgrade.
    events.write_text(old, encoding="utf-8")
    resumed = client.post("/game/resume", data={"save": saved})
    assert resumed.status_code == 200
    assert _page_state(resumed) == state
    settled = client.post("/game/choice", data=payload)
    assert settled.status_code == 200
    after = _page_state(settled)
    assert after.pending is None
    events.write_text(upgraded, encoding="utf-8")
    response = client.post("/game/next", data={"save": dump_save(after, meta)})
    assert response.status_code == 200
    updated = _page_state(response)
    assert any(p.id == "alan-example.alan" for p in updated.world.dynamic.characters)
