"""核心规则引擎的内部 API。

本模块不是插件 SDK。插件只能提交 StandardEffect 等内容提案；
StateTransition、build_state_transition、apply_state_transition 和
advance_world 仅供核心内部使用。插件隔离由 feat/plugin-contract 完成。
"""

from xianwen.core.events.base_content import (
    BASE_LOCATIONS,
    BASE_SEEDS,
    FORESHADOW_PAYOFF,
    FORESHADOW_PAYOFF_ID,
)
from xianwen.core.events.chronicle_text import build_fallback_summary
from xianwen.core.events.context import WorldNarrativeContext, build_world_context
from xianwen.core.events.endings import (
    ENDING_INITIATED,
    ENDING_MUNDANE,
    MAX_TURNS,
    GameEndedError,
)
from xianwen.core.events.foreshadow import (
    ForeshadowAssessor,
    ForeshadowRejectedError,
    ForeshadowValidationError,
    build_prepare_candidates,
    certify_foreshadow,
    select_due_foreshadows,
    select_payoff_seed,
)
from xianwen.core.events.map_travel import (
    InvalidMapMoveError,
    MapLocation,
    MapMoveResult,
    MapView,
    get_map_view,
    move_player,
)
from xianwen.core.events.narrative import (
    InvalidNarrativeDraftError,
    NarrativeChoice,
    NarrativeDraft,
    RenderedChoice,
    RenderedEvent,
    render_fallback_event,
    validate_narrative_draft,
)
from xianwen.core.events.pool import collect_seed_pool
from xianwen.core.events.prepare import make_turn_rng, prepare_turn
from xianwen.core.events.seed import (
    Condition,
    NarrativeBrief,
    SeedChoice,
    SeedEvent,
    StateRequirement,
)
from xianwen.core.events.seed_turn import (
    InvalidSeedTurnError,
    SeedTurnResult,
    UnsupportedStandardEffectError,
    apply_seed_choice,
)
from xianwen.core.events.selection import (
    NoEligibleSeedError,
    RandomSource,
    is_seed_eligible,
    select_candidate_seeds,
)
from xianwen.core.events.start import start_new_game
from xianwen.core.events.submit import (
    NoPendingTurnError,
    PendingTurnMismatchError,
    submit_choice,
)
from xianwen.core.events.turn_generator import TurnGenerator, WorldContextReceiver
from xianwen.core.generation.commit import (
    EmptyGeneratedContentError,
    GeneratedContentConflictError,
    commit_generated_content,
)
from xianwen.core.generation.models import (
    CharacterDraft,
    ChoiceDraft,
    ContentGenerationDraft,
    ContentGenerationPolicy,
    EffectBound,
    EffectDraft,
    EventDraft,
    LocationDraft,
    default_content_generation_policy,
)
from xianwen.core.generation.replay import seed_event_from_generated_record
from xianwen.core.generation.validation import (
    ContentValidationError,
    ValidatedCharacter,
    ValidatedChoice,
    ValidatedEvent,
    ValidatedGeneratedContent,
    ValidatedLocation,
    validate_content_generation,
    validated_event_to_seed_event,
)
from xianwen.core.legacy.engine import (
    InvalidChoiceError,
    InvalidEventError,
    apply_choice,
    get_current_event,
    new_game,
)
from xianwen.core.legacy.models import (
    Choice,
    ChoiceEffect,
    Event,
    LegacyGameState,
    TurnResult,
)
from xianwen.core.state.chronicle import ChronicleEntry
from xianwen.core.state.foreshadow import (
    ForeshadowAssessment,
    ForeshadowBook,
    ForeshadowPolicy,
    ForeshadowProposal,
    ForeshadowRecord,
    default_foreshadow_policy,
)
from xianwen.core.state.game_state import GameState
from xianwen.core.state.pending import PendingChoice, PendingTurn
from xianwen.core.state.player_state import (
    PlayerFlag,
    PlayerState,
    RelationshipValue,
    ReputationValue,
)
from xianwen.core.state.plugin_updates import (
    InvalidPluginStateUpdateError,
    commit_plugin_updates,
)
from xianwen.core.state.world_state import (
    CharacterRecord,
    CoreWorldState,
    DynamicWorldState,
    FactionRecord,
    GeneratedContentRecord,
    GeneratedContentStore,
    InvalidStateTransitionError,
    ItemRecord,
    LocationRecord,
    PluginStateRecord,
    RelationshipRecord,
    StandardEffect,
    StateTransition,
    StateVersionConflictError,
    WorldFlag,
    WorldSnapshot,
    advance_world,
    apply_state_transition,
    build_state_transition,
    create_initial_world,
    roll_time_slot,
    switch_worldline,
)

