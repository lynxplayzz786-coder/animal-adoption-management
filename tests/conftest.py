"""Pytest fixtures and helpers for PawsHome test suite."""
from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

from app import create_app
from app.extensions import db
from app.models import Animal, User


@pytest.fixture()
def app():
    """Create isolated in-memory Flask app for each test."""
    test_app = create_app("testing")
    with test_app.app_context():
        db.create_all()
        yield test_app
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


def extract_csrf(html_bytes: bytes) -> str:
    text = html_bytes.decode("utf-8", errors="ignore")
    match = re.search(
        r'name=["\']csrf_token["\'][^>]*value=["\']([^"\']+)["\']', text
    )
    if not match:
        match = re.search(
            r'value=["\']([^"\']+)["\'][^>]*name=["\']csrf_token["\']', text
        )
    assert match, "CSRF token not found in HTML response"
    return match.group(1)


def make_user(
    email: str,
    password: str = "Password@123",
    role: str = "adopter",
    full_name: str = "Test User",
    active: bool = True,
) -> User:
    user = User(
        full_name=full_name,
        email=email.lower(),
        phone="+91-98765-11111",
        city="Khanna",
        role=role,
        is_active_flag=active,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def make_animal(
    pet_code: str = "PH-901",
    name: str = "Sheru",
    species: str = "Dog",
    breed: str = "Indian Pariah",
    age_months: int = 14,
    gender: str = "Male",
    size: str = "Medium",
    status: str = "Available",
    vaccination_status: str = "Fully Vaccinated",
) -> Animal:
    from app.utils import infer_age_group

    animal = Animal(
        pet_code=pet_code,
        name=name,
        species=species,
        breed=breed,
        age_months=age_months,
        age_group=infer_age_group(age_months),
        gender=gender,
        size=size,
        color="Fawn",
        health_condition="Healthy & Active",
        vaccination_status=vaccination_status,
        is_neutered=True,
        status=status,
        shelter_branch="Khanna Main Shelter",
        description="Friendly rescued companion ready for a loving family home.",
        photo_path="img/pets/default_dog.png",
        intake_date=date.today() - timedelta(days=10),
    )
    db.session.add(animal)
    db.session.commit()
    return animal


def login_via_client(client, email: str, password: str = "Password@123"):
    page = client.get("/auth/login")
    token = extract_csrf(page.data)
    return client.post(
        "/auth/login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=False,
    )
