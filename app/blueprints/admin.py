"""Shelter Admin & Staff blueprint: Analytics, Animal CRUD, Vaccinations, Review Queue, Users & CSV Exports."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone

from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import func

from app.extensions import db
from app.forms import AnimalForm, VaccinationForm
from app.models import AdoptionRequest, Animal, User, VaccinationRecord, utcnow
from app.utils import (
    admin_only_required,
    admin_or_staff_required,
    generate_next_pet_code,
    infer_age_group,
    safe_csv_cell,
    save_pet_photo,
)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

_SPECIES_DEFAULT_PHOTO = {
    "Dog": "img/pets/default_dog.png",
    "Cat": "img/pets/default_cat.png",
    "Rabbit": "img/pets/default_rabbit.png",
    "Bird": "img/pets/default_bird.png",
    "Guinea Pig": "img/pets/default_guinea_pig.png",
}


def _last_six_calendar_months(ref_date: date | None = None) -> list[tuple[int, int, str]]:
    """Return exact last 6 calendar months [(year, month, label)] in chronological order."""
    today = ref_date or datetime.now(timezone.utc).date()
    months: list[tuple[int, int, str]] = []
    year, month = today.year, today.month
    for offset in range(5, -1, -1):
        m = month - offset
        y = year
        while m <= 0:
            m += 12
            y -= 1
        label = date(y, m, 1).strftime("%b %Y")
        months.append((y, m, label))
    return months


@admin_bp.route("/dashboard")
@login_required
@admin_or_staff_required
def dashboard():
    """Management overview with KPIs, 3 Chart.js datasets, and priority queues."""
    kpis = {
        "total_animals": Animal.query.count(),
        "available_animals": Animal.query.filter_by(status="Available").count(),
        "pending_requests": AdoptionRequest.query.filter_by(status="Pending").count(),
        "scheduled_visits": AdoptionRequest.query.filter_by(status="Approved").count(),
        "total_adopted": Animal.query.filter_by(status="Adopted").count(),
        "total_adopters": User.query.filter_by(role="adopter").count(),
    }

    # Chart 1: Pets by Species
    species_rows = (
        db.session.query(Animal.species, func.count(Animal.id))
        .group_by(Animal.species)
        .all()
    )
    species_map = dict(species_rows)
    species_labels = current_app.config["SPECIES_CHOICES"]
    species_counts = [species_map.get(sp, 0) for sp in species_labels]

    # Chart 2: Monthly Adoptions over exact last 6 calendar months
    six_months = _last_six_calendar_months()
    month_buckets = {(y, m): 0 for y, m, _ in six_months}
    adopted_reqs = AdoptionRequest.query.filter_by(status="Adopted").all()
    for req in adopted_reqs:
        dt = req.reviewed_at or req.created_at
        if dt:
            key = (dt.year, dt.month)
            if key in month_buckets:
                month_buckets[key] += 1
    monthly_labels = [label for _, _, label in six_months]
    monthly_counts = [month_buckets[(y, m)] for y, m, _ in six_months]

    # Chart 3: Application Outcomes Breakdown
    outcome_statuses = ["Pending", "Approved", "Adopted", "Rejected", "Cancelled"]
    outcome_rows = (
        db.session.query(AdoptionRequest.status, func.count(AdoptionRequest.id))
        .group_by(AdoptionRequest.status)
        .all()
    )
    outcome_map = dict(outcome_rows)
    outcome_counts = [outcome_map.get(st, 0) for st in outcome_statuses]

    recent_pending = (
        AdoptionRequest.query.filter(
            AdoptionRequest.status.in_(["Pending", "Approved"])
        )
        .order_by(AdoptionRequest.created_at.desc())
        .limit(8)
        .all()
    )

    chart_payload = {
        "species": {"labels": species_labels, "data": species_counts},
        "monthly": {"labels": monthly_labels, "data": monthly_counts},
        "outcomes": {"labels": outcome_statuses, "data": outcome_counts},
    }

    return render_template(
        "admin/dashboard.html",
        kpis=kpis,
        chart_payload=chart_payload,
        recent_pending=recent_pending,
    )


@admin_bp.route("/animals")
@login_required
@admin_or_staff_required
def animals():
    """Inventory listing of all shelter animals with search & status filter."""
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()
    species_filter = request.args.get("species", "").strip()

    query = Animal.query
    if q:
        like_pat = f"%{q}%"
        query = query.filter(
            db.or_(
                Animal.name.ilike(like_pat),
                Animal.pet_code.ilike(like_pat),
                Animal.breed.ilike(like_pat),
            )
        )
    if status_filter:
        query = query.filter(Animal.status == status_filter)
    if species_filter:
        query = query.filter(Animal.species == species_filter)

    animal_list = query.order_by(Animal.id.desc()).all()
    return render_template(
        "admin/animals.html",
        animals=animal_list,
        q=q,
        status_filter=status_filter,
        species_filter=species_filter,
    )


@admin_bp.route("/animals/new", methods=["GET", "POST"])
@login_required
@admin_or_staff_required
def animal_create():
    """Add a new rescued animal profile."""
    form = AnimalForm()
    if form.validate_on_submit():
        photo_rel = _SPECIES_DEFAULT_PHOTO.get(
            form.species.data, "img/pets/default_dog.png"
        )
        if form.photo.data and form.photo.data.filename:
            try:
                saved = save_pet_photo(form.photo.data)
                if saved:
                    photo_rel = saved
            except ValueError as err:
                flash(str(err), "danger")
                return render_template("admin/animal_form.html", form=form, animal=None)

        animal = Animal(
            pet_code=generate_next_pet_code(),
            name=form.name.data.strip(),
            species=form.species.data,
            breed=form.breed.data.strip(),
            age_months=form.age_months.data,
            age_group=infer_age_group(form.age_months.data),
            gender=form.gender.data,
            size=form.size.data,
            color=form.color.data.strip(),
            health_condition=form.health_condition.data.strip(),
            vaccination_status=form.vaccination_status.data,
            is_neutered=bool(form.is_neutered.data),
            status=form.status.data,
            shelter_branch=form.shelter_branch.data,
            intake_date=form.intake_date.data,
            description=form.description.data.strip(),
            photo_path=photo_rel,
            adopted_at=utcnow() if form.status.data == "Adopted" else None,
        )
        db.session.add(animal)
        db.session.commit()
        flash(f"Added {animal.name} ({animal.pet_code}) to shelter records.", "success")
        return redirect(url_for("admin.animals"))

    return render_template("admin/animal_form.html", form=form, animal=None)


@admin_bp.route("/animals/<int:animal_id>/edit", methods=["GET", "POST"])
@login_required
@admin_or_staff_required
def animal_edit(animal_id: int):
    """Edit an existing animal's medical, status, or profile details."""
    animal = db.get_or_404(Animal, animal_id)
    form = AnimalForm(obj=animal)

    if form.validate_on_submit():
        if form.photo.data and form.photo.data.filename:
            try:
                saved = save_pet_photo(form.photo.data)
                if saved:
                    animal.photo_path = saved
            except ValueError as err:
                flash(str(err), "danger")
                return render_template("admin/animal_form.html", form=form, animal=animal)

        animal.name = form.name.data.strip()
        animal.species = form.species.data
        animal.breed = form.breed.data.strip()
        animal.age_months = form.age_months.data
        animal.age_group = infer_age_group(form.age_months.data)
        animal.gender = form.gender.data
        animal.size = form.size.data
        animal.color = form.color.data.strip()
        animal.health_condition = form.health_condition.data.strip()
        animal.vaccination_status = form.vaccination_status.data
        animal.is_neutered = bool(form.is_neutered.data)
        animal.status = form.status.data
        animal.shelter_branch = form.shelter_branch.data
        animal.intake_date = form.intake_date.data
        animal.description = form.description.data.strip()
        if animal.status == "Adopted" and animal.adopted_at is None:
            animal.adopted_at = utcnow()
        elif animal.status != "Adopted":
            animal.adopted_at = None

        db.session.commit()
        flash(f"Updated profile for {animal.name} ({animal.pet_code}).", "success")
        return redirect(url_for("admin.animals"))

    return render_template("admin/animal_form.html", form=form, animal=animal)


