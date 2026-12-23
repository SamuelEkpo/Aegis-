# API schemas for AEGIS backend
from typing import Optional, List, Literal
from datetime import datetime, timezone
from pydantic import (AliasChoices, BaseModel, Field, field_validator,
                      model_validator)
from pydantic.config import ConfigDict


# --- Authentication ---

class UserCreate(BaseModel):
    email: str = Field(..., min_length=1, max_length=255, description="User email")
    password: str = Field(..., min_length=8, max_length=256, description="Password, min 8 chars")
    display_name: Optional[str] = Field(None, max_length=128, description="Display name")
    device_label: Optional[str] = Field(None, max_length=128)
    platform: Optional[str] = Field(None, max_length=64)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v):
        if "@" not in v:
            raise ValueError("Valid email required")
        return v.lower()


class GoogleLogin(BaseModel):
    id_token: str = Field(..., min_length=10, description="Google ID token from GIS / Credential Manager")
    device_label: Optional[str] = Field(None, max_length=128)
    platform: Optional[str] = Field(None, max_length=64)

class UserLogin(BaseModel):
    email: str = Field(..., min_length=1, max_length=255, description="User email")
    password: str = Field(..., min_length=1, description="Password")
    device_label: Optional[str] = Field(None, max_length=128)
    platform: Optional[str] = Field(None, max_length=64)


class UserPublic(BaseModel):
    id: str  # UUID as string
    email: str
    display_name: Optional[str] = None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    session_id: Optional[str] = None


# --- Conversation ---

class ConversationCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=255, description="Conversation title")


class ConversationPublic(BaseModel):
    id: str  # UUID as string
    user_id: str  # UUID as string
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    message_count: int = 0
    assistant_message: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    # Model-proposed tool calls (Phase 2): proposals only, never executed
    # by the chat path; execution requires policy + approval flow.
    tool_calls: List[dict] = []
    usage: Optional[dict] = None

    model_config = ConfigDict(from_attributes=True)


class MessageCreate(BaseModel):
    role: str = "user"
    content: Optional[str] = Field(None, max_length=32000)
    message: Optional[str] = Field(None, max_length=32000)
    conversation_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    tools: Optional[List[dict]] = None
    @model_validator(mode="after")
    def _content(self):
        if not self.content: self.content=self.message
        if not self.content: raise ValueError("content required")
        return self


class MessagePublic(BaseModel):
    id: str  # UUID as string
    conversation_id: str  # UUID as string
    role: str
    content: str
    provider: Optional[str] = None
    model: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Agent Tasks ---

TaskStatus = Literal["pending","planning","awaiting_approval","running","paused","verifying","completed","failed","cancelled"]


class TaskStepCreate(BaseModel):
    step_number: int = Field(..., ge=1, description="Step number")
    tool_name: Optional[str] = Field(None, max_length=128, description="Tool name")
    input_data: Optional[dict] = Field(None, description="Input data JSON")
    output_data: Optional[dict] = Field(None, description="Output data JSON")


class TaskStepPublic(BaseModel):
    id: str  # UUID as string
    task_id: str  # UUID as string
    step_number: int
    tool_name: Optional[str]
    input_data: Optional[dict]
    output_data: Optional[dict]
    status: str
    created_at: datetime
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PlanStep(BaseModel):
    tool_name: str = Field(..., max_length=128)
    # Accept input_data as an alias: silently dropping it (Phase 6)
    # lost step arguments for clients using the TaskStep field name.
    arguments: dict = Field(default_factory=dict,
                            validation_alias=AliasChoices("arguments",
                                                          "input_data"))
    depends_on: List[int] = Field(default_factory=list)
    max_attempts: int = Field(2, ge=1, le=5)

class AgentTaskCreate(BaseModel):
    title: str = Field(..., max_length=255, description="Task title")
    description: Optional[str] = Field(None, max_length=10000, description="Task description")
    risk_level: int = Field(0, ge=0, le=5, description="Risk level 0-5")
    steps: List[PlanStep] = Field(default_factory=list, max_length=100)
    acceptance_criteria: List[dict] = Field(default_factory=list)
    alternatives: List[dict] = Field(default_factory=list)  # multi-path record
    selected_approach: Optional[str] = Field(None, max_length=255)
    max_steps: int = Field(20, ge=1, le=100)
    deadline_seconds: int = Field(300, ge=1, le=3600)


class AgentTaskCreateResponse(BaseModel):
    id: str  # UUID as string
    user_id: str  # UUID as string
    title: str
    description: Optional[str]
    status: TaskStatus
    risk_level: int
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    plan: Optional[dict] = None
    acceptance_criteria: Optional[List[dict]] = None
    checkpoint: Optional[dict] = None
    result: Optional[dict] = None
    error: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AgentTaskUpdate(BaseModel):
    status: Optional[TaskStatus] = None
    output_data: Optional[dict] = None


