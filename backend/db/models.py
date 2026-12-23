# Database models for AEGIS backend (SQLite → PostgreSQL portable)
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    UUID,
    Boolean,
    Column,
    DateTime,
    String,
    Text,
    Integer,
    Float,
    ForeignKey,
    Index,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.sql import func
from .base import Base


class User(Base):
    """User account."""
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=True)  # null for Google-only accounts
    google_sub = Column(String(255), unique=True, nullable=True, index=True)
    email_verified = Column(Boolean, default=False, nullable=False)  # True only via Google-verified email
    display_name = Column(String(128), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    refresh_token_hash = Column(String(128), nullable=True)
    refresh_token_expires_at = Column(DateTime(timezone=True), nullable=True)
    prev_refresh_token_hash = Column(String(128), nullable=True)  # reuse detection
    execution_halted = Column(Boolean, default=False, nullable=False)  # emergency stop


class Device(Base):
    """Registered device."""
    __tablename__ = "devices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_name = Column(String(128), nullable=False)
    device_type = Column(String(64), nullable=False)  # e.g., "android", "windows"
    platform = Column(String(64), nullable=False)  # e.g., "android", "linux"
    platform_version = Column(String(32), nullable=True)
    device_status = Column(String(32), default="online", nullable=False)
    # Phase 6 device ecosystem. Only hashes are stored: the raw device
    # fingerprint / pairing code / device credential never touch the DB.
    fingerprint_hash = Column(String(64), nullable=True, index=True)
    trust_level = Column(String(16), nullable=False, default="registered")
    # registered|paired|trusted|unverified
    permissions = Column(JSON, nullable=False, default=list)
    credential_hash = Column(String(64), nullable=True, index=True)
    credential_expires_at = Column(DateTime(timezone=True), nullable=True)
    paired_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    app_version = Column(String(64), nullable=True)
    battery_percent = Column(Integer, nullable=True)
    last_seen_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_devices_user_id", "user_id"),
        Index("ix_devices_last_seen", "last_seen_at"),
    )


class Conversation(Base):
    """Conversation thread."""
    __tablename__ = "conversations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_conversations_user_id", "user_id"),
    )


class Message(Base):
    """ individual message in a conversation."""
    __tablename__ = "messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    conversation_id = Column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role = Column(String(32), nullable=False)  # "user", "assistant", "system"
    content = Column(Text, nullable=False)
    provider = Column(String(64), nullable=True)  # e.g., "nvidia_nim", "gemini"
    model = Column(String(128), nullable=True)
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_messages_conversation_id", "conversation_id"),
        Index("ix_messages_created_at", "created_at"),
    )


class Memory(Base):
    """Owner-scoped long-term memory (Phase 5).

    ``kind`` is the Phase 5 taxonomy; ``memory_type`` is kept in sync for
    backward compatibility with the original schema. ``embedding`` stays
    NULL: Phase 5 retrieval is honest lexical BM25 + graph, and a pgvector
    column is Planned (PostgreSQL), not faked in SQLite.
    Correction supersedes: a new row is created and the old row is
    invalidated (status="superseded"), never silently overwritten.
    """
    __tablename__ = "memories"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    memory_type = Column(String(32), nullable=False)  # legacy mirror of kind
    kind = Column(String(32), nullable=False, default="conversation")
    # conversation|project|procedural|preference|decision|outcome
    project_id = Column(UUID(as_uuid=True),
                        ForeignKey("projects.id", ondelete="SET NULL"),
                        nullable=True)
    title = Column(String(255), nullable=True)
    content = Column(Text, nullable=False)
    tags = Column(JSON, nullable=False, default=list)
    source = Column(String(128), nullable=False, default="user")  # provenance
    created_by = Column(String(16), nullable=False, default="user")  # user|agent
    confidence = Column(Float, nullable=False, default=1.0)
    importance = Column(Integer, default=1, nullable=False)
    status = Column(String(16), nullable=False, default="active")
    # active|superseded
    version = Column(Integer, nullable=False, default=1)  # optimistic concurrency
    supersedes_id = Column(UUID(as_uuid=True), nullable=True)
    superseded_by_id = Column(UUID(as_uuid=True), nullable=True)
    invalidated_at = Column(DateTime(timezone=True), nullable=True)
    embedding = Column(JSON, nullable=True)  # Planned pgvector; NULL in Phase 5
    expires_at = Column(
        DateTime(timezone=True), nullable=True
    )  # Soft expiry
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_memories_user_id", "user_id"),
        Index("ix_memories_importance", "importance"),
    )


