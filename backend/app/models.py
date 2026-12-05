from sqlalchemy import Column,Integer,String,DateTime,ForeignKey,Boolean
from sqlalchemy.sql import func
from .database import Base
class User(Base):
    __tablename__="users"
    id=Column(Integer,primary_key=True,index=True)
    email=Column(String,unique=True,index=True,nullable=False)
    hashed_password=Column(String,nullable=False)
    is_admin=Column(Boolean,default=False)
    mfa_enabled=Column(Boolean,default=False)
    mfa_secret=Column(String,nullable=True)
    created_at=Column(DateTime(timezone=True),server_default=func.now())
class VisaApplication(Base):
    __tablename__="visa_applications"
    id=Column(Integer,primary_key=True,index=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False)
    nationality=Column(String,nullable=False)
    destination=Column(String,nullable=False)
    visa_type=Column(String,nullable=False)
    purpose=Column(String,nullable=False)
    duration=Column(String,nullable=True)
    residence_country=Column(String,nullable=True)
    status=Column(String,default="draft")
    created_at=Column(DateTime(timezone=True),server_default=func.now())
class Document(Base):
    __tablename__="documents"
    id=Column(String,primary_key=True,index=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False)
    filename=Column(String,nullable=False)
    mime_type=Column(String,nullable=False)
    size=Column(Integer,nullable=False)
    storage_path=Column(String,nullable=False)
    created_at=Column(DateTime(timezone=True),server_default=func.now())

class ChecklistItem(Base):
    __tablename__="checklist_items"
    id=Column(Integer,primary_key=True,index=True)
    application_id=Column(Integer,ForeignKey("visa_applications.id"),nullable=False)
    label=Column(String,nullable=False)
    status=Column(String,default="pending")  # pending|uploaded|awaiting_review|ready
    confirmed_by_user=Column(Boolean,default=False)
    due_date=Column(DateTime(timezone=True),nullable=True)
    created_at=Column(DateTime(timezone=True),server_default=func.now())

class ReviewRequest(Base):
    __tablename__="review_requests"
    id=Column(Integer,primary_key=True,index=True)
    application_id=Column(Integer,ForeignKey("visa_applications.id"),nullable=False)
    requested_by=Column(Integer,ForeignKey("users.id"),nullable=False)
    assigned_to=Column(Integer,ForeignKey("users.id"),nullable=True)
    status=Column(String,default="pending")  # pending|in_progress|completed|rejected
    notes=Column(String,nullable=True)
    created_at=Column(DateTime(timezone=True),server_default=func.now())
class AuditLog(Base):
    __tablename__="audit_logs"
    id=Column(Integer,primary_key=True,index=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False)
    action=Column(String,nullable=False)
    entity_type=Column(String,nullable=False)
    entity_id=Column(String,nullable=False)
    details=Column(String,nullable=True)
    created_at=Column(DateTime(timezone=True),server_default=func.now())
class Consent(Base):
    __tablename__="consents"
    id=Column(Integer,primary_key=True,index=True)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False)
    application_id=Column(Integer,ForeignKey("visa_applications.id"),nullable=False)
    scope=Column(String,nullable=False)  # document_sharing
    granted=Column(Boolean,default=False)
    granted_at=Column(DateTime(timezone=True),nullable=True)
class PaymentIntent(Base):
    __tablename__="payment_intents"
    id=Column(Integer,primary_key=True,index=True)
    application_id=Column(Integer,ForeignKey("visa_applications.id"),nullable=False)
    user_id=Column(Integer,ForeignKey("users.id"),nullable=False)
    provider=Column(String,default="demo")
    amount=Column(Integer,nullable=False)
    currency=Column(String,default="EUR")
    status=Column(String,default="pending")  # pending|paid|failed|refunded
    created_at=Column(DateTime(timezone=True),server_default=func.now())

class OfficialSource(Base):
    __tablename__="official_sources"
    id=Column(Integer,primary_key=True,index=True)
    title=Column(String,nullable=False)
    url=Column(String,nullable=False)
    country=Column(String,nullable=False)
    organization=Column(String,nullable=False)
    content_type=Column(String,nullable=False)
    consulted_at=Column(DateTime(timezone=True),nullable=False)
    verification_status=Column(String,default="unverified")  # unverified|verified|deprecated
class ChecklistRequirement(Base):
    __tablename__="checklist_requirements"
    id=Column(Integer,primary_key=True,index=True)
    label=Column(String,nullable=False)
    source_id=Column(Integer,ForeignKey("official_sources.id"),nullable=False)
    country=Column(String,nullable=False)
    visa_type=Column(String,nullable=False)
    valid_from=Column(DateTime(timezone=True),nullable=False)
    valid_until=Column(DateTime(timezone=True),nullable=True)
    version=Column(Integer,default=1)
    active=Column(Boolean,default=False)  # inactive until validated

class ShareGrant(Base):
    __tablename__="share_grants"
    id=Column(Integer,primary_key=True,index=True)
    owner_id=Column(Integer,ForeignKey("users.id"),nullable=False)
    grantee_email=Column(String,nullable=False)
    application_id=Column(Integer,ForeignKey("visa_applications.id"),nullable=False)
    document_ids=Column(String,nullable=True)  # CSV of doc ids
    expires_at=Column(DateTime(timezone=True),nullable=False)
    revoked=Column(Boolean,default=False)
    created_at=Column(DateTime(timezone=True),server_default=func.now())
class ShareAuditLog(Base):
    __tablename__="share_audit_logs"
    id=Column(Integer,primary_key=True,index=True)
    grant_id=Column(Integer,ForeignKey("share_grants.id"),nullable=False)
    actor_email=Column(String,nullable=False)
    action=Column(String,nullable=False)  # view|download|revoke
    created_at=Column(DateTime(timezone=True),server_default=func.now())


class Appointment(Base):
    __tablename__ = "appointments"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    application_id = Column(Integer, ForeignKey("visa_applications.id"), nullable=False)
    appointment_date = Column(DateTime(timezone=True), nullable=False)
    reminder_date = Column(DateTime(timezone=True), nullable=True)
    timezone = Column(String, nullable=False, default="UTC")
    cancelled = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class NotificationConsent(Base):
    __tablename__ = "notification_consents"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    channel = Column(String, nullable=False)
    granted = Column(Boolean, nullable=False, default=False)
    granted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
