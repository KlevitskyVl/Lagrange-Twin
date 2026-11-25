from typing import Literal, Protocol
from pydantic import BaseModel, Field

UserRole = Literal["boss", "team", "peer", "partner"]
ActionType = Literal["auto_reply", "need_approval", "escalate"]
RiskLevel = Literal["low", "medium", "high"]
ToneMode = Literal["softer", "stricter", "shorter", "formal"]


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class BossProfileDTO(BaseModel):
    boss_name: str
    style_prompt: str
    auto_reply_threshold: float = 0.78
    voice_enabled: bool = True


class TovFeedbackExample(BaseModel):
    target_role: UserRole
    ai_draft: str
    boss_final: str


class IncomingRequest(BaseModel):
    user_id: int
    user_name: str
    user_role: Literal["team", "peer", "partner"]
    message: str
    history: list[ChatMessage] = Field(default_factory=list)
    boss_profile: BossProfileDTO
    feedback_examples: list[TovFeedbackExample] = Field(default_factory=list)


class IncomingDecision(BaseModel):
    action: ActionType
    confidence: float = Field(ge=0.0, le=1.0)
    risk_level: RiskLevel
    reply_text: str
    summary_for_boss: str  # Строго 3 коротких буллита
    sources: list[str] = Field(default_factory=list)
    estimated_time_saved_sec: int = 240


class WeeklyUpdateResult(BaseModel):
    team_text: str  # Адаптирован под устную речь (TTS)
    peer_text: str
    partner_text: str
    nudge_suggestion: str | None = None  # Идея персональной благодарности


class BroadcastDraft(BaseModel):
    target_role: Literal["team", "peer", "partner"]
    intent_summary: str
    draft_text: str


class DigestReport(BaseModel):
    summary_text: str
    top_topics: list[str]  # ТОП-3 частые темы команды
    kb_gap_recommendation: str  # Подсказка по пробелам в БЗ


class MLServiceProtocol(Protocol):
    async def process_incoming(self, req: IncomingRequest) -> IncomingDecision: ...
    async def rewrite_tov(self, draft_text: str, mode: ToneMode, user_role: UserRole) -> str: ...
    async def generate_weekly_update(
        self, week_label: str, raw_metrics: dict, boss: BossProfileDTO
    ) -> WeeklyUpdateResult: ...
    async def split_broadcast(
        self, raw_text: str, boss: BossProfileDTO
    ) -> list[BroadcastDraft]: ...
    async def transcribe_voice(self, audio_bytes: bytes, ext: str = "ogg") -> str: ...
    async def synthesize_voice(
        self, text: str, voice_profile_id: str = "boss_default"
    ) -> bytes: ...
    async def index_document(
        self, doc_id: int, filename: str, content_bytes: bytes, acl_role: UserRole
    ) -> int: ...
    async def delete_document(self, doc_id: int) -> None: ...
    async def build_digest(
        self, recent_questions: list[str], stats_snapshot: dict
    ) -> DigestReport: ...
    async def summarize_group_chat(self, messages: list[str]) -> str: ...
