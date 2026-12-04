"""WTForms definitions with strict validation and CSRF protection."""
from __future__ import annotations

from datetime import date
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DateField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)


class RegistrationForm(FlaskForm):
    """Public adopter sign-up form."""

    full_name = StringField(
        "Full Name", validators=[DataRequired(), Length(min=2, max=120)]
    )
    email = StringField(
        "Email Address",
        validators=[
            DataRequired(),
            Length(max=160),
            # Lightweight email format check without requiring external DNS resolver
        ],
    )
    phone = StringField(
        "Mobile / Phone Number",
        validators=[DataRequired(), Length(min=7, max=25)],
    )
    city = StringField(
        "City / Town", validators=[DataRequired(), Length(min=2, max=80)]
    )
    password = PasswordField(
        "Password", validators=[DataRequired(), Length(min=8, max=128)]
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    submit = SubmitField("Create Adopter Account")

    def validate_email(self, field) -> None:
        val = (field.data or "").strip()
        if "@" not in val or "." not in val.split("@")[-1]:
            raise ValidationError("Please enter a valid email address.")


class LoginForm(FlaskForm):
    """Shared login form for adopters, staff, and administrators."""

    email = StringField("Email Address", validators=[DataRequired(), Length(max=160)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me signed in")
    submit = SubmitField("Sign In")


class ProfileForm(FlaskForm):
    """User contact information update form."""

    full_name = StringField(
        "Full Name", validators=[DataRequired(), Length(min=2, max=120)]
    )
    phone = StringField(
        "Phone Number", validators=[DataRequired(), Length(min=7, max=25)]
    )
    city = StringField(
        "City / Town", validators=[DataRequired(), Length(min=2, max=80)]
    )
    submit = SubmitField("Save Profile")


class ChangePasswordForm(FlaskForm):
    """Authenticated password update form."""

    current_password = PasswordField(
        "Current Password", validators=[DataRequired()]
    )
    new_password = PasswordField(
        "New Password", validators=[DataRequired(), Length(min=8, max=128)]
    )
    confirm_password = PasswordField(
        "Confirm New Password",
        validators=[
            DataRequired(),
            EqualTo("new_password", message="New passwords must match."),
        ],
    )
    submit = SubmitField("Update Password")


class AdoptionApplicationForm(FlaskForm):
    """Adopter home-suitability and shelter visit application."""

    residence_type = SelectField(
        "Residence Type",
        choices=[
            "Independent House",
            "Apartment",
            "Duplex / Villa",
            "Farmhouse",
        ],
        validators=[DataRequired()],
    )
    household_members = IntegerField(
        "Household Members",
        validators=[DataRequired(), NumberRange(min=1, max=20)],
        default=2,
    )
    has_yard = BooleanField("Fenced yard or dedicated safe outdoor play space")
    has_other_pets = BooleanField("Currently have other pets at home")
    preferred_visit_date = DateField(
        "Preferred Shelter Visit Date", validators=[DataRequired()]
    )
    reason = TextAreaField(
        "Why would you like to adopt this pet & how will you care for them?",
        validators=[DataRequired(), Length(min=15, max=1500)],
    )
    submit = SubmitField("Submit Adoption Application")

    def validate_preferred_visit_date(self, field) -> None:
        if field.data and field.data < date.today():
            raise ValidationError("Preferred visit date cannot be in the past.")


class AnimalForm(FlaskForm):
    """Shelter animal creation and update form."""

    name = StringField("Pet Name", validators=[DataRequired(), Length(min=1, max=80)])
    species = SelectField(
        "Species",
        choices=["Dog", "Cat", "Rabbit", "Bird", "Guinea Pig"],
        validators=[DataRequired()],
    )
    breed = StringField("Breed", validators=[DataRequired(), Length(min=2, max=100)])
    age_months = IntegerField(
        "Age (in Months)",
        validators=[DataRequired(), NumberRange(min=1, max=300)],
        default=12,
    )
    gender = SelectField(
        "Gender",
        choices=["Male", "Female"],
        validators=[DataRequired()],
    )
    size = SelectField(
        "Size",
        choices=["Small", "Medium", "Large"],
        validators=[DataRequired()],
    )
    color = StringField(
        "Coat / Plumage Color", validators=[DataRequired(), Length(min=2, max=60)]
    )
    health_condition = StringField(
        "Health Condition",
        validators=[DataRequired(), Length(min=2, max=140)],
        default="Healthy & Active",
    )
    vaccination_status = SelectField(
        "Vaccination Status",
        choices=[
            "Fully Vaccinated",
            "Partially Vaccinated",
            "Pending",
        ],
        validators=[DataRequired()],
    )
    is_neutered = BooleanField("Spayed / Neutered")
    status = SelectField(
        "Adoption Status",
        choices=[
            "Available",
            "Pending Visit",
            "Medical Care",
            "Adopted",
        ],
        validators=[DataRequired()],
    )
    shelter_branch = SelectField(
        "Shelter Branch",
        choices=[
            "Khanna Main Shelter",
            "Ludhiana Rescue Wing",
            "Jalandhar Care Center",
        ],
        validators=[DataRequired()],
    )
    intake_date = DateField("Intake Date", validators=[DataRequired()], default=date.today)
    description = TextAreaField(
        "Temperament & Rescue Story",
        validators=[DataRequired(), Length(min=15, max=2000)],
    )
    photo = FileField(
        "Upload Photo (Optional PNG/JPG/WEBP)",
        validators=[
            Optional(),
            FileAllowed(["png", "jpg", "jpeg", "webp"], "Images only (PNG, JPG, WEBP)."),
        ],
    )
    submit = SubmitField("Save Animal Profile")


class VaccinationForm(FlaskForm):
    """Veterinary vaccination log entry form."""

    vaccine_name = StringField(
        "Vaccine Name", validators=[DataRequired(), Length(min=2, max=120)]
    )
    date_given = DateField("Date Administered", validators=[DataRequired()], default=date.today)
    next_due_date = DateField("Next Due Date (Optional)", validators=[Optional()])
    veterinarian = StringField(
        "Veterinarian Name",
        validators=[DataRequired(), Length(min=2, max=100)],
        default="Dr. Harpreet Gill",
    )
    vet_notes = TextAreaField("Clinical Notes", validators=[Optional(), Length(max=800)])
    submit = SubmitField("Add Vaccination Record")

    def validate_next_due_date(self, field) -> None:
        if field.data and self.date_given.data and field.data < self.date_given.data:
            raise ValidationError("Next due date cannot precede administration date.")
