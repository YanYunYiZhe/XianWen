"""新版基础地点与种子事件。

这些是发布内容，不依赖 AI 或插件。筛选器把它们与已登记生成事件
一并视为 SeedEvent。旧网页仍使用 legacy/base_content.py。
"""

from xianwen.core.events.seed import (
    NarrativeBrief,
    SeedChoice,
    SeedEvent,
    StateRequirement,
)
from xianwen.core.state.world_state import LocationRecord, StandardEffect

VILLAGE_ID = "base.village"
SECRET_REALM_ID = "base.secret_realm"
TIDE_WORLDLINE_ID = "base.spirit_tide"
TIDE_STAGE = "surge"
TIDE_EVENT_ID = "base.tide.surge"
TIDE_RETURN_ID = "base.tide.return"
TIDE_EBB_ID = "base.tide.ebb"
SPIRIT_MINE_ID = "base.spirit_mine"
IGNORED_MINE_SUMMARY = "北矿三年未顾，矿口又塌了一截。"


def _cultivation_delta(amount: int) -> tuple[StandardEffect, ...]:
    """构造当前种子回合已支持的修为变化。"""
    return (
        StandardEffect(
            effect_type="cultivation_delta",
            amount=amount,
        ),
    )


def _move(location_id: str) -> tuple[StandardEffect, ...]:
    """构造移动到已登记地点的效果。"""
    return (StandardEffect(effect_type="move", target_id=location_id),)


VILLAGE = LocationRecord(
    id=VILLAGE_ID,
    name="青石村口",
    description=(
        "三棵老槐树围出一片被踩得发亮的石坪，往北是上山的小径，"
        "往南是挑水必经的井台。村里人日出而作，话不多，见了生人先看鞋。"
    ),
)

SECRET_REALM = LocationRecord(
    id=SECRET_REALM_ID,
    name="落霞古涧",
    description=(
        "青石村北面山腹里的一道深涧，日头偏西时涧口泛红。"
        "雾从水声最密处漫出来，进过涧的人回村后都不太愿提。"
    ),
)

BASE_LOCATIONS: tuple[LocationRecord, ...] = (VILLAGE, SECRET_REALM)