@admin_bp.route("/animals/<int:animal_id>/delete", methods=["POST"])
@login_required
@admin_or_staff_required
def animal_delete(animal_id: int):
    """Delete an animal only when no active Pending/Approved adoption requests exist."""
    animal = db.get_or_404(Animal, animal_id)

    active_reqs = AdoptionRequest.query.filter(
        AdoptionRequest.animal_id == animal.id,
        AdoptionRequest.status.in_(["Pending", "Approved"]),
    ).count()

    if active_reqs > 0:
        flash(
            f"Cannot delete {animal.name} ({animal.pet_code}) while {active_reqs} active Pending/Approved adoption request(s) exist.",
            "danger",
        )
        return redirect(url_for("admin.animals"))

    name_label = f"{animal.name} ({animal.pet_code})"
    db.session.delete(animal)
    db.session.commit()
    flash(f"Removed {name_label} from shelter records.", "info")
    return redirect(url_for("admin.animals"))


@admin_bp.route("/animals/<int:animal_id>/vaccinations", methods=["GET", "POST"])
@login_required
@admin_or_staff_required
def animal_vaccinations(animal_id: int):
    """View and log veterinary vaccination records for a specific animal."""
    animal = db.get_or_404(Animal, animal_id)
    form = VaccinationForm()

    if form.validate_on_submit():
        record = VaccinationRecord(
            animal_id=animal.id,
            vaccine_name=form.vaccine_name.data.strip(),
            date_given=form.date_given.data,
            next_due_date=form.next_due_date.data,
            veterinarian=form.veterinarian.data.strip(),
            vet_notes=(form.vet_notes.data or "").strip() or None,
        )
        db.session.add(record)

        # Optional status shortcut checkbox/select from form
        new_vac_status = request.form.get("update_vaccination_status", "").strip()
        if new_vac_status in current_app.config["VACCINATION_STATUSES"]:
            animal.vaccination_status = new_vac_status
        elif animal.vaccination_status == "Pending":
            animal.vaccination_status = "Partially Vaccinated"

        db.session.commit()
        flash(
            f"Logged {record.vaccine_name} vaccination for {animal.name}.",
            "success",
        )
        return redirect(url_for("admin.animal_vaccinations", animal_id=animal.id))

    return render_template(
        "admin/vaccinations.html",
        animal=animal,
        form=form,
        records=animal.vaccinations,
    )


