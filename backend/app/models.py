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
    # Incremented to invalidate every session of the account (MFA change, role change, logout everywhere).
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Document(Base):
    __tablename__ = "documents"
    id = Column(String, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    filename = Column(String, nullable=False)
    mime_type = Column(String, nullable=False)
    size = Column(Integer, nullable=False)
    storage_path = Column(String, nullable=False)
    # not_analyzed | unavailable (no OCR engine / unsupported format) | no_text | needs_review
    analysis_status = Column(String, nullable=False, default="not_analyzed", server_default="not_analyzed")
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
    """A consequential operation prepared by an automation or a dossier, waiting for a human decision.

    Lifecycle: pending -> approved (execution=manual_required) -> done_manually, or pending -> rejected.
    No integration is connected, so nothing is ever executed automatically.
    """
    __tablename__ = "pending_actions"
    id = Column(Integer, primary_key=True, index=True)
    automation_id = Column(Integer, ForeignKey("automations.id"), nullable=True, index=True)
    run_id = Column(Integer, ForeignKey("automation_runs.id"), nullable=True)
    dossier_id = Column(Integer, ForeignKey("dossiers.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    action_type = Column(String, nullable=False)  # send_email | update_record
    payload = Column(Text, nullable=False)  # JSON
    status = Column(String, nullable=False, default="pending")  # pending | approved | rejected
    # Without a working integration an approved action is never executed automatically.
    execution = Column(String, nullable=False, default="not_executed")  # not_executed | manual_required | done_manually
    decided_at = Column(DateTime(timezone=True), nullable=True)
    done_at = Column(DateTime(timezone=True), nullable=True)
    done_by = Column(Integer, ForeignKey("users.id"), nullable=True)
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


class RateLimitBucket(Base):
    """Fixed-window counter for sensitive endpoints, shared by every process (key = SHA-256 digest)."""
    __tablename__ = "rate_limit_buckets"
    key = Column(String, primary_key=True)
    hits = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)


class Dossier(Base):
    """An order or shipment file owned by one user. Every field is optional except the owner.

    ``field_meta`` (JSON) records, per field, where the value comes from (manual entry, analysed
    text or a linked document) and whether it still needs a human check. ``version`` protects
    against concurrent edits (optimistic locking).
    """
    __tablename__ = "dossiers"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    kind = Column(String, nullable=False, default="order")  # order | shipment
    status = Column(String, nullable=False, default="to_complete")
    reference = Column(String(100), nullable=True, index=True)
    client_name = Column(String(200), nullable=True)
    client_contact = Column(String(200), nullable=True)
    order_date = Column(String(10), nullable=True)  # ISO YYYY-MM-DD
    requested_date = Column(String(10), nullable=True)  # ISO YYYY-MM-DD
    destination = Column(String(200), nullable=True)
    incoterm = Column(String(3), nullable=True)
    incoterm_place = Column(String(100), nullable=True)
    currency = Column(String(3), nullable=True)
    total_amount = Column(String(32), nullable=True)  # decimal as text, never a float
    payment_terms = Column(String(300), nullable=True)
    notes = Column(Text, nullable=True)
    items = Column(Text, nullable=True)  # JSON list of lines
    field_meta = Column(Text, nullable=True)  # JSON
    source_run_id = Column(Integer, nullable=True)  # informative only: runs are purged by retention
    version = Column(Integer, nullable=False, default=1)
    archived_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DossierDocument(Base):
    __tablename__ = "dossier_documents"
    dossier_id = Column(Integer, ForeignKey("dossiers.id"), primary_key=True)
    document_id = Column(String, ForeignKey("documents.id"), primary_key=True, index=True)
    added_at = Column(DateTime(timezone=True), server_default=func.now())


class ChecklistItem(Base):
    """One expected piece of a dossier. ``present`` is a user statement or an indicative text match,
    never a verification of the file itself."""
    __tablename__ = "checklist_items"
    id = Column(Integer, primary_key=True, index=True)
    dossier_id = Column(Integer, ForeignKey("dossiers.id"), nullable=False, index=True)
    label = Column(String(200), nullable=False)
    doc_type = Column(String(50), nullable=True)
    status = Column(String, nullable=False, default="missing")  # present | missing | to_confirm
    source = Column(String, nullable=False, default="manual")  # manual | text
    note = Column(String(500), nullable=True)
    document_id = Column(String, ForeignKey("documents.id"), nullable=True)
    position = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
