"""Comprehensive pytest verification suite for all 8 PawsHome modules."""
from __future__ import annotations

from datetime import date, timedelta
import os

import pytest

from app import create_app
from app.cli import seed_shelter_dataset
from app.extensions import db
from app.models import AdoptionRequest, Animal, Favorite, User, VaccinationRecord
from tests.conftest import extract_csrf, login_via_client, make_animal, make_user


def test_health_endpoint_and_security_headers(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert payload["app"] == "PawsHome"
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"


def test_production_config_guards(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "short-weak-key")
    monkeypatch.setenv("SHOW_DEMO_LOGIN", "False")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")

    monkeypatch.setenv("SECRET_KEY", "x" * 40 + "-strong-prod-key-2026")
    monkeypatch.setenv("SHOW_DEMO_LOGIN", "True")
    demo_prod_app = create_app("production", {"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    assert demo_prod_app.config["SHOW_DEMO_LOGIN"] is True
    with demo_prod_app.app_context():
        db.engine.dispose()

    monkeypatch.setenv("SHOW_DEMO_LOGIN", "False")
    monkeypatch.setenv("DATABASE_URL", "")
    prod_app = create_app("production", {"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    assert prod_app.config["SHOW_DEMO_LOGIN"] is False
    assert prod_app.config["SESSION_COOKIE_SECURE"] is True
    with prod_app.app_context():
        db.engine.dispose()


def test_public_catalog_filters_and_pagination_preserve_params(app, client):
    with app.app_context():
        for i in range(12):
            make_animal(
                pet_code=f"PH-{500 + i}",
                name=f"Buddy{i}",
                species="Dog",
                breed="Indie",
                gender="Male" if i % 2 == 0 else "Female",
                size="Medium",
                status="Available",
            )
        make_animal(
            pet_code="PH-601",
            name="Whiskers",
            species="Cat",
            breed="Tabby",
            gender="Female",
            size="Small",
            status="Available",
        )

    # Page 1 filtered by species=Dog (12 dogs -> 9 on page 1, 3 on page 2)
    resp1 = client.get("/pets?species=Dog&size=Medium")
    assert resp1.status_code == 200
    html1 = resp1.data.decode("utf-8")
    assert "Buddy0" in html1
    assert "Whiskers" not in html1
    assert "species=Dog" in html1
    assert "size=Medium" in html1
    assert "page=2" in html1

    resp2 = client.get("/pets?page=2&species=Dog&size=Medium")
    assert resp2.status_code == 200
    html2 = resp2.data.decode("utf-8")
    assert "Buddy10" in html2
    assert "Whiskers" not in html2


def test_registration_case_insensitive_email_and_open_redirect_block(app, client):
    reg_page = client.get("/auth/register")
    assert reg_page.status_code == 200
    csrf_tok = extract_csrf(reg_page.data)

    r_ok = client.post(
        "/auth/register",
        data={
            "csrf_token": csrf_tok,
            "full_name": "Anjali Rani",
            "email": "Anjali.Test@Example.com",
            "phone": "+91-98111-22334",
            "city": "Khanna",
            "password": "StrongPass@2026",
            "confirm_password": "StrongPass@2026",
        },
        follow_redirects=False,
    )
    assert r_ok.status_code == 302

    # Duplicate email differing only by case must be rejected
    reg_page2 = client.get("/auth/register")
    csrf2 = extract_csrf(reg_page2.data)
    r_dup = client.post(
        "/auth/register",
        data={
            "csrf_token": csrf2,
            "full_name": "Duplicate User",
            "email": "anjali.test@example.com",
            "phone": "+91-98111-99999",
            "city": "Ludhiana",
            "password": "StrongPass@2026",
            "confirm_password": "StrongPass@2026",
        },
    )
    assert r_dup.status_code == 400
    assert b"already exists" in r_dup.data

    # Demo autofill must be hidden in Testing/Prod mode
    login_page = client.get("/auth/login?next=https://evil.example.com/steal")
    assert b"Local Demo Accounts" not in login_page.data
    login_csrf = extract_csrf(login_page.data)

    # Open redirect attempt falls back to adopter dashboard, NOT evil domain
    r_login = client.post(
        "/auth/login",
        data={
            "csrf_token": login_csrf,
            "email": "anjali.test@example.com",
            "password": "StrongPass@2026",
            "next": "https://evil.example.com/steal",
        },
        follow_redirects=False,
    )
    assert r_login.status_code == 302
    assert r_login.headers["Location"].endswith("/adopter/dashboard")


def test_deactivated_user_and_rbac_enforcement(app, client):
    with app.app_context():
        make_user("inactive@example.com", active=False)
        make_user("adopter@example.com", role="adopter", active=True)

    r_inactive = login_via_client(client, "inactive@example.com")
    assert r_inactive.status_code == 403

    r_ok = login_via_client(client, "adopter@example.com")
    assert r_ok.status_code == 302

    # Adopter cannot enter admin routes
    r_admin = client.get("/admin/dashboard")
    assert r_admin.status_code == 403

    r_404 = client.get("/non-existent-route-check")
    assert r_404.status_code == 404


def test_favorites_and_adoption_validations_and_cancel(app, client):
    with app.app_context():
        u1 = make_user("user1@example.com")
        u2 = make_user("user2@example.com")
        pet = make_animal(pet_code="PH-701", name="Milo", status="Available")
        adopted_pet = make_animal(pet_code="PH-702", name="Rex", status="Adopted")
        u1_id, u2_id, pet_id, adopted_id = u1.id, u2.id, pet.id, adopted_pet.id

    login_via_client(client, "user1@example.com")

    # Favorite toggle
    detail = client.get(f"/pets/{pet_id}")
    assert detail.status_code == 200
    tok = extract_csrf(detail.data)
    t1 = client.post(f"/adopter/favorites/{pet_id}/toggle", data={"csrf_token": tok}, follow_redirects=True)
    assert t1.status_code == 200
    with app.app_context():
        assert Favorite.query.filter_by(user_id=u1_id, animal_id=pet_id).count() == 1

    # Unavailable pet cannot be applied for, and Apply button is disabled
    adopted_detail = client.get(f"/pets/{adopted_id}")
    assert b"Unavailable" in adopted_detail.data
    r_unavail = client.get(f"/adopter/apply/{adopted_id}", follow_redirects=False)
    assert r_unavail.status_code == 302

    # Submit valid adoption application
    apply_page = client.get(f"/adopter/apply/{pet_id}")
    assert apply_page.status_code == 200
    apply_tok = extract_csrf(apply_page.data)
    visit_day = (date.today() + timedelta(days=3)).isoformat()
    r_sub = client.post(
        f"/adopter/apply/{pet_id}",
        data={
            "csrf_token": apply_tok,
            "residence_type": "Independent House",
            "household_members": "3",
            "has_yard": "y",
            "preferred_visit_date": visit_day,
            "reason": "We have a secure fenced yard and plenty of time for daily walks.",
        },
        follow_redirects=False,
    )
    assert r_sub.status_code == 302

    # Duplicate active request for the same pet is blocked
    r_dup = client.get(f"/adopter/apply/{pet_id}", follow_redirects=False)
    assert r_dup.status_code == 302
    assert r_dup.headers["Location"].endswith("/adopter/dashboard")

    with app.app_context():
        req_obj = AdoptionRequest.query.filter_by(user_id=u1_id, animal_id=pet_id).first()
        assert req_obj is not None
        req_id = req_obj.id

    # Another user cannot cancel user1's request (403)
    dash_p = client.get("/adopter/dashboard")
    logout_tok = extract_csrf(dash_p.data)
    client.post("/auth/logout", data={"csrf_token": logout_tok})
    login_via_client(client, "user2@example.com")
    d2 = client.get("/adopter/dashboard")
    tok2 = extract_csrf(d2.data)
    r_forbid = client.post(f"/adopter/requests/{req_id}/cancel", data={"csrf_token": tok2})
    assert r_forbid.status_code == 403

    # user1 cancels own pending request cleanly
    client.post("/auth/logout", data={"csrf_token": extract_csrf(client.get("/adopter/dashboard").data)})
    login_via_client(client, "user1@example.com")
    d1 = client.get("/adopter/dashboard")
    tok1 = extract_csrf(d1.data)
    r_cancel = client.post(f"/adopter/requests/{req_id}/cancel", data={"csrf_token": tok1}, follow_redirects=True)
    assert r_cancel.status_code == 200
    with app.app_context():
        refreshed = db.session.get(AdoptionRequest, req_id)
        assert refreshed.status == "Cancelled"


def test_admin_workflow_atomic_finalize_and_delete_guard(app, client):
    with app.app_context():
        admin = make_user("admin@test.org", role="admin", full_name="Admin")
        u1 = make_user("adopter1@test.org", full_name="Adopter One")
        u2 = make_user("adopter2@test.org", full_name="Adopter Two")
        pet = make_animal(pet_code="PH-801", name="Luna", species="Cat", status="Available")
        req1 = AdoptionRequest(
            request_ref="REQ-2026-9001",
            user_id=u1.id,
            animal_id=pet.id,
            residence_type="Apartment",
            has_yard=False,
            has_other_pets=False,
            household_members=2,
            reason="Loving indoor home ready for Luna.",
            preferred_visit_date=date.today() + timedelta(days=2),
            status="Pending",
        )
        req2 = AdoptionRequest(
            request_ref="REQ-2026-9002",
            user_id=u2.id,
            animal_id=pet.id,
            residence_type="Independent House",
            has_yard=True,
            has_other_pets=False,
            household_members=4,
            reason="Quiet home with sunny window sills.",
            preferred_visit_date=date.today() + timedelta(days=4),
            status="Pending",
        )
        db.session.add_all([req1, req2])
        db.session.commit()
        pet_id, req1_id, req2_id = pet.id, req1.id, req2.id

    login_via_client(client, "admin@test.org")
    queue_page = client.get("/admin/applications")
    assert queue_page.status_code == 200
    tok = extract_csrf(queue_page.data)

    # Guard: cannot delete animal while active Pending requests exist
    r_del_blocked = client.post(
        f"/admin/animals/{pet_id}/delete",
        data={"csrf_token": tok},
        follow_redirects=True,
    )
    assert b"Cannot delete Luna" in r_del_blocked.data
    with app.app_context():
        assert db.session.get(Animal, pet_id) is not None

    # Guard: Reject with blank remarks must fail
    r_bad_reject = client.post(
        f"/admin/applications/{req2_id}/reject",
        data={"csrf_token": tok, "admin_remarks": "   "},
        follow_redirects=True,
    )
    assert b"Rejection requires clear remarks" in r_bad_reject.data
    with app.app_context():
        assert db.session.get(AdoptionRequest, req2_id).status == "Pending"

    # Approve req1 -> sets pet to Pending Visit and assigns visit slot
    r_approve = client.post(
        f"/admin/applications/{req1_id}/approve",
        data={
            "csrf_token": tok,
            "visit_slot": "10:00 AM - 11:00 AM",
            "admin_remarks": "Welcome at Khanna branch.",
        },
        follow_redirects=True,
    )
    assert r_approve.status_code == 200
    with app.app_context():
        assert db.session.get(AdoptionRequest, req1_id).status == "Approved"
        assert db.session.get(Animal, pet_id).status == "Pending Visit"

    # Finalize req1 -> marks Adopted and atomically rejects competing req2
    r_fin = client.post(
        f"/admin/applications/{req1_id}/finalize",
        data={"csrf_token": tok},
        follow_redirects=True,
    )
    assert r_fin.status_code == 200
    with app.app_context():
        r1 = db.session.get(AdoptionRequest, req1_id)
        r2 = db.session.get(AdoptionRequest, req2_id)
        p = db.session.get(Animal, pet_id)
        assert r1.status == "Adopted"
        assert p.status == "Adopted"
        assert p.adopted_at is not None
        assert r2.status == "Rejected"
        assert "another adopter" in (r2.admin_remarks or "").lower()

    # Now no Pending/Approved requests remain -> pet without active requests can be deleted if needed
    spare = None
    with app.app_context():
        spare = make_animal(pet_code="PH-802", name="SparePet", status="Available")
        spare_id = spare.id
    r_del_ok = client.post(
        f"/admin/animals/{spare_id}/delete",
        data={"csrf_token": tok},
        follow_redirects=True,
    )
    assert r_del_ok.status_code == 200
    with app.app_context():
        assert db.session.get(Animal, spare_id) is None


def test_vaccination_crud_and_csv_formula_injection_defense(app, client):
    with app.app_context():
        make_user("admin@csv.org", role="admin")
        u = make_user("evil@csv.org", full_name="=CMD('calc')")
        pet = make_animal(pet_code="PH-850", name="@SUM(1+1)")
        req = AdoptionRequest(
            request_ref="REQ-2026-8888",
            user_id=u.id,
            animal_id=pet.id,
            residence_type="Apartment",
            household_members=1,
            reason="+1+1 payload test",
            preferred_visit_date=date.today() + timedelta(days=1),
            status="Rejected",
            admin_remarks="-2+3 injection check",
        )
        db.session.add(req)
        db.session.commit()
        pet_id = pet.id

    login_via_client(client, "admin@csv.org")
    vac_page = client.get(f"/admin/animals/{pet_id}/vaccinations")
    assert vac_page.status_code == 200
    tok = extract_csrf(vac_page.data)

    r_vac = client.post(
        f"/admin/animals/{pet_id}/vaccinations",
        data={
            "csrf_token": tok,
            "vaccine_name": "Anti-Rabies Booster",
            "date_given": date.today().isoformat(),
            "next_due_date": (date.today() + timedelta(days=365)).isoformat(),
            "veterinarian": "Dr. Harpreet Gill",
            "vet_notes": "All clear",
            "update_vaccination_status": "Fully Vaccinated",
        },
        follow_redirects=True,
    )
    assert r_vac.status_code == 200
    assert b"Anti-Rabies Booster" in r_vac.data

    # Verify vaccination shows on public pet detail
    pub = client.get(f"/pets/{pet_id}")
    assert b"Anti-Rabies Booster" in pub.data

    # Verify CSV exports neutralize formula prefixes
    csv_animals = client.get("/admin/export/animals.csv")
    assert csv_animals.status_code == 200
    assert b"'@SUM(1+1)" in csv_animals.data

    csv_adoptions = client.get("/admin/export/adoptions.csv")
    assert csv_adoptions.status_code == 200
    assert b"'=CMD('calc')" in csv_adoptions.data
    assert b"'-2+3 injection check" in csv_adoptions.data


def test_seed_command_idempotency(app):
    with app.app_context():
        summary = seed_shelter_dataset(reset=True)
        assert summary["users"] == 8
        assert summary["animals"] == 24
        assert summary["requests"] == 25
        assert summary["vaccinations"] >= 24

        # Second call without --reset skips safely
        second = seed_shelter_dataset(reset=False)
        assert second.get("skipped") == 1
        assert Animal.query.count() == 24
        assert User.query.count() == 8


def test_admin_dashboard_charts_user_toggle_and_animal_crud(app, client):
    with app.app_context():
        seed_shelter_dataset(reset=True)
        admin_user = User.find_by_email("admin@pawshome.org")
        staff_user = User.find_by_email("staff@pawshome.org")
        adopter_user = User.find_by_email("aarav.mehta@example.com")
        admin_id, adopter_id = admin_user.id, adopter_user.id

    # Public home & stories work anonymously
    assert client.get("/").status_code == 200
    stories_resp = client.get("/stories")
    assert stories_resp.status_code == 200
    assert b"Simba" in stories_resp.data

    # Staff cannot toggle user active status (admin-only route -> 403)
    login_via_client(client, "staff@pawshome.org", "Staff@2026!")
    staff_users = client.get("/admin/users")
    assert staff_users.status_code == 200
    tok = extract_csrf(staff_users.data)
    assert client.post(f"/admin/users/{adopter_id}/toggle-active", data={"csrf_token": tok}).status_code == 403
    client.post("/auth/logout", data={"csrf_token": tok})

    # Admin accesses dashboard charts, creates/edits animal, and toggles user
    login_via_client(client, "admin@pawshome.org", "Admin@2026!")
    dash = client.get("/admin/dashboard")
    assert dash.status_code == 200
    dash_html = dash.data.decode("utf-8")
    assert "speciesChart" in dash_html
    assert "monthlyChart" in dash_html
    assert "outcomesChart" in dash_html

    # Create a new animal
    new_page = client.get("/admin/animals/new")
    assert new_page.status_code == 200
    new_tok = extract_csrf(new_page.data)
    r_new = client.post(
        "/admin/animals/new",
        data={
            "csrf_token": new_tok,
            "name": "GingerPuff",
            "species": "Dog",
            "breed": "Pomeranian",
            "age_months": "5",
            "gender": "Male",
            "size": "Small",
            "color": "Cream",
            "health_condition": "Healthy Puppy",
            "vaccination_status": "Partially Vaccinated",
            "status": "Available",
            "shelter_branch": "Khanna Main Shelter",
            "intake_date": date.today().isoformat(),
            "description": "Playful cream Pomeranian pup rescued safely and thriving.",
        },
        follow_redirects=True,
    )
    assert r_new.status_code == 200
    assert b"GingerPuff" in r_new.data
    with app.app_context():
        created_pet = Animal.query.filter_by(name="GingerPuff").first()
        assert created_pet is not None
        assert created_pet.age_group == "Baby"
        assert created_pet.pet_code == "PH-025"
        created_id = created_pet.id

    # Edit created animal -> change age to 30 months -> Young -> Adult
    edit_page = client.get(f"/admin/animals/{created_id}/edit")
    edit_tok = extract_csrf(edit_page.data)
    client.post(
        f"/admin/animals/{created_id}/edit",
        data={
            "csrf_token": edit_tok,
            "name": "Biscuit",
            "species": "Dog",
            "breed": "Pomeranian",
            "age_months": "30",
            "gender": "Male",
            "size": "Small",
            "color": "Cream",
            "health_condition": "Healthy Adult",
            "vaccination_status": "Fully Vaccinated",
            "is_neutered": "y",
            "status": "Available",
            "shelter_branch": "Khanna Main Shelter",
            "intake_date": date.today().isoformat(),
            "description": "Playful cream Pomeranian grown into a gentle adult.",
        },
        follow_redirects=True,
    )
    with app.app_context():
        assert db.session.get(Animal, created_id).age_group == "Adult"

    # Admin self-deactivation blocked; toggling adopter succeeds
    users_page = client.get("/admin/users")
    u_tok = extract_csrf(users_page.data)
    r_self = client.post(
        f"/admin/users/{admin_id}/toggle-active",
        data={"csrf_token": u_tok},
        follow_redirects=True,
    )
    assert b"cannot deactivate your own" in r_self.data

    client.post(
        f"/admin/users/{adopter_id}/toggle-active",
        data={"csrf_token": u_tok},
        follow_redirects=True,
    )
    with app.app_context():
        assert db.session.get(User, adopter_id).is_active is False


def test_profile_update_and_password_change(app, client):
    with app.app_context():
        make_user("profile@test.org", password="OldPassword1", full_name="Old Name")

    login_via_client(client, "profile@test.org", "OldPassword1")
    prof = client.get("/auth/profile")
    assert prof.status_code == 200
    tok = extract_csrf(prof.data)

    r_upd = client.post(
        "/auth/profile",
        data={
            "form_action": "update_profile",
            "profile-csrf_token": tok,
            "profile-full_name": "Updated Name",
            "profile-phone": "+91-99999-88888",
            "profile-city": "Patiala",
        },
        follow_redirects=True,
    )
    assert r_upd.status_code == 200
    assert b"Updated Name" in r_upd.data

    r_pwd = client.post(
        "/auth/profile",
        data={
            "form_action": "change_password",
            "pwd-csrf_token": tok,
            "pwd-current_password": "OldPassword1",
            "pwd-new_password": "NewPassword@2026",
            "pwd-confirm_password": "NewPassword@2026",
        },
        follow_redirects=True,
    )
    assert r_pwd.status_code == 200
    assert b"password has been updated" in r_pwd.data


def test_render_proxy_fix_and_database_url_normalization(monkeypatch):
    from werkzeug.middleware.proxy_fix import ProxyFix
    from config import _normalize_database_url

    assert (
        _normalize_database_url("postgres://u:p@dpg-1.oregon-postgres.render.com/pawshome")
        == "postgresql+psycopg://u:p@dpg-1.oregon-postgres.render.com/pawshome"
    )
    assert (
        _normalize_database_url("postgresql://u:p@host:5432/pawshome")
        == "postgresql+psycopg://u:p@host:5432/pawshome"
    )
    assert (
        _normalize_database_url("mysql://u:p@db.example.com:3306/pawshome")
        == "mysql+pymysql://u:p@db.example.com:3306/pawshome"
    )
    assert _normalize_database_url("").startswith("sqlite:///")

    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "r" * 40 + "-render-prod-secret-2026")
    monkeypatch.setenv("SHOW_DEMO_LOGIN", "False")
    prod_app = create_app("production", {"SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    assert isinstance(prod_app.wsgi_app, ProxyFix)

    with prod_app.test_client() as prod_client:
        resp = prod_client.get(
            "/health",
            headers={
                "X-Forwarded-Proto": "https",
                "X-Forwarded-Host": "pawshome-adoption-portal.onrender.com",
            },
        )
        assert resp.status_code == 200
        assert "Strict-Transport-Security" in resp.headers

    with prod_app.app_context():
        db.engine.dispose()