class AgentTask(Base):
    """Long-running agent task."""
    __tablename__ = "agent_tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_id = Column(
        UUID(as_uuid=True),
        ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
    )
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(32), default="pending", nullable=False)  # pending/planning/awaiting_approval/running/paused/verifying/completed/failed/cancelled
    risk_level = Column(Integer, default=0, nullable=False)  # 0-5
    plan = Column(JSON, nullable=True)  # {alternatives, selected_approach} multi-path record
    acceptance_criteria = Column(JSON, nullable=True)
    checkpoint = Column(JSON, nullable=True)  # {completed_step_numbers, outputs_hash, at}
    result = Column(JSON, nullable=True)  # verifier evidence
    error = Column(Text, nullable=True)
    max_steps = Column(Integer, default=20, nullable=False)
    deadline_seconds = Column(Integer, default=300, nullable=False)
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    started_at = Column(
        DateTime(timezone=True), nullable=True
    )
    completed_at = Column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_agent_tasks_user_id", "user_id"),
        Index("ix_agent_tasks_status", "status"),
    )


class TaskStep(Base):
    """Individual step within an agent task."""
    __tablename__ = "task_steps"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    task_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agent_tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_number = Column(Integer, nullable=False)
    tool_name = Column(String(128), nullable=True)
    input_data = Column(JSON, nullable=True)
    output_data = Column(JSON, nullable=True)
    status = Column(String(32), default="pending", nullable=False)  # pending/running/awaiting_approval/completed/failed/skipped
    depends_on = Column(JSON, nullable=True)  # list of step_numbers
    attempts = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=2, nullable=False)
    idempotency_key = Column(String(128), nullable=True, unique=True)
    approval_id = Column(UUID(as_uuid=True), nullable=True)
    error = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )
    completed_at = Column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_task_steps_task_id", "task_id"),
        Index("ix_task_steps_step_number", "step_number"),
    )


class AuditEvent(Base):
    """Audit log of significant actions."""
    __tablename__ = "audit_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    device_id = Column(
        UUID(as_uuid=True),
        ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
    )
    task_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agent_tasks.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type = Column(String(64), nullable=False)  # e.g., "login", "task_started", "task_completed"
    action = Column(Text, nullable=False)
    result = Column(String(32), nullable=False)  # e.g., "success", "failed", "blocked"
    metadata = Column(JSON, nullable=True)  # Additional context
    prev_hash = Column(String(64), nullable=True)  # tamper-evident chain (Phase 1)
    event_hash = Column(String(64), nullable=True, index=True)
    created_at = Column(
        DateTime(timezone=True), default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_audit_events_user_id", "user_id"),
        Index("ix_audit_events_created_at", "created_at"),
    )

class ApprovalRequest(Base):
    """Server-side approval record for risk>=3 tools. Bound to user+tool+args
    (hash), single-use, expiring. Clients can never self-approve via a flag."""
    __tablename__ = "approval_requests"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id = Column(UUID(as_uuid=True), ForeignKey("user_sessions.id", ondelete="SET NULL"), nullable=True)
    tool = Column(String(128), nullable=False)
    arguments = Column(JSON, nullable=False)
    arguments_hash = Column(String(64), nullable=False)
    risk_level = Column(Integer, nullable=False)
    status = Column(String(32), default="pending", nullable=False)  # pending/executed/denied/expired
    result = Column(JSON, nullable=True)  # tool output, so agent runtime resumes without re-executing
    task_step_id = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (Index("ix_approval_requests_user_status", "user_id", "status"),)