MORNING_TRAINING = SeedEvent(
    id="base.morning_training",
    category="daily",
    fallback_scene_text=(
        "天还没亮透，青石村口的石坪上结了一层薄霜。"
        "你照着记下来的吐纳法站定，膝弯发酸，"
        "气息走到喉间就散了，像漏了底的碗。"
    ),
    ai_prompt=(
        "描写玩家在村口石坪清晨站桩吐纳的场景，文风克制具体，"
        "只写身体感受与周围声响，不写系统提示。"
        "选项 id 与 effects 由数据层给定，不得修改选项 id，"
        "不得修改 effects，不得新增或删减选项；"
        "可在选项文本范围内自由润色结果叙述，"
        "不得引入死亡、突破、年份变化。"
    ),
    narrative_brief=NarrativeBrief(
        premise="玩家修为为零，在村口石坪独自尝试最基础的吐纳桩功，无人指点。",
        tone="清淡、笨拙、略带寒意，不写奇遇。",
        required_beats=(
            "写出清晨石坪的具体环境细节（霜、石面、远处声响）",
            "写出玩家功法生疏带来的身体不适",
            "落到一个具体的选择动作上",
        ),
        allowed_improvisation=(
            "可以补充村民路过、鸡鸣、炊烟等生活细节",
            "可以描写呼吸与腿脚的细微感觉",
        ),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能出现灵气暴动、天降异象、高人现身",
            "不能出现死亡或突破情节",
        ),
    ),
    choices=(
        SeedChoice(
            id="hold_stance",
            fallback_label="咬牙站完这一炷香",
            result_hint="桩功勉强撑住，气息稍顺",
            fallback_result_text=(
                "香灰落尽时你腿抖得厉害，扶住石墩才没坐倒。"
                "胸口那口气总算沉下去半分，虽未入定，比昨日多撑了片刻。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="force_through",
            fallback_label="不管气散，硬多站一炷香",
            result_hint="强撑过头，气息岔了一岔",
            fallback_result_text=(
                "第二炷香没烧到一半，你眼前发白，气从喉间倒灌回去，"
                "太阳穴突突直跳。勉强收势时，先前那点顺遂全散了，得从头再来。"
            ),
            effects=_cultivation_delta(-1),
        ),
        SeedChoice(
            id="rest_on_stone",
            fallback_label="靠着石墩歇一歇",
            result_hint="歇过劲来，但错过了清晨那口气",
            fallback_result_text=(
                "你靠着石墩坐下，看挑水的妇人从井台回来，朝你笑了一句。"
                "等再起身时天已大亮，晨间那股清冷气息散了，"
                "这一趟只当是认了认桩子的位置。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    weight=1,
    location_ids=(VILLAGE_ID,),
)

VILLAGE_WELL_GOSSIP = SeedEvent(
    id="base.village_well_gossip",
    category="social",
    fallback_scene_text=(
        "井台边，卖炭的老周把扁担横在石栏上歇气，"
        "跟人说起北面山涧这几日起雾，雾一漫到涧口，进去的人就没见回来。"
        "他说得不紧不慢，像在讲别人的事。"
    ),
    ai_prompt=(
        "描写村口井台边卖炭老周与村人闲谈的场景，"
        "消息要说得含糊、带忌讳，不作解释也不作恐吓。"
        "选项 id 与 effects 由数据层给定，不得修改选项 id，"
        "不得修改 effects，不得新增或删减选项；"
        "不得让玩家在本事件中离开村子或进入秘境。"
    ),
    narrative_brief=NarrativeBrief(
        premise="村里人私下议论落霞古涧起雾与失踪的旧事，玩家恰好在场听见。",
        tone="乡野闲谈，语气平常，忌讳藏在停顿里。",
        required_beats=(
            "写出井台边的具体劳作场景与人物动作",
            "让老周说出关于北面山涧起雾与不归者的见闻",
            "给玩家一个插话、搭手或走开的选择落点",
        ),
        allowed_improvisation=(
            "可以补充其他村民的插话、炭篓、井绳、水汽等细节",
            "可以让老周说话前后不搭",
        ),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能让玩家当场进入落霞古涧",
            "不能出现确凿的秘境内情或宝物线索",
            "不能出现死亡情节描写",
        ),
    ),
    choices=(
        SeedChoice(
            id="ask_detail",
            fallback_label="追问雾是从哪一段涧口起的",
            result_hint="记住了一句含混的忌讳",
            fallback_result_text=(
                "老周抬眼看了看你，只说雾起时水声会先停，停了就别再往里走。"
                "他不再多讲，把扁担重新上肩。这句话你记下了，"
                "至于真假，村里没人肯接下去说。"
            ),
        ),
        SeedChoice(
            id="help_carry",
            fallback_label="帮老周把炭篓抬上坡",
            result_hint="抬担时呼吸与步伐合上了拍",
            fallback_result_text=(
                "两人一前一后抬着炭篓上坡，老周在前头喊号子，"
                "你跟着他的节奏换气，走上坡顶竟不觉胸口发闷。"
                "放下篓子时你才回过神，方才那一路的呼吸法子，"
                "比你独自站桩顺得多。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="leave_quietly",
            fallback_label="不接话，转身走开",
            result_hint="避开了闲谈，也失了话头",
            fallback_result_text=(
                "你退出井台，脚下的碎石响了一声。老周的话头顿了顿，"
                "等人群散了也没再提北面的事。"
                "往后你要打听山涧的消息，怕是得多费几回口舌。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    weight=1,
    location_ids=(VILLAGE_ID,),
)

NORTH_MOUNTAIN_PATH = SeedEvent(
    id="base.north_mountain_path",
    category="exploration",
    fallback_scene_text=(
        "村口往北的小径被草叶压得发亮，尽头没入山腹的阴影。"
        "井台那边的人说过北面起雾，小径本身还干着，只是越走越静。"
    ),
    ai_prompt=(
        "描写玩家站在青石村口北面小径起点的场景，写出路与山影，"
        "不写已经进入涧中。选项 id 与 effects 由数据层给定，不得修改。"
    ),
    narrative_brief=NarrativeBrief(
        premise="玩家人在村口，可以沿北面小径前往落霞古涧，也可以留下。",
        tone="克制、具体，不写奇遇。",
        required_beats=(
            "写出北面小径的具体路况",
            "点到山涧在更北处，但不写涧中所见",
            "落到出发或留下两个选择",
        ),
        allowed_improvisation=("可以补充草叶、石子、远处水声",),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能在本事件里描写已经站在涧中",
            "不能出现死亡或突破",
        ),
    ),
    choices=(
        SeedChoice(
            id="go_north",
            fallback_label="顺着小径往北走",
            result_hint="离开村口，走进落霞古涧",
            fallback_result_text=(
                "你沿小径走了约莫一炷香，草叶上的露水打湿裤脚。"
                "水声近了，红雾贴着涧口漫出来。回头已经看不见井台。"
            ),
            effects=_move(SECRET_REALM_ID),
        ),
        SeedChoice(
            id="stay_at_village",
            fallback_label="先留在村口",
            result_hint="这一年还没进山",
            fallback_result_text=(
                "你在小径口站了一会儿，又退回石坪。北面的水声还在，人仍在村里。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    weight=1,
    location_ids=(VILLAGE_ID,),
)

SECRET_REALM_MIST = SeedEvent(
    id="base.secret_realm_mist",
    category="exploration",
    fallback_scene_text=(
        "红雾贴着涧底流动，水声忽然远，忽然又近。"
        "你站在一块被水磨圆的青石上，脚边碎石一踩就打滑，"
        "来时的路已经被雾吞掉半截。"
    ),
    ai_prompt=(
        "描写玩家独自站在落霞古涧涧口的场景，"
        "雾与水声是主要压力来源，不给出秘境真相与来历说明。"
        "选项 id 与 effects 由数据层给定，不得修改选项 id，"
        "不得修改 effects，不得新增或删减选项；"
        "不得让玩家在本事件中突破、死亡或改换地点。"
    ),
    narrative_brief=NarrativeBrief(
        premise="玩家循雾误入落霞古涧涧口，尚未深入，只能凭水声与石径判断去留。",
        tone="湿冷、安静、有压迫感，不作渲染。",
        required_beats=(
            "写出红雾与水声造成的方位感错乱",
            "写出涧底湿滑、寒冷的具体身体感受",
            "给出前行、细听与退避三种落点",
        ),
        allowed_improvisation=(
            "可以补充石上苔痕、旧年刻痕、滴水声、雾气浓淡变化等细节",
            "可以描写雾气在脸上凝结水珠的触感",
            "不得解释雾的成因",
        ),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能出现洞府、法宝、前人遗蜕等具体发现",
            "不能出现死亡或突破情节",
            "不能让玩家与村中人物在涧内碰面",
        ),
    ),
    choices=(
        SeedChoice(
            id="follow_stone_path",
            fallback_label="顺着水磨过的石径再往里走一段",
            result_hint="在雾里摸到一段可走的路",
            fallback_result_text=(
                "石径窄得只容一脚，你贴着涧壁挪了二十来步，雾在脸上结成水珠。"
                "走到一处转角，风忽然通了，胸口那股闷气散开，脚步也稳了些。"
                "你没有再往前，但记住了这条能走的路。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="listen_to_water",
            fallback_label="停在原地，听水声辨方位",
            result_hint="听得久了，寒气侵入膝骨",
            fallback_result_text=(
                "你屏息听了很久，水声始终隔着雾飘忽不定。"
                "等回过神，鞋袜已经湿透，寒气顺着膝弯往上爬，"
                "起身时半边身子发麻，那口气滞在肋下，好一会儿才转开。"
            ),
            effects=_cultivation_delta(-1),
        ),
        SeedChoice(
            id="retreat_before_dark",
            fallback_label="趁天色未暗，沿原路退回",
            result_hint="全身而退，却一无所获",
            fallback_result_text=(
                "你退回涧口时天已擦黑，鞋底沾满湿泥，裤脚一路滴水。"
                "这一趟什么也没摸着，只把来路记了个大概。"
                "摸黑走完山道，井台的灯又出现在坡下。"
            ),
            effects=_move(VILLAGE_ID),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    weight=1,
    location_ids=(SECRET_REALM_ID,),
    tags=("mist",),
)

SPIRIT_MINE = SeedEvent(
    id=SPIRIT_MINE_ID,
    category="daily",
    fallback_scene_text=(
        "村北废矿的木架歪着，矿口比去年又矮了一截。"
        "挑水的人绕着走，没人把扁担伸进去。"
        "你站在碎石堆外，能听见里面有细石往下掉。"
    ),
    ai_prompt=(
        "描写青石村北废矿矿口的场景，只写塌口、木架和碎石，"
        "不解释矿里有什么，也不让玩家进入落霞古涧。"
        "选项 id 与 effects 由数据层给定，不得修改选项 id，"
        "不得修改 effects，不得新增或删减选项。"
    ),
    narrative_brief=NarrativeBrief(
        premise="北矿没人照管，矿口又塌了一点。玩家可以下去看，也可以离开。",
        tone="平实、带一点危险，不写奇遇。",
        required_beats=(
            "写出矿口比先前更矮的具体样子",
            "写出没人靠近的原因是塌石，不是灵潮",
            "落到下去看或离开两个选择",
        ),
        allowed_improvisation=("可以补充木架、碎石、煤灰和远处井台的细节",),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能出现洞府、宝物或高人",
            "不能出现死亡或突破",
            "不能把玩家送进落霞古涧",
        ),
    ),
    choices=(
        SeedChoice(
            id="look_into_the_pit",
            fallback_label="扶着木架，下到矿口看一眼",
            result_hint="看清塌口，人也被碎石磕了一下",
            fallback_result_text=(
                "你扶着歪木架下了两步，一块碎石砸在肩上。"
                "矿口里只有黑和细碎的落石声，没有路再往前。"
                "你退出来时袖口挂着煤灰，那口气也散了半分。"
            ),
            effects=_cultivation_delta(-1),
        ),
        SeedChoice(
            id="leave_the_pit",
            fallback_label="在碎石外站一会儿就走",
            result_hint="记下矿口又矮了，人没有下去",
            fallback_result_text=(
                "你在碎石外站到肩上的灰落尽，没有把脚伸进矿口。"
                "回去的路上井台还在，北矿的塌声被风盖过去了。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    weight=1,
    location_ids=(VILLAGE_ID,),
    tags=("mine",),
)

TIDE_SURGE = SeedEvent(
    id=TIDE_EVENT_ID,
    category="main",
    fallback_scene_text=(
        "这一年的灵潮停在你身边。天色没到黄昏，"
        "潮光先漫过脚边，再在北面收成一条发亮的缝。"
        "你不必站在村口，也能看见潮头挡在山径方向。"
    ),
    ai_prompt=(
        "描写第 3 年灵潮出现在玩家当前所在之处。不要写成玩家一定站在青石村口。"
        "潮是可见的水光，不是天劫。"
        "选项 id 与 effects 由数据层给定，不得修改选项 id，"
        "不得修改 effects，不得新增或删减选项；"
        "不得写死亡、突破，也不得新开一条世界线。"
    ),
    narrative_brief=NarrativeBrief(
        premise=(
            "第 3 年灵潮第一次出现在玩家所在之处。玩家可以入潮、旁观，或避开并回村。"
        ),
        tone="亮、冷、压得很低，不写成灭世。",
        required_beats=(
            "写出潮光停在玩家身边、北面留一条亮缝，不要写成玩家已经站在村口",
            "点明这是这一年躲不开的灵潮",
            "落到入潮、旁观或避开三个选择",
        ),
        allowed_improvisation=("可以补充潮光、湿石、井台和远处水声",),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能出现死亡或突破",
            "不能创建新的世界线",
            "不能写出北矿三年未顾这句核心记录",
        ),
    ),
    choices=(
        SeedChoice(
            id="enter_the_tide",
            fallback_label="走进潮里，把这一年的潮光纳入吐纳",
            result_hint="入潮一小步，气息被潮托住",
            fallback_result_text=(
                "你走进没过脚踝的潮光里，站完一炷香。"
                "潮退时裤脚是干的，胸口那口气却比进来时沉。"
                "这一年的灵潮过去了，你只拿走了能稳住的那一点。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="watch_from_the_bank",
            fallback_label="站在潮边上，看潮过去",
            result_hint="看完整场灵潮，人没有入潮",
            fallback_result_text=(
                "你站在潮边上，看潮光退回北面。"
                "潮尽时石缝里只剩一层湿痕。这一年你没有入潮，也没有受伤。"
            ),
        ),
        SeedChoice(
            id="avoid_and_return",
            fallback_label="避开潮头，退回青石村口",
            result_hint="不入潮，人回到村里",
            fallback_result_text=(
                "你沿潮光的边退开，直到井台的石栏重新踩在脚下。"
                "这一年的灵潮在北面走完，你人还在村里。"
            ),
            effects=_move(VILLAGE_ID),
        ),
    ),
    worldline_id=TIDE_WORLDLINE_ID,
    stage=TIDE_STAGE,
    weight=1,
    required_state=StateRequirement(min_year=3, max_year=3),
    tags=("tide",),
)

TIDE_RETURN = SeedEvent(
    id=TIDE_RETURN_ID,
    category="main",
    fallback_scene_text=(
        "隔了三年，灵潮从落霞古涧的方向又压下来。"
        "这次潮头比第一次高，涧口的红雾被潮光托到山径半腰。"
        "你身边的地面还是干的，北面那条缝却亮得站不住人。"
    ),
    ai_prompt=(
        "描写第 6 年灵潮从落霞古涧再至。不要预设玩家站在青石村口。"
        "潮比第 3 年更高，但不是天劫。"
        "选项 id 与 effects 由数据层给定，不得修改选项 id，"
        "不得修改 effects，不得新增或删减选项；"
        "不得写死亡、突破，也不得新开一条世界线。"
    ),
    narrative_brief=NarrativeBrief(
        premise=(
            "第 6 年灵潮从落霞古涧再至，比第一次更高。玩家可以再入、旁观，或退回村口。"
        ),
        tone="亮、冷，比第一次更近，仍不写成灭世。",
        required_beats=(
            "写出潮头从涧口压到山径的具体样子",
            "点明这是隔了三年再来的一次，比第一次更高",
            "落到再入、旁观或退回三个选择",
        ),
        allowed_improvisation=("可以补充红雾被托起、脚下仍干燥的对比",),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能出现死亡或突破",
            "不能创建新的世界线",
            "不能写成和第 3 年完全相同的村口薄潮",
        ),
    ),
    choices=(
        SeedChoice(
            id="step_into_the_return",
            fallback_label="迎上再至的潮头，只站到脚踝",
            result_hint="第二次入潮，气息被托得更高",
            fallback_result_text=(
                "你迎着从涧口压下来的潮走了几步，潮光没过脚踝就停住。"
                "这次比三年前沉，退开时胸口那口气却更稳。"
                "再至的灵潮过去了，山径上的亮缝也随之合上。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="watch_the_return",
            fallback_label="停在山径口，看潮从涧口退回去",
            result_hint="看完第二次灵潮，人没有再入",
            fallback_result_text=(
                "你停在山径口，看潮光把红雾托高，又慢慢送回涧里。"
                "潮尽时北面只剩一层湿亮。这一次你没有再入潮。"
            ),
        ),
        SeedChoice(
            id="leave_the_return",
            fallback_label="不迎这次潮，退回青石村口",
            result_hint="第二次灵潮过去，人回到村里",
            fallback_result_text=(
                "你没有迎上去。潮光在身后退回涧口时，你已经踩上井台的石栏。"
                "这一年的灵潮再至，又再退，人仍在村里。"
            ),
            effects=_move(VILLAGE_ID),
        ),
    ),
    worldline_id=TIDE_WORLDLINE_ID,
    stage=TIDE_STAGE,
    weight=1,
    required_state=StateRequirement(min_year=6, max_year=6),
    tags=("tide",),
)

TIDE_EBB = SeedEvent(
    id=TIDE_EBB_ID,
    category="main",
    fallback_scene_text=(
        "第十年的灵潮比前两次都薄。"
        "潮光从你脚边退向北面，留下一道将干未干的水痕。"
        "这次潮要是退尽，十年里就没有下一次了。"
    ),
    ai_prompt=(
        "描写第 10 年灵潮退尽。不要预设玩家站在青石村口或井台边。"
        "潮比第 3、6 年更薄，是收束不是灾劫。"
        "选项 id 与 effects 由数据层给定，不得修改选项 id，"
        "不得修改 effects，不得新增或删减选项；"
        "不得写死亡、突破，也不得新开一条世界线。"
    ),
    narrative_brief=NarrativeBrief(
        premise=(
            "第 10 年灵潮退尽。玩家可以收下最后一口潮息、看着它退完，或在退尽前回村。"
        ),
        tone="薄、静、有收束感，不写成失败或飞升。",
        required_beats=(
            "写出潮光变薄、水痕将干的具体样子",
            "点明这是十年里的最后一次灵潮",
            "落到收下、旁观或回村三个选择",
        ),
        allowed_improvisation=("可以补充北面亮缝一点点合上的细节",),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能出现死亡、突破或飞升",
            "不能创建新的世界线",
            "不能写成潮还要再来一次",
        ),
    ),
    choices=(
        SeedChoice(
            id="take_the_last_tide",
            fallback_label="在潮退尽前，收下最后一口潮息",
            result_hint="最后一次入潮，只取能稳住的那口气",
            fallback_result_text=(
                "你在将干的水痕边站定，把最后一口潮息纳入吐纳。"
                "潮光退过脚边时，那口气沉在胸口，没有再散。"
                "十年里的灵潮到这里退尽。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="watch_the_ebb",
            fallback_label="站在潮边上，看潮退完",
            result_hint="看完最后一次退潮，人没有再取",
            fallback_result_text=(
                "你站在潮边上，看潮光一寸寸退回北面。水痕干透后，这一次你没有再取。"
            ),
        ),
        SeedChoice(
            id="return_before_ebb",
            fallback_label="不等潮退尽，先回青石村口",
            result_hint="最后一次灵潮自行退完，人已在村里",
            fallback_result_text=(
                "你在潮还没退尽时走回井台。身后的亮缝自己合上，没有追过来。"
                "这一年的灵潮退完了，你人在村里。"
            ),
            effects=_move(VILLAGE_ID),
        ),
    ),
    worldline_id=TIDE_WORLDLINE_ID,
    stage=TIDE_STAGE,
    weight=1,
    required_state=StateRequirement(min_year=10, max_year=10),
    tags=("tide",),
)

TIDE_BY_YEAR: dict[int, SeedEvent] = {
    3: TIDE_SURGE,
    6: TIDE_RETURN,
    10: TIDE_EBB,
}
TIDE_YEARS = frozenset(TIDE_BY_YEAR)

FORESHADOW_PAYOFF_ID = "base.foreshadow.mist_returns"

FORESHADOW_PAYOFF = SeedEvent(
    id=FORESHADOW_PAYOFF_ID,
    category="foreshadow",
    fallback_scene_text=(
        "北面山涧的雾今夜贴着井台散开，水汽里带着一股没散尽的炭腥。"
        "村里没人再提失踪的事，但石坪上的霜比往年更厚。"
    ),
    ai_prompt=(
        "描写村口被北涧雾气侵到的夜晚，点到为止，不解释失踪真相。"
        "选项 id 与 effects 由数据层给定，不得修改。"
    ),
    narrative_brief=NarrativeBrief(
        premise="到期伏笔没有匹配回收事件，核心调度后备后果：雾已漫到村口。",
        tone="克制、发冷，不写奇遇。",
        required_beats=(
            "写出雾气侵到井台或石坪的具体感受",
            "点明这与先前北涧传闻有关，但不说破",
            "落到记下或躲开两个选择",
        ),
        allowed_improvisation=("可以补充湿冷、炭腥、无人敢停的细节",),
        forbidden_content=(
            "不能新增选项",
            "不能修改效果",
            "不能写出死亡或突破",
            "不能泄露隐藏伏笔原文",
        ),
    ),
    choices=(
        SeedChoice(
            id="note_the_mist",
            fallback_label="在井台记下这股雾气",
            result_hint="把忌讳当成功课记住",
            fallback_result_text=(
                "你在井栏上站了一炷香，雾贴着袖口散去。"
                "胸口那口气沉了沉，像是把先前听来的话又咽回去一遍。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="shut_the_door",
            fallback_label="关紧柴门，当作寻常夜雾",
            result_hint="避开了下文，也没再练功",
            fallback_result_text=(
                "你退回屋里闩上门。雾在门外转了一夜，清晨石坪上只剩一层湿痕，没人再提。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    weight=1,
    tags=("mist",),
)

# 普通年度扩展：年份门槛逐步开放，不抢占三个固定灵潮年。
VILLAGE_ROPE = SeedEvent(
    id="base.village_rope",
    category="social",
    fallback_scene_text=(
        "井台的麻绳磨断了一股，挑水老人正拿细绳接头。"
        "他请你扶住辘轳，又提醒你：用蛮力只会把绳子绷断。"
    ),
    ai_prompt=(
        "描写井台换绳与调匀呼吸的过程，奖励来自实际练习，不许许诺物品或人情值。"
    ),
    narrative_brief=NarrativeBrief(
        premise="玩家在村口帮忙更换井绳，以匀力和呼吸完成劳作。",
        tone="朴素、有人情味。",
        required_beats=("井绳磨损", "匀力与蛮力的区别", "留下帮忙或继续赶路"),
        allowed_improvisation=("井水声和麻绳触感",),
        forbidden_content=("不得修改效果", "不得新增人物关系数值或物品奖励"),
    ),
    choices=(
        SeedChoice(
            id="steady_the_rope",
            fallback_label="调匀呼吸，帮着慢慢换绳",
            result_hint="劳作中练习匀力，修为 +1",
            fallback_result_text=(
                "你随辘轳起落调匀呼吸，绳结终于稳住，行气也比先前顺畅。修为 +1。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="pull_by_force",
            fallback_label="抢着猛拉，尽快换完",
            result_hint="蛮力扰乱气息，修为损耗按实际结算",
            fallback_result_text=(
                "你猛然发力，断股勒进掌心，气息也被带乱，只好停手调息。"
            ),
            effects=_cultivation_delta(-1),
        ),
        SeedChoice(
            id="leave_the_well",
            fallback_label="提醒老人小心，先行离开",
            result_hint="错过一次劳作练习，修为不变",
            fallback_result_text=(
                "你提醒老人别独自提重桶便离开，换绳的机会留给了后来人。修为不变。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    location_ids=(VILLAGE_ID,),
    required_state=StateRequirement(min_year=2),
    tags=("village", "practice"),
)

BREATHING_REFINEMENT = SeedEvent(
    id="base.breathing_refinement",
    category="training",
    fallback_scene_text=(
        "几年的吐纳已有些根底，你却总在收功时胸口发紧。"
        "今日石坪无人，你可以花时间重练最慢的一段，也可以强催气息试着多走一周。"
    ),
    ai_prompt=("描写已有根基后的吐纳取舍，强调耐心练习与强催的后果，不写突破。"),
    narrative_brief=NarrativeBrief(
        premise="修为已有根底，玩家选择打磨收功细节或强催气息。",
        tone="专注、克制。",
        required_beats=("收功时的滞涩", "慢练与强催的取舍"),
        allowed_improvisation=("呼吸与石坪上的影子",),
        forbidden_content=("不得改奖励", "不得写境界突破或获得新功法"),
    ),
    choices=(
        SeedChoice(
            id="rebuild_the_rhythm",
            fallback_label="放慢吐纳，重新打磨收功",
            result_hint="耐心练稳已有功底，修为 +2",
            fallback_result_text=(
                "你舍去求快的念头，反复练习收功，直到胸口的滞涩渐渐散去。修为 +2。"
            ),
            effects=_cultivation_delta(2),
        ),
        SeedChoice(
            id="force_the_cycle",
            fallback_label="强催气息，多走一周",
            result_hint="强催打乱气息，修为 -1",
            fallback_result_text=(
                "你把气息推得太急，旧日的滞涩反倒更重，只得退回基础调息。"
            ),
            effects=_cultivation_delta(-1),
        ),
        SeedChoice(
            id="pause_the_practice",
            fallback_label="暂且收功，放弃这次精练",
            result_hint="避开强催，也放弃精练机会",
            fallback_result_text=(
                "你收好蒲席，决定不在今日勉强自己，这次精练的机会随日影过去。修为不变。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    location_ids=(VILLAGE_ID,),
    required_state=StateRequirement(min_year=4, min_cultivation=2),
    tags=("training",),
)

REALM_STONE_ECHO = SeedEvent(
    id="base.realm_stone_echo",
    category="exploration",
    fallback_scene_text=(
        "古涧水位落下，石壁下露出一道浅浅的平台。水滴在凹槽里反复回响，"
        "像一段忽快忽慢的吐纳。平台尽头湿滑，退路仍是来时的石径。"
    ),
    ai_prompt=("描写在古涧听滴水练习呼吸或返回村口的选择，不写未登记宝物。"),
    narrative_brief=NarrativeBrief(
        premise=("古涧出现可立足的浅台，玩家可静听水声练习，或冒进，或返回村口。"),
        tone="幽静而有风险。",
        required_beats=("浅台与滴水回响", "湿滑边缘", "明确退路"),
        allowed_improvisation=("水声和石壁反光",),
        forbidden_content=("不得新增地点ID", "不得虚构物品奖励或突破"),
    ),
    choices=(
        SeedChoice(
            id="listen_on_the_ledge",
            fallback_label="停在稳固处，随水声调息",
            result_hint="借回响练稳节奏，修为 +2",
            fallback_result_text=(
                "你没有走向深处，只在平稳石面上随水声调息，收功时"
                "呼吸已不再追逐回响。修为 +2。"
            ),
            effects=_cultivation_delta(2),
        ),
        SeedChoice(
            id="reach_into_the_crack",
            fallback_label="踩向湿滑尽头，追查声源",
            result_hint="滑倒耗损气息，修为损耗按实际结算",
            fallback_result_text=(
                "你脚下一滑，抓住石棱才退回浅台，追声的气力耗在了惊慌里。"
            ),
            effects=_cultivation_delta(-1),
        ),
        SeedChoice(
            id="return_from_the_ledge",
            fallback_label="放弃探查，沿原路回村",
            result_hint="放弃练习机会，返回青石村口",
            fallback_result_text=(
                "你记住浅台的位置，沿来路返回青石村口，没有继续探查。修为不变。"
            ),
            effects=_move(VILLAGE_ID),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    location_ids=(SECRET_REALM_ID,),
    required_state=StateRequirement(min_year=5),
    tags=("realm", "exploration"),
)

TIDE_SILT = SeedEvent(
    id="base.tide_silt",
    category="aftermath",
    fallback_scene_text=(
        "灵潮退后，村北沟渠积下细白的泥沙，堵住了半边水口。"
        "泥里只剩微弱余息。你可以循着水流慢慢清理，也可以趁余息未散强行吸纳。"
    ),
    ai_prompt=(
        "描写灵潮退后的沟渠清理，少量修为来自辨认余息，不写灵潮再起或新奖励类型。"
    ),
    narrative_brief=NarrativeBrief(
        premise=("第三年灵潮已退，村口沟渠有残留泥沙，玩家选择如何面对余息。"),
        tone="潮后平静，仍需谨慎。",
        required_beats=("堵塞沟渠", "微弱余息", "慢清或强吸或避开"),
        allowed_improvisation=("流水恢复的声音",),
        forbidden_content=("不得改变世界线", "不得新增固定灵潮节点", "不得改效果"),
    ),
    choices=(
        SeedChoice(
            id="clear_the_waterway",
            fallback_label="循水清淤，辨认残留余息",
            result_hint="在清淤中学会分辨余息，修为 +1",
            fallback_result_text=(
                "水流重新穿过沟渠，你在清理中辨出了余息散去的节奏"
                "，收获了一点行气经验。修为 +1。"
            ),
            effects=_cultivation_delta(1),
        ),
        SeedChoice(
            id="grasp_the_residue",
            fallback_label="强吸泥沙里的残息",
            result_hint="残息混浊，立即散去残息并停手调息；效果由核心结算",
            fallback_result_text=(
                "残息混着湿冷直冲胸口，你连忙散去残息，停手调息，等胸口的湿冷渐渐退去。"
            ),
            effects=_cultivation_delta(-1),
        ),
        SeedChoice(
            id="avoid_the_silt",
            fallback_label="绕开沟渠，不碰残息",
            result_hint="避开风险，也放弃辨息机会",
            fallback_result_text=(
                "你绕开白泥走回村里，沟渠仍待人清理，这次没有修行收获。修为不变。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    location_ids=(VILLAGE_ID,),
    required_state=StateRequirement(min_year=4, max_year=9),
    tags=("tide_aftermath",),
)

BASE_SEEDS: tuple[SeedEvent, ...] = (
    MORNING_TRAINING,
    VILLAGE_WELL_GOSSIP,
    NORTH_MOUNTAIN_PATH,
    SPIRIT_MINE,
    SECRET_REALM_MIST,
    TIDE_SURGE,
    TIDE_RETURN,
    TIDE_EBB,
    VILLAGE_ROPE,
    BREATHING_REFINEMENT,
    REALM_STONE_ECHO,
    TIDE_SILT,
)
