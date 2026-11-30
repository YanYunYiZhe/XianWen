"""在命令行试玩一个新版核心回合。"""

import os
from random import Random

import httpx

from xianwen.ai.deepseek import DeepSeekTurnGenerator
from xianwen.core import prepare_turn, start_new_game, submit_choice


def main() -> None:
    key = os.environ.get("XIANWEN_MODEL_API_KEY", "").strip()
    with httpx.Client(trust_env=False) as client:
        generator = (
            DeepSeekTurnGenerator(client, key)
            if key and key != "YOUR_API_KEY_HERE"
            else None
        )
        state = prepare_turn(start_new_game(), Random(0), generator=generator)
    pending = state.pending
    if pending is None:
        raise RuntimeError("未能准备回合")

    print(
        "叙事来源：DeepSeek" if generator and generator.used_model else "叙事来源：后备"
    )
    print(pending.scene_text)
    for index, choice in enumerate(pending.choices, start=1):
        print(f"{index}. {choice.display_text}")

    choice_by_number = {
        str(index): choice for index, choice in enumerate(pending.choices, start=1)
    }
    selected = choice_by_number.get(input("选择编号：").strip())
    if selected is None:
        print("无效编号，回合未结算。")
        return
    result = submit_choice(
        state, pending.seed_id, selected.choice_id, pending.prepared_version
    )
    print(result.result_text)
    print(
        f"第 {result.state.world.core.year} 年，修为 {result.state.player.cultivation}"
    )


if __name__ == "__main__":
    main()