@admin_bp.route("/vaccinations/<int:vac_id>/delete", methods=["POST"])
@login_required
@admin_or_staff_required
def vaccination_delete(vac_id: int):
    """Remove an erroneous vaccination entry."""
    rec = db.get_or_404(VaccinationRecord, vac_id)
    animal_id = rec.animal_id
    vac_name = rec.vaccine_name
    db.session.delete(rec)
    db.session.commit()
    flash(f"Deleted vaccination record '{vac_name}'.", "info")
    return redirect(url_for("admin.animal_vaccinations", animal_id=animal_id))


@admin_bp.route("/applications")
@login_required
@admin_or_staff_required
def applications():
    """Adoption screening & approval queue with status tabs."""
    status_tab = request.args.get("status", "All").strip()
    valid_tabs = ["All", "Pending", "Approved", "Adopted", "Rejected", "Cancelled"]
    if status_tab not in valid_tabs:
        status_tab = "All"

    query = AdoptionRequest.query
    if status_tab != "All":
        query = query.filter(AdoptionRequest.status == status_tab)

    req_list = query.order_by(AdoptionRequest.created_at.desc()).all()

    raw_counts = dict(
        db.session.query(AdoptionRequest.status, func.count(AdoptionRequest.id))
        .group_by(AdoptionRequest.status)
        .all()
    )
    tab_counts = {
        "All": sum(raw_counts.values()),
        "Pending": raw_counts.get("Pending", 0),
        "Approved": raw_counts.get("Approved", 0),
        "Adopted": raw_counts.get("Adopted", 0),
        "Rejected": raw_counts.get("Rejected", 0),
        "Cancelled": raw_counts.get("Cancelled", 0),
    }

    return render_template(
        "admin/applications.html",
        requests_list=req_list,
        status_tab=status_tab,
        tab_counts=tab_counts,
        visit_slots=current_app.config["VISIT_SLOTS"],
    )


