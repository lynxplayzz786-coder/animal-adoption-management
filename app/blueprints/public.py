"""Public visitor routes: Homepage, Search & Filter Catalog, Pet Details, Success Stories."""
from __future__ import annotations

from flask import Blueprint, current_app, render_template, request
from flask_login import current_user
from sqlalchemy import case, or_

from app.extensions import db
from app.models import AdoptionRequest, Animal, Favorite

public_bp = Blueprint("public", __name__)


def _user_favorite_ids() -> set[int]:
    if not current_user.is_authenticated:
        return set()
    rows = db.session.query(Favorite.animal_id).filter_by(user_id=current_user.id).all()
    return {r[0] for r in rows}


@public_bp.route("/")
def index():
    """Warm shelter landing page with search bar, stats, and featured pets."""
    featured_pets = (
        Animal.query.filter(Animal.status.in_(["Available", "Pending Visit"]))
        .order_by(
            case((Animal.status == "Available", 0), else_=1),
            Animal.created_at.desc(),
        )
        .limit(6)
        .all()
    )
    recent_stories = (
        AdoptionRequest.query.filter_by(status="Adopted")
        .order_by(AdoptionRequest.reviewed_at.desc(), AdoptionRequest.created_at.desc())
        .limit(3)
        .all()
    )

    stats = {
        "available_count": Animal.query.filter_by(status="Available").count(),
        "adopted_count": Animal.query.filter_by(status="Adopted").count(),
        "vaccinated_count": Animal.query.filter_by(
            vaccination_status="Fully Vaccinated"
        ).count(),
        "branches_count": len(current_app.config["SHELTER_BRANCHES"]),
    }
    species_counts = dict(
        db.session.query(Animal.species, db.func.count(Animal.id))
        .filter(Animal.status.in_(["Available", "Pending Visit"]))
        .group_by(Animal.species)
        .all()
    )

    return render_template(
        "public/index.html",
        featured_pets=featured_pets,
        recent_stories=recent_stories,
        stats=stats,
        species_counts=species_counts,
        favorite_ids=_user_favorite_ids(),
    )


@public_bp.route("/pets")
def catalog():
    """Publicly accessible searchable, filterable, paginated pet catalog."""
    q = request.args.get("q", "").strip()
    species = request.args.get("species", "").strip()
    gender = request.args.get("gender", "").strip()
    age_group = request.args.get("age_group", "").strip()
    size = request.args.get("size", "").strip()
    vaccination_status = request.args.get("vaccination_status", "").strip()
    status = request.args.get("status", "").strip()
    page = request.args.get("page", 1, type=int) or 1

    query = Animal.query

    if q:
        like_pat = f"%{q}%"
        query = query.filter(
            or_(
                Animal.name.ilike(like_pat),
                Animal.breed.ilike(like_pat),
                Animal.description.ilike(like_pat),
                Animal.color.ilike(like_pat),
                Animal.pet_code.ilike(like_pat),
            )
        )
    if species:
        query = query.filter(Animal.species == species)
    if gender:
        query = query.filter(Animal.gender == gender)
    if age_group:
        query = query.filter(Animal.age_group == age_group)
    if size:
        query = query.filter(Animal.size == size)
    if vaccination_status:
        query = query.filter(Animal.vaccination_status == vaccination_status)
    if status:
        query = query.filter(Animal.status == status)

    status_priority = case(
        (Animal.status == "Available", 0),
        (Animal.status == "Pending Visit", 1),
        (Animal.status == "Medical Care", 2),
        else_=3,
    )
    per_page = current_app.config.get("PETS_PER_PAGE", 9)
    pagination = query.order_by(status_priority, Animal.id.asc()).paginate(
        page=max(1, page), per_page=per_page, error_out=False
    )

    active_filters = {
        k: v
        for k, v in {
            "q": q,
            "species": species,
            "gender": gender,
            "age_group": age_group,
            "size": size,
            "vaccination_status": vaccination_status,
            "status": status,
        }.items()
        if v
    }

    return render_template(
        "public/catalog.html",
        pagination=pagination,
        pets=pagination.items,
        active_filters=active_filters,
        filters={
            "q": q,
            "species": species,
            "gender": gender,
            "age_group": age_group,
            "size": size,
            "vaccination_status": vaccination_status,
            "status": status,
        },
        favorite_ids=_user_favorite_ids(),
    )


@public_bp.route("/pets/<int:animal_id>")
def pet_detail(animal_id: int):
    """Detailed animal profile with vaccination log and adoption eligibility."""
    animal = db.get_or_404(Animal, animal_id)
    is_favorited = False
    existing_request = None

    if current_user.is_authenticated:
        is_favorited = (
            Favorite.query.filter_by(
                user_id=current_user.id, animal_id=animal.id
            ).first()
            is not None
        )
        existing_request = (
            AdoptionRequest.query.filter(
                AdoptionRequest.user_id == current_user.id,
                AdoptionRequest.animal_id == animal.id,
                AdoptionRequest.status.in_(["Pending", "Approved", "Adopted"]),
            )
            .order_by(AdoptionRequest.created_at.desc())
            .first()
        )

    related_pets = (
        Animal.query.filter(
            Animal.id != animal.id,
            Animal.species == animal.species,
            Animal.status.in_(["Available", "Pending Visit"]),
        )
        .limit(3)
        .all()
    )

    return render_template(
        "public/pet_detail.html",
        animal=animal,
        is_favorited=is_favorited,
        existing_request=existing_request,
        related_pets=related_pets,
    )


@public_bp.route("/stories")
def stories():
    """Showcase of successful adoptions and shelter outcomes."""
    adopted_requests = (
        AdoptionRequest.query.filter_by(status="Adopted")
        .order_by(AdoptionRequest.reviewed_at.desc(), AdoptionRequest.created_at.desc())
        .all()
    )
    total_adopted = Animal.query.filter_by(status="Adopted").count()
    return render_template(
        "public/stories.html",
        adopted_requests=adopted_requests,
        total_adopted=total_adopted,
    )