class AgentTaskPublic(AgentTaskCreateResponse):
    steps: List[TaskStepPublic] = []

    model_config = ConfigDict(from_attributes=True)


# --- Devices ---

class DevicePublic(BaseModel):
    id: str  # UUID as string
    device_name: str
    device_type: Optional[str] = None
    platform: Optional[str] = None
    platform_version: Optional[str] = None
    device_status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Model Gateway ---

class ProviderHealth(BaseModel):
    provider: str
    model: str
    status: str  # "configured" | "unconfigured" (no live probe)
    configured: bool = False
    latency_ms: Optional[int] = None
    health: str = "unknown"  # unknown|healthy|degraded|circuit_open
    consecutive_failures: int = 0
    capabilities: dict = {}


class ProviderUsageSummary(BaseModel):
    provider: str
    model: str
    requests: int = 0
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None


class UsageStats(BaseModel):
    provider: str
    model: str
    requests_this_session: int = 0
    tokens_used: int = 0
    cost_estimate: float = 0.0
class DeviceCreate(BaseModel):
    device_name: str
    device_type: str="android"
    platform: str="android"
    platform_version: Optional[str]=None


# --- Phase 4 engineering workspace ---
class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    repo_url: Optional[str] = Field(None, max_length=512)

    @field_validator("repo_url")
    @classmethod
    def _repo_url(cls, v):
        if v is not None and not v.startswith(("https://", "http://")):
            raise ValueError("repo_url must be an http(s) URL")
        return v

class ProjectFileIn(BaseModel):
    path: str = Field(..., min_length=1, max_length=512)
    content: str = Field(..., max_length=512 * 1024)

class ProjectFilesUpload(BaseModel):
    files: List[ProjectFileIn] = Field(..., min_length=1, max_length=200)

class ImpactRequest(BaseModel):
    changed_files: List[str] = Field(..., min_length=1, max_length=200)

class ProjectNoteCreate(BaseModel):
    kind: Literal["convention", "known_issue", "decision", "note"] = "note"
    title: str = Field(..., min_length=1, max_length=255)
    body: Optional[str] = Field(None, max_length=10000)

class ProjectNoteUpdate(BaseModel):
    kind: Optional[Literal["convention", "known_issue", "decision", "note"]] = None
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    body: Optional[str] = Field(None, max_length=10000)

class FindingUpdate(BaseModel):
    # Phase 7 lifecycle + legacy aliases (acknowledged/resolved/false_positive)
    status: Literal["open", "triaged", "fixed", "verified", "wontfix",
                    "acknowledged", "resolved", "false_positive"]
    triage_note: Optional[str] = Field(None, max_length=2000)


class ScanRequest(BaseModel):
    profile: Literal["full", "quick", "secrets", "code", "infra",
                     "dependencies"] = "full"


# --- Phase 5 memory / knowledge graph / outcome ledger ---
MemoryKind = Literal["conversation", "project", "procedural", "preference",
                     "decision", "outcome"]

class MemoryCreate(BaseModel):
    kind: MemoryKind = "conversation"
    content: str = Field(..., min_length=1, max_length=10000)
    title: Optional[str] = Field(None, max_length=255)
    tags: List[str] = Field(default_factory=list, max_length=20)
    project_id: Optional[str] = None
    source: str = Field("user", min_length=1, max_length=128)
    created_by: Literal["user", "agent"] = "user"
    confidence: float = Field(1.0, ge=0.0, le=1.0)
    importance: int = Field(1, ge=1, le=5)
    expires_at: Optional[datetime] = None

class MemoryUpdate(BaseModel):
    # Optimistic concurrency: the version the client last saw is required;
    # a stale write is a 409, never a silent overwrite (cross-device sync).
    expected_version: int = Field(..., ge=1)
    content: Optional[str] = Field(None, min_length=1, max_length=10000)
    title: Optional[str] = Field(None, max_length=255)
    tags: Optional[List[str]] = Field(None, max_length=20)
    kind: Optional[MemoryKind] = None
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    importance: Optional[int] = Field(None, ge=1, le=5)
    expires_at: Optional[datetime] = None

