# models.py -- ALL SQLAlchemy models. Frozen at H0 (Build Spec S3).
# One model correction from the master doc: FLAGGED is not a state, it is a derived
# attribute. Six states only: AVAILABLE, ALLOCATED, IN_TRANSIT, IN_USE, OVERDUE, IN_SERVICE.
#
# Never computed-and-stored -- always derived on read: utilisation ratio, intent
# deviation, trust score, exposure, value ledger. Storing them creates a second
# source of truth that drifts, which is the exact bug this product is about.

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, JSON, Text, Boolean
)
from sqlalchemy.orm import relationship
from db import Base

class SystemConfig(Base):
    __tablename__ = "system_config"
    key = Column(String, primary_key=True)
    value_float = Column(Float, nullable=False)
    updated_at = Column(DateTime, nullable=False)


class Customer(Base):
    __tablename__ = "customers"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)

    sites = relationship("Site", back_populates="customer")
    operators = relationship("Operator", back_populates="customer")


class Site(Base):
    __tablename__ = "sites"
    id = Column(String, primary_key=True)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=False)
    name = Column(String, nullable=False)
    lat = Column(Float, nullable=False)
    lon = Column(Float, nullable=False)
    radius_km = Column(Float, nullable=False, default=2.0)

    customer = relationship("Customer", back_populates="sites")


class Operator(Base):
    __tablename__ = "operators"
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=False)

    customer = relationship("Customer", back_populates="operators")


class Equipment(Base):
    __tablename__ = "equipment"
    id = Column(String, primary_key=True)            # "EQX1001"
    type = Column(String, nullable=False)             # Excavator | Bulldozer | Crane | Grader
    spec_tonnes = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="AVAILABLE")   # the 6 states
    current_site_id = Column(String, ForeignKey("sites.id"), nullable=True)  # NULL = unaccounted signal
    day_rate_inr = Column(Integer, nullable=False)
    total_engine_hours = Column(Float, nullable=False, default=0.0)   # lifetime
    last_service_hours = Column(Float, nullable=False, default=0.0)   # lifetime hours at last service
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    last_source_confirm_at = Column(DateTime, nullable=True)   # any automated source
    last_human_confirm_at = Column(DateTime, nullable=True)    # check-in/out or manual entry only
    sources_seen_24h = Column(Integer, nullable=False, default=0)   # 0-3, for trust
    created_at = Column(DateTime, nullable=False)


class Request(Base):
    __tablename__ = "requests"
    id = Column(Integer, primary_key=True, autoincrement=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False)
    equipment_type = Column(String, nullable=False)
    min_spec_tonnes = Column(Float, nullable=False)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    expected_hours_day = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="REQUESTED")
    # REQUESTED | ALLOCATED | DISPATCHED | FULFILLED | CANCELLED
    allocated_equipment_id = Column(String, ForeignKey("equipment.id"), nullable=True)
    validation_note = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False)


class Rental(Base):
    __tablename__ = "rentals"
    id = Column(Integer, primary_key=True, autoincrement=True)
    equipment_id = Column(String, ForeignKey("equipment.id"), nullable=False)
    site_id = Column(String, ForeignKey("sites.id"), nullable=True)   # NULL is the unaccounted signal (EQX1002/EQX1007)
    operator_id = Column(String, ForeignKey("operators.id"), nullable=True)
    request_id = Column(Integer, ForeignKey("requests.id"), nullable=True)
    check_in_at = Column(DateTime, nullable=True)          # RENTAL START -- hotel convention
    expected_return_at = Column(DateTime, nullable=True)
    check_out_at = Column(DateTime, nullable=True)         # RENTAL END, nullable
    day_rate_inr = Column(Integer, nullable=False)
    dispatched_at = Column(DateTime, nullable=True)
    expected_arrival_by = Column(DateTime, nullable=True)  # transit window


class Intent(Base):
    __tablename__ = "intents"
    id = Column(Integer, primary_key=True, autoincrement=True)
    rental_id = Column(Integer, ForeignKey("rentals.id"), nullable=False)
    job_type = Column(String, nullable=False)   # EXCAVATION|LOADING|GRADING|HAULING|STANDBY
    expected_hours_day = Column(Float, nullable=False)
    expected_days = Column(Integer, nullable=False)


class UsageLog(Base):
    __tablename__ = "usage_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    equipment_id = Column(String, ForeignKey("equipment.id"), nullable=False)
    rental_id = Column(Integer, ForeignKey("rentals.id"), nullable=True)
    date = Column(DateTime, nullable=False)
    engine_hours = Column(Float, nullable=False, default=0.0)
    idle_hours = Column(Float, nullable=False, default=0.0)
    fuel_liters = Column(Float, nullable=False, default=0.0)
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)


class ConditionLog(Base):
    __tablename__ = "condition_logs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    rental_id = Column(Integer, ForeignKey("rentals.id"), nullable=False)
    phase = Column(String, nullable=False)   # CHECKIN | CHECKOUT
    notes = Column(Text, nullable=True)
    photo_b64 = Column(Text, nullable=True)  # Addendum Deferred Feature
    created_at = Column(DateTime, nullable=False)


class Flag(Base):
    __tablename__ = "flags"
    id = Column(Integer, primary_key=True, autoincrement=True)
    equipment_id = Column(String, ForeignKey("equipment.id"), nullable=False)
    rental_id = Column(Integer, ForeignKey("rentals.id"), nullable=True)
    flag_type = Column(String, nullable=False)
    diagnosis = Column(Text, nullable=False)
    action = Column(Text, nullable=False)
    severity = Column(String, nullable=False)   # CRITICAL | HIGH | MEDIUM | LOW
    exposure_inr = Column(Integer, nullable=False, default=0)
    evidence = Column(JSON, nullable=True)
    audience = Column(String, nullable=False, default="BOTH")   # DEALER | SITE_MANAGER | BOTH
    status = Column(String, nullable=False, default="OPEN")     # OPEN | DISMISSED | RESOLVED
    dismissed_reason = Column(String, nullable=True)   # EXPECTED | HANDLED | INCORRECT
    created_at = Column(DateTime, nullable=False)


class Forecast(Base):
    __tablename__ = "forecasts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    site_id = Column(String, ForeignKey("sites.id"), nullable=False)
    equipment_type = Column(String, nullable=False)
    week_start = Column(DateTime, nullable=False)
    predicted_units = Column(Float, nullable=False)
    actual_units = Column(Float, nullable=True)
    error = Column(Float, nullable=True)
    corrected_units = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=False)


class Event(Base):
    """Append-only. NEVER update or delete -- enforced at the DB layer, see db.enforce_append_only()."""
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_type = Column(String, nullable=False)
    entity_id = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    payload = Column(JSON, nullable=True)
    actor_role = Column(String, nullable=False)   # DEALER | SITE_MANAGER | SYSTEM
    actor_id = Column(Integer, nullable=True)       # Addendum B S1.6 -- actor attribution
    created_at = Column(DateTime, nullable=False)


class User(Base):
    """Addendum B S1.2 -- signed session auth, not JWT."""
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)          # DEALER | SITE_MANAGER
    customer_id = Column(String, ForeignKey("customers.id"), nullable=True)   # NULL for dealer
    dealer_id = Column(String, nullable=True)       # NULL for site manager (single dealer in this build)
    site_ids = Column(JSON, nullable=False, default=list)   # site managers only
    failed_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