@admin_bp.route("/applications/<int:req_id>/approve", methods=["POST"])
@login_required
@admin_or_staff_required
def approve_application(req_id: int):
    """Approve an application, assign a shelter visit slot, and mark pet Pending Visit."""
    adoption_req = db.get_or_404(AdoptionRequest, req_id)
    animal = adoption_req.animal

    if adoption_req.status != "Pending":
        flash(
            f"Only Pending applications can be approved (current status: {adoption_req.status}).",
            "warning",
        )
        return redirect(url_for("admin.applications"))

    if animal.status == "Adopted":
        flash(f"{animal.name} has already been adopted.", "danger")
        return redirect(url_for("admin.applications"))

    visit_slot = request.form.get("visit_slot", "").strip()
    remarks = request.form.get("admin_remarks", "").strip()
    if not visit_slot:
        flash("Please select a shelter visit slot before approving.", "danger")
        return redirect(url_for("admin.applications", status="Pending"))

    adoption_req.status = "Approved"
    adoption_req.visit_slot = visit_slot
    adoption_req.admin_remarks = (
        remarks
        or f"Home profile approved! Please visit {animal.shelter_branch} during {visit_slot}."
    )
    adoption_req.reviewed_by_id = current_user.id
    adoption_req.reviewed_at = utcnow()
    animal.status = "Pending Visit"

    db.session.commit()
    flash(
        f"Approved {adoption_req.request_ref} and scheduled shelter visit ({visit_slot}) for {animal.name}.",
        "success",
    )
    return redirect(url_for("admin.applications", status="Approved"))


@admin_bp.route("/applications/<int:req_id>/reject", methods=["POST"])
@login_required
@admin_or_staff_required
def reject_application(req_id: int):
    """Reject a Pending or Approved application with mandatory explanation remarks."""
    adoption_req = db.get_or_404(AdoptionRequest, req_id)

    if adoption_req.status not in {"Pending", "Approved"}:
        flash(
            f"Cannot reject application in '{adoption_req.status}' state.",
            "warning",
        )
        return redirect(url_for("admin.applications"))

    remarks = request.form.get("admin_remarks", "").strip()
    if not remarks:
        flash(
            "Rejection requires clear remarks explaining the reason to the adopter.",
            "danger",
        )
        return redirect(url_for("admin.applications", status=adoption_req.status))

    animal = adoption_req.animal
    adoption_req.status = "Rejected"
    adoption_req.admin_remarks = remarks
    adoption_req.reviewed_by_id = current_user.id
    adoption_req.reviewed_at = utcnow()

    # Restore animal to Available if no other Approved visits remain
    other_approved = AdoptionRequest.query.filter(
        AdoptionRequest.animal_id == animal.id,
        AdoptionRequest.id != adoption_req.id,
        AdoptionRequest.status == "Approved",
    ).count()
    if animal.status == "Pending Visit" and other_approved == 0:
        animal.status = "Available"

    db.session.commit()
    flash(
        f"Application {adoption_req.request_ref} marked as Rejected with feedback.",
        "info",
    )
    return redirect(url_for("admin.applications", status="Rejected"))


@admin_bp.route("/applications/<int:req_id>/finalize", methods=["POST"])
@login_required
@admin_or_staff_required
def finalize_adoption(req_id: int):
    """Atomically finalize adoption and auto-reject all competing Pending/Approved requests."""
    now = utcnow()
    try:
        adoption_req = (
            db.session.query(AdoptionRequest)
            .filter_by(id=req_id)
            .with_for_update()
            .first()
        )
        if adoption_req is None:
            db.session.rollback()
            flash("Adoption request not found.", "danger")
            return redirect(url_for("admin.applications"))

        animal = (
            db.session.query(Animal)
            .filter_by(id=adoption_req.animal_id)
            .with_for_update()
            .first()
        )

        if adoption_req.status not in {"Approved", "Pending"}:
            db.session.rollback()
            flash(
                f"Cannot finalize application in '{adoption_req.status}' state.",
                "warning",
            )
            return redirect(url_for("admin.applications"))

        if animal.status == "Adopted":
            db.session.rollback()
            flash(
                f"{animal.name} is already adopted. Double adoption blocked.",
                "danger",
            )
            return redirect(url_for("admin.applications"))

        remarks = request.form.get("admin_remarks", "").strip()
        adoption_req.status = "Adopted"
        adoption_req.reviewed_by_id = current_user.id
        adoption_req.reviewed_at = now
        adoption_req.admin_remarks = (
            remarks
            or f"Adoption completed at {animal.shelter_branch}. Welcome home, {animal.name}!"
        )

        animal.status = "Adopted"
        animal.adopted_at = now

        competing_requests = (
            db.session.query(AdoptionRequest)
            .filter(
                AdoptionRequest.animal_id == animal.id,
                AdoptionRequest.id != adoption_req.id,
                AdoptionRequest.status.in_(["Pending", "Approved"]),
            )
            .all()
        )
        auto_closed_count = 0
        for other in competing_requests:
            other.status = "Rejected"
            other.reviewed_by_id = current_user.id
            other.reviewed_at = now
            other.admin_remarks = (
                f"Thank you for applying for {animal.name}. "
                f"{animal.name} has found a loving forever home with another adopter on "
                f"{now.strftime('%d %b %Y')}; please explore our other available pets!"
            )
            auto_closed_count += 1

        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    flash(
        f"Adoption finalized for {adoption_req.request_ref} ({animal.name})! "
        f"{auto_closed_count} competing request(s) automatically closed.",
        "success",
    )
    return redirect(url_for("admin.applications", status="Adopted"))


