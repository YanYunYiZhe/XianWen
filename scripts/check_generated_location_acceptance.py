"""Manual acceptance probe; real model calls require --real (never run by pytest)."""

import argparse
import html
import json
import os
import re
from random import Random

import httpx
from fastapi.testclient import TestClient

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.ai.mock import MockTurnGenerator
from xianwen.core import prepare_turn, start_new_game, submit_choice
from xianwen.main import app
from xianwen.web.save import PluginMeta, dump_save, load_save


def hidden(page):
    match = re.search(r'name="save"\s+value="([^"]*)"', page)
    assert match is not None
    return html.unescape(match.group(1))


def check_chain(state, location):
    meta = {"map-example": PluginMeta("0.1.0", "2", 1)}
    save = dump_save(state, meta)
    assert load_save(save) == state
    with TestClient(app, raise_server_exceptions=False) as client:
        panel = client.post(
            "/game/panel",
            data={"save": save, "plugin_id": "map-example", "panel_id": "places"},
        )
        assert panel.status_code == 200, panel.status_code
        assert location.name in panel.text and location.id in panel.text
        blocked = client.post(
            "/game/plugins/actions",
            json={
                "save": save,
                "request": {
                    "plugin_id": "map-example",
                    "panel_id": "places",
                    "action_id": "travel",
                    "target_id": location.id,
                    "expected_version": state.world.core.state_version,
                },
            },
        )
        assert blocked.status_code == 409
        pending = state.pending
        assert pending is not None
        settled = submit_choice(
            state,
            pending.seed_id,
            pending.choices[0].choice_id,
            pending.prepared_version,
        ).state
        moved = client.post(
            "/game/plugins/actions",
            json={
                "save": dump_save(settled, meta),
                "request": {
                    "plugin_id": "map-example",
                    "panel_id": "places",
                    "action_id": "travel",
                    "target_id": location.id,
                    "expected_version": settled.world.core.state_version,
                },
            },
        )
        assert moved.status_code == 200, moved.text[:300]
        data = moved.json()
        restored = load_save(data["save"])
        assert restored.player.location_id == location.id
        assert restored.world.core.year == settled.world.core.year
        assert restored.world.core.turn == settled.world.core.turn
        assert restored.world.core.state_version == settled.world.core.state_version + 1
        assert any(item.id == location.id for item in restored.world.dynamic.locations)
        assert data["summary"]["location_name"] == location.name
        resumed = client.post("/game/resume", data={"save": data["save"]})
        if resumed.status_code != 200:
            return {
                "location_id": location.id,
                "name": location.name,
                "map_visible": True,
                "pending_move_rejected": True,
                "move_and_save": True,
                "year_turn_unchanged_on_move": True,
                "resume_status": resumed.status_code,
                "result": "failed_on_resume",
            }
        after = load_save(hidden(resumed.text))
        assert after.player.location_id == location.id
        assert any(item.id == location.id for item in after.world.dynamic.locations)
    return {
        "location_id": location.id,
        "name": location.name,
        "map_visible": True,
        "pending_move_rejected": True,
        "move_and_resume": True,
        "year_turn_unchanged_on_move": True,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--real", action="store_true")
    args = parser.parse_args()
    key = os.environ.get("DEEPSEEK_API_KEY", "") or os.environ.get(
        "XIANWEN_MODEL_API_KEY", ""
    )
    os.environ.pop("XIANWEN_MODEL_API_KEY", None)
    os.environ["XIANWEN_PLUGIN_ROOT"] = "plugins"
    observations = []
    with httpx.Client(trust_env=False, timeout=40) as client:
        generator = (
            DeepSeekTurnGenerator(client, key) if args.real else MockTurnGenerator()
        )
        if args.real and not key:
            raise RuntimeError("No model credential available")
        state = start_new_game(world_seed=7)
        rng = Random(7)
        for index in range(3 if args.real else 1):
            state = prepare_turn(state, rng, generator=generator)
            locations = [
                item
                for item in state.world.dynamic.locations
                if item.id.startswith("gen.")
            ]
            row = {
                "attempt": index + 1,
                "used_model": getattr(generator, "used_model", False),
                "content_status": getattr(generator, "content_status", "mock"),
                "error": getattr(generator, "last_error", None),
                "calls": getattr(generator, "calls", 0),
                "tokens": getattr(generator, "tokens", 0),
                "locations": [{"id": item.id, "name": item.name} for item in locations],
            }
            observations.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            if locations:
                print(
                    json.dumps(
                        {
                            "mode": "real" if args.real else "mock",
                            "chain": check_chain(state, locations[0]),
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
                return
            pending = state.pending
            assert pending is not None
            state = submit_choice(
                state,
                pending.seed_id,
                pending.choices[0].choice_id,
                pending.prepared_version,
            ).state
            if getattr(generator, "budget_exhausted", False):
                break
        print(
            json.dumps(
                {
                    "mode": "real",
                    "result": "not_observed",
                    "attempts": len(observations),
                },
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