class UserSession(Base):
    """Per-device session (Phase 1). Each sign-in is its own revocable
    session; refresh rotation/reuse-revocation is scoped to this row, so
    one device being compromised or signed out never kills the others."""
    __tablename__ = "user_sessions"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    device_label = Column(String(128), nullable=True)   # e.g. "Galaxy A32", "Web PWA"
    platform = Column(String(64), nullable=True)        # e.g. "android", "web"
    refresh_token_hash = Column(String(128), nullable=True, index=True)
    prev_refresh_token_hash = Column(String(128), nullable=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    last_used_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_user_sessions_user_id", "user_id"),)


class ProviderUsage(Base):
    """One row per model-provider call (Phase 2 usage accounting).
    Tokens/cost are nullable: unknown is recorded as unknown, never 0-faked
    (except request count). No prompt/response content is stored here."""
    __tablename__ = "provider_usage"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    provider = Column(String(64), nullable=False)
    model = Column(String(128), nullable=False)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    estimated_cost_usd = Column(Float, nullable=True)
    streamed = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_provider_usage_user_created", "user_id", "created_at"),)


class Project(Base):
    """Engineering-workspace project (Phase 4). Files live only in the
    owner's confined sandbox dir projects/<id>; repo_url is recorded
    metadata, never fetched/cloned by the server in Phase 4."""
    __tablename__ = "projects"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    repo_url = Column(String(512), nullable=True)
    profile = Column(JSON, nullable=True)  # Project DNA scan profile (no secrets)
    last_scanned_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (Index("ix_projects_user_id", "user_id"),)


class ProjectNote(Base):
    """Project DNA note: convention / known issue / decision / note."""
    __tablename__ = "project_notes"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(32), nullable=False, default="note")
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (Index("ix_project_notes_project_id", "project_id"),)


class SentinelFinding(Base):
    """Sentinel basics finding. Secret values are never stored."""
    __tablename__ = "sentinel_findings"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rule = Column(String(64), nullable=False)
    kind = Column(String(32), nullable=False)  # secret | sast
    severity = Column(String(16), nullable=False)
    file = Column(String(512), nullable=False)
    line = Column(Integer, nullable=False)
    message = Column(Text, nullable=False)
    confidence = Column(String(16), nullable=False, default="likely")
    status = Column(String(32), nullable=False, default="open")
    fingerprint = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_sentinel_findings_project_id", "project_id"),)


class MemoryTombstone(Base):
    """Deletion marker for delta sync. Carries no content, by design."""
    __tablename__ = "memory_tombstones"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    memory_id = Column(UUID(as_uuid=True), nullable=False)  # not an FK: row is gone
    kind = Column(String(32), nullable=True)
    deleted_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_memory_tombstones_user_deleted", "user_id", "deleted_at"),)


class GraphEntity(Base):
    """Knowledge-graph node (Phase 5), owner-scoped, provenance on every row."""
    __tablename__ = "graph_entities"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True)
    entity_type = Column(String(32), nullable=False)
    # project|component|file|dependency|endpoint|memory|decision|incident|service|symbol
    name = Column(String(512), nullable=False)
    attributes = Column(JSON, nullable=True)
    source = Column(String(128), nullable=False, default="user")  # provenance
    confidence = Column(Float, nullable=False, default=1.0)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("user_id", "project_id", "entity_type", "name",
                         name="uq_graph_entity_owner_project_type_name"),
        Index("ix_graph_entities_user_id", "user_id"),
    )


class GraphRelation(Base):
    """Knowledge-graph edge (Phase 5) with provenance/confidence."""
    __tablename__ = "graph_relations"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True)
    source_entity_id = Column(UUID(as_uuid=True), ForeignKey("graph_entities.id", ondelete="CASCADE"), nullable=False)
    target_entity_id = Column(UUID(as_uuid=True), ForeignKey("graph_entities.id", ondelete="CASCADE"), nullable=False)
    relation_type = Column(String(64), nullable=False)
    source = Column(String(128), nullable=False, default="user")  # provenance
    confidence = Column(Float, nullable=False, default=1.0)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("user_id", "source_entity_id", "target_entity_id",
                         "relation_type", name="uq_graph_relation_owner_edge"),
        Index("ix_graph_relations_user_id", "user_id"),
        Index("ix_graph_relations_source", "source_entity_id"),
        Index("ix_graph_relations_target", "target_entity_id"),
    )


class OutcomeRecord(Base):
    """Verified-outcome ledger (Phase 5). Evidence is stored as a hash
    only; statistics are computed from these real records, never invented.
    No silent retraining / prompt or policy mutation is driven from here."""
    __tablename__ = "outcome_ledger"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True)
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    tool = Column(String(128), nullable=True)
    approach = Column(String(255), nullable=True)
    verdict = Column(String(16), nullable=False)  # success|failure|partial
    evidence_hash = Column(String(64), nullable=False)  # sha256 hex, content not stored
    notes = Column(Text, nullable=True)  # redacted on write
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_outcome_ledger_user_created", "user_id", "created_at"),)