class MemoryCorrect(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    expected_version: Optional[int] = Field(None, ge=1)
    title: Optional[str] = Field(None, max_length=255)
    tags: Optional[List[str]] = Field(None, max_length=20)
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    source: str = Field("correction", min_length=1, max_length=128)

class MemoryLinkCreate(BaseModel):
    target_entity_id: Optional[str] = None
    target_memory_id: Optional[str] = None
    relation_type: str = Field("related_to", min_length=1, max_length=64)

class GraphEntityCreate(BaseModel):
    entity_type: Literal["project", "component", "file", "dependency",
                         "endpoint", "memory", "decision", "incident",
                         "service", "symbol"]
    name: str = Field(..., min_length=1, max_length=512)
    project_id: Optional[str] = None
    attributes: Optional[dict] = None
    source: str = Field("user", min_length=1, max_length=128)
    confidence: float = Field(1.0, ge=0.0, le=1.0)

class GraphRelationCreate(BaseModel):
    source_entity_id: str
    target_entity_id: str
    relation_type: str = Field(..., min_length=1, max_length=64)
    source: str = Field("user", min_length=1, max_length=128)
    confidence: float = Field(1.0, ge=0.0, le=1.0)

class OutcomeCreate(BaseModel):
    verdict: Literal["success", "failure", "partial"]
    task_id: Optional[str] = None
    project_id: Optional[str] = None
    tool: Optional[str] = Field(None, max_length=128)
    approach: Optional[str] = Field(None, max_length=255)
    evidence: Optional[str] = Field(None, max_length=20000)  # hashed, not stored
    evidence_hash: Optional[str] = Field(None, pattern=r"^[0-9a-fA-F]{64}$")
    notes: Optional[str] = Field(None, max_length=2000)

class ContextRequest(BaseModel):
    query: str = Field("", max_length=2000)
    project_id: Optional[str] = None
    kinds: List[MemoryKind] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list, max_length=20)
    char_budget: int = Field(4000, ge=200, le=20000)
    limit: int = Field(10, ge=1, le=50)

# --- Phase 6 device ecosystem ---
class DeviceRegister(BaseModel):
    device_name: str = Field(..., min_length=1, max_length=128)
    device_type: str = Field("web", max_length=64)
    platform: Literal["web", "android"] = "web"
    platform_version: Optional[str] = Field(None, max_length=32)
    # Preferred: client-side sha256 hex so the raw identifier never
    # leaves the device. Raw fingerprint is accepted, hashed server-side
    # and never stored.
    fingerprint_hash: Optional[str] = Field(None, pattern=r"^[0-9a-fA-F]{64}$")
    fingerprint: Optional[str] = Field(None, min_length=8, max_length=256)

class DeviceUpdate(BaseModel):
    device_name: Optional[str] = Field(None, min_length=1, max_length=128)
    trust_level: Optional[Literal["unverified", "registered", "paired", "trusted"]] = None
    permissions: Optional[List[str]] = Field(None, max_length=10)

class PairingCodeCreate(BaseModel):
    platform: Optional[Literal["web", "android"]] = None
    permissions: List[str] = Field(default_factory=lambda: ["notify", "status", "sync"], max_length=10)
    trust_level: Literal["paired", "trusted"] = "paired"

class PairingRedeem(BaseModel):
    code: str = Field(..., min_length=6, max_length=64)
    device_name: str = Field(..., min_length=1, max_length=128)
    platform: Literal["web", "android"]
    platform_version: Optional[str] = Field(None, max_length=32)
    fingerprint_hash: Optional[str] = Field(None, pattern=r"^[0-9a-fA-F]{64}$")
    fingerprint: Optional[str] = Field(None, min_length=8, max_length=256)
    permissions: Optional[List[str]] = Field(None, max_length=10)

class Heartbeat(BaseModel):
    app_version: Optional[str] = Field(None, max_length=64)
    battery_percent: Optional[int] = Field(None, ge=0, le=100)
    status: Optional[Literal["online", "offline"]] = None

class DeviceCommandCreate(BaseModel):
    command_type: str = Field(..., max_length=32)
    payload: dict = Field(default_factory=dict)
    idempotency_key: Optional[str] = Field(None, max_length=128)
    confirmed: bool = False  # owner confirmation for risk>=3 commands
    ttl_minutes: int = Field(15, ge=1, le=120)

class CommandAck(BaseModel):
    status: Literal["completed", "failed"]
    result: Optional[dict] = None
    error: Optional[str] = Field(None, max_length=1000)

class HandoffCreate(BaseModel):
    source_platform: Literal["web", "android"]
    target_platform: Literal["web", "android"]
    conversation_id: Optional[str] = None
    task_id: Optional[str] = None
    note: Optional[str] = Field(None, max_length=500)

class HandoffRedeem(BaseModel):
    code: str = Field(..., min_length=8, max_length=128)

class ExecutionJobCreate(BaseModel):
    tool: str = Field(..., max_length=128)
    arguments: dict = Field(default_factory=dict)
    target: Literal["server", "device"] = "server"
    device_id: Optional[str] = None
    idempotency_key: Optional[str] = Field(None, max_length=128)
    confirmed: bool = False  # owner confirmation for risk>=3 device jobs

class JobComplete(BaseModel):
    status: Literal["completed", "failed"]
    result: Optional[dict] = None
    error: Optional[str] = Field(None, max_length=1000)

class NotificationCreate(BaseModel):
    kind: Literal["info", "system", "device"] = "info"
    title: str = Field(..., min_length=1, max_length=255)
    body: Optional[str] = Field(None, max_length=1000)
    device_id: Optional[str] = None
