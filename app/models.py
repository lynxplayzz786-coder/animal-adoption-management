"""Normalized SQLAlchemy database models for PawsHome."""
from __future__ import annotations

from datetime import date, datetime, timezone
from flask_login import UserMixin
from sqlalchemy import UniqueConstraint, func
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


def utcnow() -> datetime:
    """Return timezone-naive UTC datetime for portable SQLite/MySQL storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    """Shelter administrator, staff caretaker, or public pet adopter."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=False)
    city = db.Column(db.String(80), nullable=False, default="Khanna")
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="adopter", index=True)
    is_active_flag = db.Column("is_active", db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    adoption_requests = db.relationship(
        "AdoptionRequest",
        foreign_keys="AdoptionRequest.user_id",
        back_populates="adopter",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )
    reviewed_requests = db.relationship(
        "AdoptionRequest",
        foreign_keys="AdoptionRequest.reviewed_by_id",
        back_populates="reviewer",
        lazy="dynamic",
    )
    favorites = db.relationship(
        "Favorite",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )

    @property
    def is_active(self) -> bool:
        """Override UserMixin.is_active so deactivated users cannot stay logged in."""
        return bool(self.is_active_flag)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_staff_or_admin(self) -> bool:
        return self.role in {"admin", "staff"}

    @property
    def role_label(self) -> str:
        return {
            "admin": "Shelter Admin",
            "staff": "Shelter Caretaker",
            "adopter": "Pet Adopter",
        }.get(self.role, self.role.title())

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(
            raw_password, method="pbkdf2:sha256", salt_length=16
        )

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    @classmethod
    def find_by_email(cls, email: str) -> User | None:
        normalized = (email or "").strip().lower()
        if not normalized:
            return None
        return cls.query.filter(func.lower(cls.email) == normalized).first()

    def __repr__(self) -> str:
        return f"<User {self.email} ({self.role})>"


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class Animal(db.Model):
    """Rescued shelter animal profile."""

    __tablename__ = "animals"

    id = db.Column(db.Integer, primary_key=True)
    pet_code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False, index=True)
    species = db.Column(db.String(40), nullable=False, index=True)
    breed = db.Column(db.String(100), nullable=False, index=True)
    age_months = db.Column(db.Integer, nullable=False, default=12)
    age_group = db.Column(db.String(20), nullable=False, index=True)
    gender = db.Column(db.String(20), nullable=False, index=True)
    size = db.Column(db.String(20), nullable=False, index=True)
    color = db.Column(db.String(60), nullable=False)
    health_condition = db.Column(db.String(140), nullable=False, default="Healthy & Active")
    vaccination_status = db.Column(
        db.String(40), nullable=False, default="Fully Vaccinated", index=True
    )
    is_neutered = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.String(30), nullable=False, default="Available", index=True)
    shelter_branch = db.Column(
        db.String(100), nullable=False, default="Khanna Main Shelter"
    )
    description = db.Column(db.Text, nullable=False)
    photo_path = db.Column(db.String(255), nullable=False, default="img/pets/default_pet.png")
    intake_date = db.Column(db.Date, nullable=False, default=date.today)
    adopted_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    vaccinations = db.relationship(
        "VaccinationRecord",
        back_populates="animal",
        cascade="all, delete-orphan",
        order_by="VaccinationRecord.date_given.desc()",
    )
    adoption_requests = db.relationship(
        "AdoptionRequest",
        back_populates="animal",
        cascade="all, delete-orphan",
        order_by="AdoptionRequest.created_at.desc()",
    )
    favorites = db.relationship(
        "Favorite",
        back_populates="animal",
        cascade="all, delete-orphan",
        lazy="dynamic",
    )

    @property
    def age_display(self) -> str:
        months = max(0, int(self.age_months or 0))
        if months < 12:
            unit = "month" if months == 1 else "months"
            return f"{months} {unit}"
        years, rem = divmod(months, 12)
        yr_unit = "yr" if years == 1 else "yrs"
        if rem == 0:
            return f"{years} {yr_unit}"
        mo_unit = "mo" if rem == 1 else "mos"
        return f"{years} {yr_unit} {rem} {mo_unit}"

    @property
    def is_adoptable(self) -> bool:
        return self.status in {"Available", "Pending Visit"}

    @property
    def active_applicant_count(self) -> int:
        return sum(
            1 for r in self.adoption_requests if r.status in {"Pending", "Approved"}
        )

    @property
    def has_blocking_requests(self) -> bool:
        return self.active_applicant_count > 0

    def __repr__(self) -> str:
        return f"<Animal {self.pet_code} {self.name} ({self.species})>"


class VaccinationRecord(db.Model):
    """Individual immunization log linked to a shelter animal."""

    __tablename__ = "vaccination_records"

    id = db.Column(db.Integer, primary_key=True)
    animal_id = db.Column(
        db.Integer, db.ForeignKey("animals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vaccine_name = db.Column(db.String(120), nullable=False)
    date_given = db.Column(db.Date, nullable=False)
    next_due_date = db.Column(db.Date, nullable=True)
    veterinarian = db.Column(db.String(100), nullable=False, default="Dr. Harpreet Gill")
    vet_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    animal = db.relationship("Animal", back_populates="vaccinations")

    def __repr__(self) -> str:
        return f"<VaccinationRecord {self.vaccine_name} for animal_id={self.animal_id}>"


class Favorite(db.Model):
    """Adopter's saved/shortlisted pets."""

    __tablename__ = "favorites"
    __table_args__ = (
        UniqueConstraint("user_id", "animal_id", name="uq_favorite_user_animal"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    animal_id = db.Column(
        db.Integer, db.ForeignKey("animals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="favorites")
    animal = db.relationship("Animal", back_populates="favorites")


class AdoptionRequest(db.Model):
    """Structured adoption application, screening, visit scheduling & outcome."""

    __tablename__ = "adoption_requests"

    id = db.Column(db.Integer, primary_key=True)
    request_ref = db.Column(db.String(30), unique=True, nullable=False, index=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    animal_id = db.Column(
        db.Integer, db.ForeignKey("animals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    residence_type = db.Column(db.String(50), nullable=False)
    has_yard = db.Column(db.Boolean, nullable=False, default=False)
    has_other_pets = db.Column(db.Boolean, nullable=False, default=False)
    household_members = db.Column(db.Integer, nullable=False, default=1)
    reason = db.Column(db.Text, nullable=False)
    preferred_visit_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(25), nullable=False, default="Pending", index=True)
    admin_remarks = db.Column(db.Text, nullable=True)
    visit_slot = db.Column(db.String(80), nullable=True)
    reviewed_by_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    adopter = db.relationship(
        "User", foreign_keys=[user_id], back_populates="adoption_requests"
    )
    reviewer = db.relationship(
        "User", foreign_keys=[reviewed_by_id], back_populates="reviewed_requests"
    )
    animal = db.relationship("Animal", back_populates="adoption_requests")

    @property
    def step_index(self) -> int:
        """Map application status to 4-step UI progress indicator."""
        return {
            "Pending": 1,
            "Approved": 3,
            "Adopted": 4,
            "Rejected": 2,
            "Cancelled": 1,
        }.get(self.status, 1)

    def __repr__(self) -> str:
        return f"<AdoptionRequest {self.request_ref} ({self.status})>"
