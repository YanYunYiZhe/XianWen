"""Run a no-key HTTP acceptance probe from an extracted course runtime ZIP."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from xianwen.plugins import load_seed_plugins
from xianwen.web.save import load_save

ROOT = Path(__file__).resolve().parents[1]


def saved(page: str) -> str:
    match = re.search(r'name="save"\s+value="([^"]*)"', page)
    assert match is not None, "Missing save in response"
    return html.unescape(match.group(1))


def core_hashes() -> dict[str, str]:
    return {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (ROOT / "src/xianwen/core").rglob("*.py")
    }


def exercise(client: httpx.Client) -> dict[str, object]:
    assert client.get("/").status_code == 200
    assert client.get("/health").json() == {"status": "ok", "service": "xianwen"}
    response = client.post(
        "/game/start",
        data={
            "plugin_choice": "1",
            "plugins": ["alan-example", "map-example", "official-example"],
        },
    )
    assert response.status_code == 200
    save = saved(response.text)
    state = load_save(save)

    def action(current: str, plugin: str, action_id: str, target: str):
        snapshot = load_save(current)
        return client.post(
            "/game/plugins/actions",
            json={
                "save": current,
                "request": {
                    "plugin_id": plugin,
                    "panel_id": "places" if plugin == "map-example" else "people",
                    "action_id": action_id,
                    "target_id": target,
                    "expected_version": snapshot.world.core.state_version,
                },
            },
        )

    blocked = action(save, "map-example", "travel", "base.secret_realm")
    assert blocked.status_code == 409 and blocked.json()["code"] == "turn_pending"
    talk = action(save, "alan-example", "talk", "alan-example.alan")
    assert talk.status_code == 200
    save = talk.json()["save"]
    duplicate = action(save, "alan-example", "talk", "alan-example.alan")
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "condition_not_met"
    accepted = action(save, "alan-example", "accept_quest", "alan-example.alan")
    assert accepted.status_code == 200
    save = accepted.json()["save"]
    rewards = False
    resumed = False
    moved = False
    for turn in range(1, 11):
        state = load_save(save)
        pending = state.pending
        assert pending is not None and state.world.core.turn == turn
        response = client.post(
            "/game/choice",
            data={
                "save": save,
                "event_id": pending.seed_id,
                "choice_id": pending.choices[0].choice_id,
                "expected_version": str(pending.prepared_version),
            },
        )
        assert response.status_code == 200
        if turn == 10:
            assert "十年已尽" in response.text and "重新体验" in response.text
            break
        save = saved(response.text)
        state = load_save(save)
        if not moved:
            target = (
                "base.secret_realm"
                if state.player.location_id == "base.village"
                else "base.village"
            )
            travel = action(save, "map-example", "travel", target)
            assert travel.status_code == 200
            after = load_save(travel.json()["save"])
            assert after.player.location_id == target
            assert after.world.core.year == state.world.core.year
            assert after.world.core.turn == state.world.core.turn
            save = travel.json()["save"]
            moved = True
        state = load_save(save)
        if state.player.location_id != "base.village":
            back = action(save, "map-example", "travel", "base.village")
            assert back.status_code == 200
            save = back.json()["save"]
            state = load_save(save)
        if state.world.core.year >= 4 and not rewards:
            delivered = action(
                save, "alan-example", "deliver_herb", "alan-example.alan"
            )
            assert delivered.status_code == 200
            after = load_save(delivered.json()["save"])
            assert after.player.cultivation == state.player.cultivation + 2
            save = delivered.json()["save"]
            duplicate = action(
                save, "alan-example", "deliver_herb", "alan-example.alan"
            )
            assert duplicate.status_code == 409
            assert duplicate.json()["code"] == "condition_not_met"
            rewards = True
        response = client.post("/game/next", data={"save": save})
        assert response.status_code == 200
        save = saved(response.text)
        if turn == 4:
            response = client.post("/game/resume", data={"save": save})
            assert response.status_code == 200
            assert load_save(saved(response.text)) == load_save(save)
            resumed = True
    assert rewards and resumed and moved
    off = client.post("/game/start", data={"plugin_choice": "1"})
    assert off.status_code == 200
    off_state = load_save(saved(off.text))
    assert off_state.world.dynamic.plugin_states == ()
    assert 'name="plugin_id"' not in off.text
    return {
        "health": True,
        "ten_turns_to_ending": True,
        "resume_same_pending": resumed,
        "talk_and_duplicate_rejection": True,
        "quest_reward_once": rewards,
        "pending_move_rejection": True,
        "map_move_preserves_year_turn": moved,
        "disabled_plugins_base_game": True,
    }


def main() -> None:
    before = core_hashes()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ)
    env.pop("XIANWEN_MODEL_API_KEY", None)
    env.pop("DEEPSEEK_API_KEY", None)
    env["XIANWEN_PLUGIN_ROOT"] = str(ROOT / "plugins")
    command = [
        sys.executable,
        "-m",
        "uvicorn",
        "xianwen.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    process = subprocess.Popen(
        command, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False
        ) as client:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Uvicorn exited before readiness")
                try:
                    if client.get("/health").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Uvicorn startup timed out")
            result = exercise(client)
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    with tempfile.TemporaryDirectory(prefix="plugin-failure-", dir=ROOT) as name:
        temporary = Path(name).resolve()
        assert temporary.parent == ROOT.resolve()
        shutil.copytree(ROOT / "plugins", temporary / "plugins")
        (temporary / "plugins/map-example/plugin.toml").write_text(
            "[plugin\nid = broken", encoding="utf-8"
        )
        registry = load_seed_plugins(temporary / "plugins")
        assert any(e.plugin_id == "map-example" for e in registry.errors)
        assert {p.id for p in registry.plugins} == {"alan-example", "official-example"}
        result["bad_plugin_isolated"] = True
    assert before == core_hashes()
    result["core_sources_unchanged"] = True
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
