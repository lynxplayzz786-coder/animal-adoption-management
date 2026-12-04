"""Adopter portal blueprint: Dashboard, Favorites, Adoption Application, Cancel."""
from __future__ import annotations

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import AdoptionApplicationForm
from app.models import AdoptionRequest, Animal, Favorite, utcnow
from app.utils import generate_next_request_ref, is_safe_url

adopter_bp = Blueprint("adopter", __name__, url_prefix="/adopter")


@adopter_bp.route("/dashboard")
@login_required
def dashboard():
    """Adopter home portal showing favorites, applications, progress & visit slots."""
    requests_list = (
        AdoptionRequest.query.filter_by(user_id=current_user.id)
        .order_by(AdoptionRequest.created_at.desc())
        .all()
    )
    favorites = (
        Favorite.query.filter_by(user_id=current_user.id)
        .order_by(Favorite.created_at.desc())
        .all()
    )

    counts = {
        "total": len(requests_list),
        "pending": sum(1 for r in requests_list if r.status == "Pending"),
        "approved": sum(1 for r in requests_list if r.status == "Approved"),
        "adopted": sum(1 for r in requests_list if r.status == "Adopted"),
        "favorites": len(favorites),
    }

    return render_template(
        "adopter/dashboard.html",
        requests_list=requests_list,
        favorites=favorites,
        counts=counts,
    )


@adopter_bp.route("/favorites/<int:animal_id>/toggle", methods=["POST"])
@login_required
def toggle_favorite(animal_id: int):
    """Toggle a pet in the signed-in user's saved shortlist."""
    animal = db.get_or_404(Animal, animal_id)
    existing = Favorite.query.filter_by(
        user_id=current_user.id, animal_id=animal.id
    ).first()

    if existing:
        db.session.delete(existing)
        db.session.commit()
        saved = False
        msg = f"Removed {animal.name} from your saved pets."
    else:
        fav = Favorite(user_id=current_user.id, animal_id=animal.id)
        db.session.add(fav)
        db.session.commit()
        saved = True
        msg = f"Saved {animal.name} to your favorites!"

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"saved": saved, "message": msg, "animal_id": animal.id})

    flash(msg, "info" if not saved else "success")
    next_url = request.form.get("next") or request.args.get("next")
    if next_url and is_safe_url(next_url):
        return redirect(next_url)
    return redirect(url_for("public.pet_detail", animal_id=animal.id))


@adopter_bp.route("/apply/<int:animal_id>", methods=["GET", "POST"])
@login_required
def apply(animal_id: int):
    """Submit a structured home-suitability adoption application."""
    animal = db.get_or_404(Animal, animal_id)

    if not animal.is_adoptable:
        flash(
            f"{animal.name} is currently marked as '{animal.status}' and is not open for new applications.",
            "warning",
        )
        return redirect(url_for("public.pet_detail", animal_id=animal.id))

    duplicate = AdoptionRequest.query.filter(
        AdoptionRequest.user_id == current_user.id,
        AdoptionRequest.animal_id == animal.id,
        AdoptionRequest.status.in_(["Pending", "Approved"]),
    ).first()
    if duplicate:
        flash(
            f"You already have an active application ({duplicate.request_ref}) for {animal.name}.",
            "warning",
        )
        return redirect(url_for("adopter.dashboard"))

    form = AdoptionApplicationForm()
    if form.validate_on_submit():
        req_ref = generate_next_request_ref()
        adoption_req = AdoptionRequest(
            request_ref=req_ref,
            user_id=current_user.id,
            animal_id=animal.id,
            residence_type=form.residence_type.data,
            has_yard=bool(form.has_yard.data),
            has_other_pets=bool(form.has_other_pets.data),
            household_members=form.household_members.data,
            preferred_visit_date=form.preferred_visit_date.data,
            reason=form.reason.data.strip(),
            status="Pending",
        )
        db.session.add(adoption_req)
        db.session.commit()

        flash(
            f"Application {req_ref} submitted for {animal.name}! Our shelter team will review your home profile soon.",
            "success",
        )
        return redirect(url_for("adopter.dashboard"))

    return render_template("adopter/apply.html", animal=animal, form=form)


@adopter_bp.route("/requests/<int:req_id>/cancel", methods=["POST"])
@login_required
def cancel_request(req_id: int):
    """Allow an adopter to withdraw their own Pending application."""
    adoption_req = db.get_or_404(AdoptionRequest, req_id)
    if adoption_req.user_id != current_user.id:
        abort(403)

    if adoption_req.status != "Pending":
        flash(
            f"Application {adoption_req.request_ref} cannot be cancelled because its status is '{adoption_req.status}'.",
            "warning",
        )
        return redirect(url_for("adopter.dashboard"))

    adoption_req.status = "Cancelled"
    adoption_req.reviewed_at = utcnow()
    adoption_req.admin_remarks = "Cancelled by applicant before shelter review."
    db.session.commit()

    flash(
        f"Application {adoption_req.request_ref} has been cancelled.",
        "info",
    )
    return redirect(url_for("adopter.dashboard"))
