from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean, Text
from sqlalchemy.sql import func
from .database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_admin = Column(Boolean, default=False)
    mfa_enabled = Column(Boolean, default=False)
    mfa_secret = Column(String, nullable=True)  # Fernet-encrypted when MFA_ENCRYPTION_KEY is set
    # Last TOTP time step accepted, so a code cannot be replayed within its validity window.
    mfa_last_step = Column(Integer, nullable=True)
    business_sector = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    __tablename__ = "documents"
    id = Column(String, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String, nullable=False)
    mime_type = Column(String, nullable=False)
    size = Column(Integer, nullable=False)
    storage_path = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    """Append-only history of what users and automations did. Never stores input content."""
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    action = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_id = Column(String, nullable=False)
    details = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Automation(Base):
    __tablename__ = "automations"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    template_id = Column(String, nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    # draft -> configured -> tested -> approved -> active <-> paused
    status = Column(String, nullable=False, default="draft")
    answers = Column(Text, nullable=True)  # JSON
    trigger = Column(Text, nullable=True)  # JSON {"mode": ..., "schedule": ..., "event": ...}
    config_version = Column(Integer, nullable=False, default=0)
    tested_version = Column(Integer, nullable=True)
    # Configuration version the user approved. Any behavioural change bumps config_version,
    # so an approval only counts while approved_version == config_version.
    approved_version = Column(Integer, nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    activated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class AutomationRun(Base):
    __tablename__ = "automation_runs"
    id = Column(Integer, primary_key=True, index=True)
    automation_id = Column(Integer, ForeignKey("automations.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    kind = Column(String, nullable=False)  # test | live
    status = Column(String, nullable=False)  # completed | needs_review
    config_version = Column(Integer, nullable=False)
    input_excerpt = Column(String, nullable=True)  # short masked excerpt (e-mails and long numbers hidden)
    # Keyed HMAC of the input, used only to ignore accidental duplicate live runs (double click).
    input_hash = Column(String, nullable=True, index=True)
    output = Column(Text, nullable=False)  # JSON
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class PendingAction(Base):
    """A consequential operation prepared by an automation, waiting for a human decision."""
    __tablename__ = "pending_actions"
    id = Column(Integer, primary_key=True, index=True)
    automation_id = Column(Integer, ForeignKey("automations.id"), nullable=False, index=True)
    run_id = Column(Integer, ForeignKey("automation_runs.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    action_type = Column(String, nullable=False)  # send_email | update_record
    payload = Column(Text, nullable=False)  # JSON
    status = Column(String, nullable=False, default="pending")  # pending | approved | rejected
    # Without a working integration an approved action is never executed automatically.
    execution = Column(String, nullable=False, default="not_executed")  # not_executed | manual_required
    decided_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class RevokedToken(Base):
    """Revoked JWT identifiers, shared by every process and kept across restarts."""
    __tablename__ = "revoked_tokens"
    jti = Column(String, primary_key=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AuthChallenge(Base):
    """Short-lived, single-use proof that the password step of an MFA login succeeded."""
    __tablename__ = "auth_challenges"
    id = Column(String, primary_key=True)  # jti of the signed challenge cookie
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    attempts = Column(Integer, nullable=False, default=0)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
