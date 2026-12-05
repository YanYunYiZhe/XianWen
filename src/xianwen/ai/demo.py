"""在命令行试玩新版核心。"""

import os
from random import Random

import httpx

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.core import prepare_turn, start_new_game, submit_choice
from xianwen.core.state.game_state import GameState


def main() -> None:
    key = os.environ.get("XIANWEN_MODEL_API_KEY", "").strip()
    with httpx.Client(trust_env=False) as client:
        generator = (
            DeepSeekTurnGenerator(client, key)
            if key and key != "YOUR_API_KEY_HERE"
            else None
        )
        state = start_new_game()
        rng = Random(0)
        while not state.ended:
            prepared = prepare_turn(state, rng, generator=generator)
            previous_events = state.world.dynamic.generated_content.events
            prepared_events = prepared.world.dynamic.generated_content.events
            for event in prepared_events[len(previous_events) :]:
                print(f"已登记生成事件：{event.id}")
            settled = _play_turn(prepared, generator)
            if settled is None:
                return
            state = settled
        print(f"结局：{state.ending_id}")


def _play_turn(
    state: GameState, generator: DeepSeekTurnGenerator | None
) -> GameState | None:
    pending = state.pending
    if pending is None:
        raise RuntimeError("未能准备回合")

    if any(
        event.id == pending.seed_id
        for event in state.world.dynamic.generated_content.events
    ):
        print(f"当前回合为生成事件：{pending.seed_id}")
    print(
        "叙事来源：DeepSeek" if generator and generator.used_model else "叙事来源：后备"
    )
    if generator and generator.budget_exhausted:
        print("模型调用已暂停，后续回合使用后备文本。")
    elif generator and generator.budget_warning:
        print("本局模型 token 用量已达预算的 80%。")
    print(pending.scene_text)
    for index, choice in enumerate(pending.choices, start=1):
        print(f"{index}. {choice.display_text}")

    choice_by_number = {
        str(index): choice for index, choice in enumerate(pending.choices, start=1)
    }
    try:
        selection = input("选择编号（q 退出）：").strip()
    except EOFError:
        return None
    if selection.lower() == "q":
        return None
    selected = choice_by_number.get(selection)
    if selected is None:
        print("无效编号，回合未结算。")
        return None
    result = submit_choice(
        state, pending.seed_id, selected.choice_id, pending.prepared_version
    )
    print(result.result_text)
    print(
        f"第 {result.state.world.core.year} 年，修为 {result.state.player.cultivation}"
    )
    return result.state


if __name__ == "__main__":
    main()