class PairingCode(Base):
    """Short-lived single-use device pairing code (Phase 6). Hash only."""
    __tablename__ = "pairing_codes"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code_hash = Column(String(64), nullable=False, unique=True, index=True)
    platform = Column(String(64), nullable=True)  # intended platform, if pinned
    permissions = Column(JSON, nullable=False, default=list)
    trust_level = Column(String(16), nullable=False, default="paired")
    status = Column(String(16), nullable=False, default="pending")  # pending|redeemed|expired|revoked
    expires_at = Column(DateTime(timezone=True), nullable=False)
    redeemed_at = Column(DateTime(timezone=True), nullable=True)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_pairing_codes_user_id", "user_id"),)


class CodeAttempt(Base):
    """Failed code-redemption attempts for rate limiting (Phase 6).
    The source IP is stored hashed, never raw."""
    __tablename__ = "code_attempts"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    kind = Column(String(16), nullable=False)  # pairing|handoff
    ip_hash = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_code_attempts_kind_ip_created", "kind", "ip_hash", "created_at"),)


class DeviceCommand(Base):
    """Queued allowlisted command for a paired device (Phase 6). No shell,
    no accessibility automation: command_type is a closed allowlist and
    payloads are validated per type in core/devices.py."""
    __tablename__ = "device_commands"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    command_type = Column(String(32), nullable=False)
    payload = Column(JSON, nullable=False, default=dict)
    risk_level = Column(Integer, nullable=False, default=0)
    status = Column(String(16), nullable=False, default="queued")
    # queued|dispatched|completed|failed|expired|cancelled
    idempotency_key = Column(String(128), nullable=True)
    result = Column(JSON, nullable=True)  # device-reported, labelled as such
    error = Column(Text, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    dispatched_at = Column(DateTime(timezone=True), nullable=True)
    acked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_device_command_user_idem"),
        Index("ix_device_commands_device_status", "device_id", "status"),
        Index("ix_device_commands_user_id", "user_id"),
    )


class SessionHandoff(Base):
    """Web<->phone session handoff (Phase 6). Transfers a conversation/task
    context reference only -- never credentials or tokens. Hash only."""
    __tablename__ = "session_handoffs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code_hash = Column(String(64), nullable=False, unique=True, index=True)
    source_platform = Column(String(16), nullable=False)  # web|android
    target_platform = Column(String(16), nullable=False)  # web|android
    source_session_id = Column(UUID(as_uuid=True), nullable=True)
    conversation_id = Column(UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True)
    context = Column(JSON, nullable=True)  # bounded, secret-checked note
    status = Column(String(16), nullable=False, default="pending")  # pending|redeemed|expired|revoked
    expires_at = Column(DateTime(timezone=True), nullable=False)
    redeemed_at = Column(DateTime(timezone=True), nullable=True)
    redeemed_session_id = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (Index("ix_session_handoffs_user_id", "user_id"),)


class Notification(Base):
    """In-app notification inbox (Phase 6), owner-scoped, optionally
    device-targeted. dedupe_key makes hooks idempotent per event."""
    __tablename__ = "notifications"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    kind = Column(String(32), nullable=False)  # task_completed|task_failed|approval_needed|device|system|info
    title = Column(String(255), nullable=False)
    body = Column(Text, nullable=True)
    ref_type = Column(String(32), nullable=True)  # task|approval|device|job|handoff
    ref_id = Column(UUID(as_uuid=True), nullable=True)
    dedupe_key = Column(String(160), nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notification_user_dedupe"),
        Index("ix_notifications_user_read_created", "user_id", "read_at", "created_at"),
    )


class ExecutionJob(Base):
    """Bounded remote-execution job (Phase 6). Server jobs run allowlisted
    tools through the Phase 1 policy/approval path; device jobs are claimed
    by a paired device credential and their result is device-reported,
    never presented as server-verified execution."""
    __tablename__ = "execution_jobs"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    device_id = Column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    target = Column(String(16), nullable=False, default="server")  # server|device
    tool = Column(String(128), nullable=False)
    arguments = Column(JSON, nullable=False, default=dict)
    risk_level = Column(Integer, nullable=False, default=0)
    status = Column(String(24), nullable=False, default="queued")
    # queued|claimed|awaiting_approval|completed|failed|cancelled|expired
    idempotency_key = Column(String(128), nullable=True)
    approval_id = Column(UUID(as_uuid=True), nullable=True)
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    claimed_at = Column(DateTime(timezone=True), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=func.now(), nullable=False)
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_execution_job_user_idem"),
        Index("ix_execution_jobs_user_status", "user_id", "status"),
        Index("ix_execution_jobs_device_status", "device_id", "status"),
    )
