"""新版基础地点与种子事件。

这些是发布内容，不依赖 AI 或插件。筛选器把它们与已登记生成事件
一并视为 SeedEvent。旧网页仍使用 legacy/base_content.py。
"""

from xianwen.core.events.seed import NarrativeBrief, SeedChoice, SeedEvent
from xianwen.core.state.world_state import LocationRecord, StandardEffect

VILLAGE_ID = "base.village"
SECRET_REALM_ID = "base.secret_realm"


def _cultivation_delta(amount: int) -> tuple[StandardEffect, ...]:
    """构造当前种子回合已支持的修为变化。"""
    return (
        StandardEffect(
            effect_type="cultivation_delta",
            amount=amount,
        ),
    )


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
                "回村还得摸黑走半个时辰的山道，今夜怕是练不成什么了。"
            ),
        ),
    ),
    worldline_id="base.main",
    stage="opening",
    weight=1,
    location_ids=(SECRET_REALM_ID,),
    tags=("mist",),
)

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

BASE_SEEDS: tuple[SeedEvent, ...] = (
    MORNING_TRAINING,
    VILLAGE_WELL_GOSSIP,
    SECRET_REALM_MIST,
)