__all__ = [
    "WorldNarrativeContext",
    "WorldContextReceiver",
    "build_world_context",
    # 第一阶段兼容接口
    "Choice",
    "ChoiceEffect",
    "Event",
    "InvalidChoiceError",
    "InvalidEventError",
    "LegacyGameState",
    "TurnResult",
    "apply_choice",
    "get_current_event",
    "new_game",
    # 玩家与局状态
    "ChronicleEntry",
    "ForeshadowAssessment",
    "ForeshadowAssessor",
    "ForeshadowBook",
    "ForeshadowPolicy",
    "ForeshadowProposal",
    "ForeshadowRecord",
    "ForeshadowRejectedError",
    "ForeshadowValidationError",
    "build_prepare_candidates",
    "certify_foreshadow",
    "default_foreshadow_policy",
    "select_due_foreshadows",
    "select_payoff_seed",
    "build_fallback_summary",
    "GameState",
    "InvalidPluginStateUpdateError",
    "commit_plugin_updates",
    "PendingChoice",
    "PendingTurn",
    "PlayerFlag",
    "PlayerState",
    "RelationshipValue",
    "ReputationValue",
    # 受控内容生成
    "CharacterDraft",
    "ChoiceDraft",
    "ContentGenerationDraft",
    "ContentGenerationPolicy",
    "EffectBound",
    "EffectDraft",
    "EventDraft",
    "LocationDraft",
    "ContentValidationError",
    "EmptyGeneratedContentError",
    "GeneratedContentConflictError",
    "ValidatedCharacter",
    "ValidatedChoice",
    "ValidatedEvent",
    "ValidatedGeneratedContent",
    "ValidatedLocation",
    "commit_generated_content",
    "default_content_generation_policy",
    "seed_event_from_generated_record",
    "validate_content_generation",
    "validated_event_to_seed_event",
    # 种子与叙事契约
    "Condition",
    "InvalidNarrativeDraftError",
    "NarrativeBrief",
    "NarrativeChoice",
    "NarrativeDraft",
    "RenderedChoice",
    "RenderedEvent",
    "SeedChoice",
    "SeedEvent",
    "StateRequirement",
    "NoEligibleSeedError",
    "RandomSource",
    "BASE_LOCATIONS",
    "BASE_SEEDS",
    "FORESHADOW_PAYOFF",
    "FORESHADOW_PAYOFF_ID",
    "ENDING_INITIATED",
    "ENDING_MUNDANE",
    "GameEndedError",
    "MAX_TURNS",
    "TurnGenerator",
    "collect_seed_pool",
    "is_seed_eligible",
    "make_turn_rng",
    "prepare_turn",
    "render_fallback_event",
    "select_candidate_seeds",
    "start_new_game",
    "InvalidMapMoveError",
    "MapLocation",
    "MapMoveResult",
    "MapView",
    "get_map_view",
    "move_player",
    "submit_choice",
    "validate_narrative_draft",
    # 新种子回合
    "InvalidSeedTurnError",
    "NoPendingTurnError",
    "PendingTurnMismatchError",
    "SeedTurnResult",
    "UnsupportedStandardEffectError",
    "apply_seed_choice",
    # 世界状态分层与核心内部迁移接口（非插件 API）
    "CharacterRecord",
    "CoreWorldState",
    "DynamicWorldState",
    "FactionRecord",
    "GeneratedContentRecord",
    "GeneratedContentStore",
    "InvalidStateTransitionError",
    "ItemRecord",
    "LocationRecord",
    "PluginStateRecord",
    "RelationshipRecord",
    "StandardEffect",
    "StateTransition",
    "StateVersionConflictError",
    "WorldFlag",
    "WorldSnapshot",
    "advance_world",
    "apply_state_transition",
    "build_state_transition",
    "create_initial_world",
    "roll_time_slot",
    "switch_worldline",
]