@admin_bp.route("/users")
@login_required
@admin_or_staff_required
def users():
    """Directory of registered adopters, caretakers, and administrators."""
    users_list = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=users_list)


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@login_required
@admin_only_required
def toggle_user_active(user_id: int):
    """Activate or deactivate a user account (self-deactivation blocked)."""
    target_user = db.get_or_404(User, user_id)
    if target_user.id == current_user.id:
        flash("You cannot deactivate your own active administrator account.", "danger")
        return redirect(url_for("admin.users"))

    target_user.is_active_flag = not bool(target_user.is_active_flag)
    db.session.commit()
    state_label = "activated" if target_user.is_active_flag else "deactivated"
    flash(f"Account for {target_user.full_name} has been {state_label}.", "info")
    return redirect(url_for("admin.users"))


@admin_bp.route("/export/animals.csv")
@login_required
@admin_or_staff_required
def export_animals_csv():
    """Download formula-safe CSV inventory of all shelter animals."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Pet Code",
            "Name",
            "Species",
            "Breed",
            "Age Months",
            "Age Group",
            "Gender",
            "Size",
            "Color",
            "Vaccination Status",
            "Neutered",
            "Status",
            "Shelter Branch",
            "Intake Date",
            "Health Condition",
        ]
    )
    for pet in Animal.query.order_by(Animal.pet_code.asc()).all():
        writer.writerow(
            [
                safe_csv_cell(pet.pet_code),
                safe_csv_cell(pet.name),
                safe_csv_cell(pet.species),
                safe_csv_cell(pet.breed),
                pet.age_months,
                safe_csv_cell(pet.age_group),
                safe_csv_cell(pet.gender),
                safe_csv_cell(pet.size),
                safe_csv_cell(pet.color),
                safe_csv_cell(pet.vaccination_status),
                "Yes" if pet.is_neutered else "No",
                safe_csv_cell(pet.status),
                safe_csv_cell(pet.shelter_branch),
                pet.intake_date.isoformat() if pet.intake_date else "",
                safe_csv_cell(pet.health_condition),
            ]
        )

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pawshome_animals.csv"'},
    )


@admin_bp.route("/export/adoptions.csv")
@login_required
@admin_or_staff_required
def export_adoptions_csv():
    """Download formula-safe CSV export of all adoption applications & outcomes."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Request Ref",
            "Pet Code",
            "Pet Name",
            "Species",
            "Applicant Name",
            "Applicant Email",
            "Applicant City",
            "Residence Type",
            "Has Yard",
            "Other Pets",
            "Household Members",
            "Preferred Visit",
            "Assigned Slot",
            "Status",
            "Admin Remarks",
            "Submitted At",
            "Reviewed At",
        ]
    )
    reqs = AdoptionRequest.query.order_by(AdoptionRequest.created_at.desc()).all()
    for req in reqs:
        writer.writerow(
            [
                safe_csv_cell(req.request_ref),
                safe_csv_cell(req.animal.pet_code if req.animal else ""),
                safe_csv_cell(req.animal.name if req.animal else ""),
                safe_csv_cell(req.animal.species if req.animal else ""),
                safe_csv_cell(req.adopter.full_name if req.adopter else ""),
                safe_csv_cell(req.adopter.email if req.adopter else ""),
                safe_csv_cell(req.adopter.city if req.adopter else ""),
                safe_csv_cell(req.residence_type),
                "Yes" if req.has_yard else "No",
                "Yes" if req.has_other_pets else "No",
                req.household_members,
                req.preferred_visit_date.isoformat() if req.preferred_visit_date else "",
                safe_csv_cell(req.visit_slot or ""),
                safe_csv_cell(req.status),
                safe_csv_cell(req.admin_remarks or ""),
                req.created_at.strftime("%Y-%m-%d %H:%M") if req.created_at else "",
                req.reviewed_at.strftime("%Y-%m-%d %H:%M") if req.reviewed_at else "",
            ]
        )

    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pawshome_adoptions.csv"'},
    )
