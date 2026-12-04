"""Idempotent CLI seed command (`flask seed-data [--reset]`) for PawsHome."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import click
from flask import current_app

from app.extensions import db
from app.models import AdoptionRequest, Animal, Favorite, User, VaccinationRecord
from app.pet_artwork import ensure_default_species_portraits, render_pet_portrait
from app.utils import infer_age_group


def _months_ago_dt(months_back: int, day: int = 14) -> datetime:
    """Return deterministic UTC datetime `months_back` calendar months before today."""
    today = datetime.now(timezone.utc).replace(tzinfo=None)
    y, m = today.year, today.month - months_back
    while m <= 0:
        m += 12
        y -= 1
    safe_day = min(day, 26)
    return datetime(y, m, safe_day, 11, 30, 0)


def seed_shelter_dataset(reset: bool = False) -> dict[str, int]:
    """Populate realistic shelter users, 21 pets, vaccinations, favorites & 22 requests."""
    if reset:
        Favorite.query.delete()
        AdoptionRequest.query.delete()
        VaccinationRecord.query.delete()
        Animal.query.delete()
        User.query.delete()
        db.session.commit()
    elif User.query.count() > 0 or Animal.query.count() > 0:
        ensure_default_species_portraits(current_app.static_folder)
        return {"skipped": 1, "users": User.query.count(), "animals": Animal.query.count()}

    static_pets_dir = Path(current_app.static_folder) / "img" / "pets"
    ensure_default_species_portraits(current_app.static_folder)

    # 1. Users: 1 Admin, 1 Staff Caretaker, 6 Public Adopters
    users_spec = [
        ("Ms. Anushka Shelter Admin", "admin@pawshome.org", "+91-98150-10001", "Khanna", "admin", "Admin@2026!"),
        ("Rohan Sharma (Caretaker)", "staff@pawshome.org", "+91-98150-10002", "Khanna", "staff", "Staff@2026!"),
        ("Aarav Mehta", "aarav.mehta@example.com", "+91-98761-20011", "Ludhiana", "adopter", "Adopter@2026!"),
        ("Priya Verma", "priya.verma@example.com", "+91-98761-20012", "Khanna", "adopter", "Adopter@2026!"),
        ("Gurpreet Singh", "gurpreet.singh@example.com", "+91-98761-20013", "Jalandhar", "adopter", "Adopter@2026!"),
        ("Neha Kapoor", "neha.kapoor@example.com", "+91-98761-20014", "Chandigarh", "adopter", "Adopter@2026!"),
        ("Kabir Malhotra", "kabir.malhotra@example.com", "+91-98761-20015", "Patiala", "adopter", "Adopter@2026!"),
        ("Simran Kaur Gill", "simran.gill@example.com", "+91-98761-20016", "Ludhiana", "adopter", "Adopter@2026!"),
    ]
    users_by_email: dict[str, User] = {}
    for name, email, phone, city, role, pwd in users_spec:
        u = User(
            full_name=name,
            email=email,
            phone=phone,
            city=city,
            role=role,
            is_active_flag=True,
        )
        u.set_password(pwd)
        db.session.add(u)
        users_by_email[email] = u
    db.session.flush()

    today = date.today()

    # 2. Animals: 21 diverse pets across 5 species
    animals_spec = [
        ("PH-001", "Bruno", "Dog", "Golden Retriever", 18, "Male", "Large", "Golden", "Healthy & Active", "Fully Vaccinated", True, "Available", "Khanna Main Shelter", "Gentle, playful retriever who adores morning walks, fetch sessions, and friendly children.", 110),
        ("PH-002", "Milo", "Dog", "Indian Pariah (Indie)", 10, "Male", "Medium", "Fawn", "Healthy & Active", "Fully Vaccinated", True, "Available", "Khanna Main Shelter", "Alert, loyal, and house-trained Indie rescued near GT Road; thrives on regular outdoor playtime.", 95),
        ("PH-003", "Coco", "Dog", "Beagle", 28, "Female", "Medium", "Tricolor", "Healthy & Active", "Fully Vaccinated", True, "Pending Visit", "Ludhiana Rescue Wing", "Cheerful scent hound with boundless curiosity; loves sniffing garden trails and cozy naps.", 80),
        ("PH-004", "Rocky", "Dog", "Labrador Mix", 90, "Male", "Large", "Black", "Mild Arthritis Managed", "Fully Vaccinated", True, "Available", "Khanna Main Shelter", "Calm senior companion who enjoys slow evening strolls and peaceful indoor lounging.", 140),
        ("PH-005", "Daisy", "Dog", "Cocker Spaniel", 5, "Female", "Small", "Cream", "Healthy & Energetic", "Partially Vaccinated", False, "Available", "Jalandhar Care Center", "Affectionate puppy learning leash manners and basic sit-stay commands quickly.", 42),
        ("PH-006", "Simba", "Dog", "German Shepherd Mix", 36, "Male", "Large", "Brown", "Healthy & Strong", "Fully Vaccinated", True, "Adopted", "Khanna Main Shelter", "Intelligent guardian with a warm heart; adopted by a loving family with a spacious yard.", 210),
        ("PH-007", "Bella", "Dog", "Pug", 22, "Female", "Small", "Fawn", "Under Dental Check", "Partially Vaccinated", True, "Medical Care", "Ludhiana Rescue Wing", "Sweet lap dog receiving routine dental scaling before opening for adoption visits.", 35),
        ("PH-008", "Leo", "Dog", "Spitz", 14, "Male", "Small", "White", "Healthy & Alert", "Fully Vaccinated", True, "Adopted", "Ludhiana Rescue Wing", "Fluffy apartment-friendly companion who greets everyone with a happy tail wag.", 185),
        ("PH-009", "Luna", "Cat", "Domestic Shorthair", 15, "Female", "Small", "Ginger", "Healthy & Playful", "Fully Vaccinated", True, "Available", "Khanna Main Shelter", "Curious sunlit-window napper who purrs instantly when stroked behind her ears.", 70),
        ("PH-010", "Oliver", "Cat", "British Shorthair Mix", 30, "Male", "Medium", "Grey", "Healthy & Calm", "Fully Vaccinated", True, "Available", "Ludhiana Rescue Wing", "Plush, dignified indoor cat well suited for quiet apartments and remote-work homes.", 88),
        ("PH-011", "Misty", "Cat", "Persian Mix", 4, "Female", "Small", "White", "Healthy Kitten", "Partially Vaccinated", False, "Pending Visit", "Khanna Main Shelter", "Snow-white kitten who adores feather wands and gentle brushing sessions.", 30),
        ("PH-012", "Cleo", "Cat", "Calico", 20, "Female", "Small", "Calico", "Healthy & Agile", "Fully Vaccinated", True, "Available", "Jalandhar Care Center", "Expressive tricolor cat with playful leaps and immaculate litter-box habits.", 64),
        ("PH-013", "Shadow", "Cat", "Bombay Cat", 42, "Male", "Medium", "Black", "Healthy & Sleek", "Fully Vaccinated", True, "Adopted", "Khanna Main Shelter", "Sleek midnight-coated cuddle buddy who settled right into his forever home.", 165),
        ("PH-014", "Ginger", "Cat", "Tabby", 96, "Female", "Small", "Tabby", "Healthy Senior", "Fully Vaccinated", True, "Adopted", "Jalandhar Care Center", "Wise golden-eyed senior tabby who loves quiet reading corners and warm blankets.", 200),
        ("PH-015", "Snowball", "Rabbit", "Holland Lop", 11, "Female", "Small", "White", "Healthy & Curious", "Fully Vaccinated", True, "Available", "Khanna Main Shelter", "Soft-eared bunny that enjoys fresh coriander leaves, timothy hay, and safe indoor hops.", 52),
        ("PH-016", "Thumper", "Rabbit", "Dutch Rabbit", 18, "Male", "Small", "Brown", "Healthy & Social", "Fully Vaccinated", True, "Available", "Ludhiana Rescue Wing", "Gentle litter-trained rabbit comfortable with calm handling and cardboard tunnel toys.", 68),
        ("PH-017", "Clover", "Rabbit", "Rex Rabbit", 6, "Female", "Small", "Cream", "Recovering Sprain", "Pending", False, "Medical Care", "Khanna Main Shelter", "Velvety baby rabbit resting her hind paw under vet observation; very sweet temperament.", 20),
        ("PH-018", "Kiwi", "Bird", "Budgerigar", 14, "Male", "Small", "Green", "Healthy & Vocal", "Fully Vaccinated", False, "Available", "Jalandhar Care Center", "Cheerful green parakeet that whistles morning tunes and loves millet sprays.", 55),
        ("PH-019", "Sky", "Bird", "Cockatiel", 24, "Female", "Small", "Blue", "Healthy & Tame", "Fully Vaccinated", False, "Adopted", "Khanna Main Shelter", "Hand-tamed cockatiel that perches happily on shoulders and whistles short melodies.", 170),
        ("PH-020", "Pip", "Guinea Pig", "American Guinea Pig", 9, "Male", "Small", "Tricolor", "Healthy & Peppy", "Fully Vaccinated", False, "Available", "Ludhiana Rescue Wing", "Friendly wheeking companion who enjoys bell peppers, leafy greens, and cozy fleece hideouts.", 45),
        ("PH-021", "Peanut", "Guinea Pig", "Abyssinian", 16, "Female", "Small", "Ginger", "Healthy & Bright", "Fully Vaccinated", False, "Adopted", "Khanna Main Shelter", "Rosette-coated guinea pig adopted by a gentle family who built an indoor C&C playpen.", 150),
        ("PH-022", "Biscuit", "Dog", "Indian Spitz", 12, "Male", "Small", "Cream", "Healthy & Cheerful", "Fully Vaccinated", True, "Adopted", "Khanna Main Shelter", "Fluffy alert companion adopted by an enthusiastic couple in Ludhiana.", 115),
        ("PH-023", "Pearl", "Cat", "Siamese Mix", 19, "Female", "Small", "Cream", "Healthy & Affectionate", "Fully Vaccinated", True, "Adopted", "Ludhiana Rescue Wing", "Blue-eyed indoor cat who found a peaceful apartment home in Chandigarh.", 75),
        ("PH-024", "Hazel", "Rabbit", "Mini Lop", 14, "Female", "Small", "Fawn", "Healthy & Gentle", "Fully Vaccinated", True, "Adopted", "Jalandhar Care Center", "Calm lop-eared rabbit thriving in a spacious indoor garden setup.", 40),
    ]

    adopted_months_map = {
        "PH-006": 5,
        "PH-014": 4,
        "PH-008": 3,
        "PH-022": 3,
        "PH-019": 2,
        "PH-013": 1,
        "PH-023": 1,
        "PH-021": 0,
        "PH-024": 0,
    }
    animals_by_code: dict[str, Animal] = {}
    for idx, spec in enumerate(animals_spec):
        (
            code,
            name,
            species,
            breed,
            age_m,
            gender,
            size,
            color,
            health,
            vac_status,
            neutered,
            status,
            branch,
            desc,
            days_ago,
        ) = spec

        img_rel = f"img/pets/{code.lower()}.png"
        render_pet_portrait(static_pets_dir / f"{code.lower()}.png", species, color, idx)

        adopted_dt = None
        if status == "Adopted":
            adopted_dt = _months_ago_dt(adopted_months_map.get(code, 0), day=12 + (idx % 10))

        pet = Animal(
            pet_code=code,
            name=name,
            species=species,
            breed=breed,
            age_months=age_m,
            age_group=infer_age_group(age_m),
            gender=gender,
            size=size,
            color=color,
            health_condition=health,
            vaccination_status=vac_status,
            is_neutered=neutered,
            status=status,
            shelter_branch=branch,
            description=desc,
            photo_path=img_rel,
            intake_date=today - timedelta(days=days_ago),
            adopted_at=adopted_dt,
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
            - timedelta(days=days_ago),
        )
        db.session.add(pet)
        animals_by_code[code] = pet
    db.session.flush()

    # 3. Vaccination Records for every animal
    vac_templates = {
        "Dog": [
            ("DHPPiL 7-in-1 Core", "Dr. Harpreet Gill", "Primary series completed; healthy appetite."),
            ("Anti-Rabies (Nobivac)", "Dr. Meera Bedi", "Annual booster logged cleanly."),
        ],
        "Cat": [
            ("FVRCP Tricat Core", "Dr. Harpreet Gill", "Tolerated dose well; weight steady."),
            ("Anti-Rabies Feline", "Dr. Meera Bedi", "Cleared for indoor/family socialization."),
        ],
        "Rabbit": [
            ("RHDV2 + Myxomatosis", "Dr. Simran Sidhu", "Ears and teeth checked normal."),
        ],
        "Bird": [
            ("Polyomavirus + Avian Wellness", "Dr. Simran Sidhu", "Plumage bright, respiratory check clear."),
        ],
        "Guinea Pig": [
            ("Vitamin-C & Parasite Prophylaxis", "Dr. Simran Sidhu", "Skin clear, healthy dental alignment."),
        ],
    }

    for pet in animals_by_code.values():
        entries = vac_templates.get(pet.species, vac_templates["Dog"])
        for j, (vac_name, vet, notes) in enumerate(entries):
            if pet.vaccination_status == "Pending" and j > 0:
                continue
            if pet.vaccination_status == "Partially Vaccinated" and j > 0:
                continue
            given = pet.intake_date + timedelta(days=5 + j * 14)
            if given > today:
                given = today - timedelta(days=2)
            due = given + timedelta(days=365)
            db.session.add(
                VaccinationRecord(
                    animal_id=pet.id,
                    vaccine_name=vac_name,
                    date_given=given,
                    next_due_date=due,
                    veterinarian=vet,
                    vet_notes=notes,
                )
            )

    # 4. Favorites
    fav_pairs = [
        ("aarav.mehta@example.com", "PH-001"),
        ("aarav.mehta@example.com", "PH-009"),
        ("priya.verma@example.com", "PH-002"),
        ("priya.verma@example.com", "PH-015"),
        ("gurpreet.singh@example.com", "PH-004"),
        ("neha.kapoor@example.com", "PH-010"),
        ("kabir.malhotra@example.com", "PH-018"),
        ("simran.gill@example.com", "PH-020"),
    ]
    for email, code in fav_pairs:
        db.session.add(
            Favorite(
                user_id=users_by_email[email].id,
                animal_id=animals_by_code[code].id,
            )
        )

    # 5. Adoption Requests spanning the past 6 calendar months across all 5 statuses
    admin_user = users_by_email["admin@pawshome.org"]
    yr = today.year
    # (ref, email, pet_code, res_type, yard, other_pets, members, months_back_created, status, slot, remarks, months_back_reviewed)
    requests_spec = [
        # 6 Adopted outcomes across the exact last 6 calendar months (months_back 5..0)
        (f"REQ-{yr}-0001", "gurpreet.singh@example.com", "PH-006", "Farmhouse", True, False, 4, 5, "Adopted", "10:00 AM - 11:00 AM", "Adoption finalized cleanly; Simba settled into a spacious farmhouse.", 5),
        (f"REQ-{yr}-0002", "neha.kapoor@example.com", "PH-014", "Apartment", False, False, 2, 4, "Adopted", "11:30 AM - 12:30 PM", "Warm home check passed; senior tabby Ginger adopted.", 4),
        (f"REQ-{yr}-0003", "priya.verma@example.com", "PH-008", "Independent House", True, False, 3, 3, "Adopted", "02:30 PM - 03:30 PM", "Adoption completed after family meet-and-greet.", 3),
        (f"REQ-{yr}-0004", "aarav.mehta@example.com", "PH-019", "Apartment", False, False, 2, 2, "Adopted", "04:00 PM - 05:00 PM", "Adopter prepared large flight cage; cockatiel Sky went home.", 2),
        (f"REQ-{yr}-0005", "simran.gill@example.com", "PH-013", "Independent House", True, True, 3, 1, "Adopted", "10:00 AM - 11:00 AM", "Existing cat compatible; Shadow happily rehomed.", 1),
        (f"REQ-{yr}-0006", "kabir.malhotra@example.com", "PH-021", "Independent House", False, False, 2, 0, "Adopted", "11:30 AM - 12:30 PM", "Indoor C&C enclosure verified; Peanut adopted today.", 0),
        # Extra adopted request in month 2 & month 1 for realistic trend curve
        (f"REQ-{yr}-0007", "kabir.malhotra@example.com", "PH-006", "Apartment", False, False, 2, 5, "Rejected", None, "Simba requires a large fenced yard and was adopted by a farmhouse family.", 5),
        (f"REQ-{yr}-0008", "priya.verma@example.com", "PH-013", "Apartment", False, False, 1, 1, "Rejected", None, "Thank you for applying for Shadow; another family completed the adoption.", 1),
        # Approved (Pending Visit)
        (f"REQ-{yr}-0009", "priya.verma@example.com", "PH-003", "Independent House", True, False, 3, 0, "Approved", "10:00 AM - 11:00 AM", "Home suitability verified; scheduled shelter visit for Coco.", 0),
        (f"REQ-{yr}-0010", "neha.kapoor@example.com", "PH-011", "Apartment", False, False, 2, 0, "Approved", "02:30 PM - 03:30 PM", "Balcony safety netting confirmed; meet Misty at Khanna branch.", 0),
        # Pending Queue
        (f"REQ-{yr}-0011", "aarav.mehta@example.com", "PH-001", "Independent House", True, False, 4, 0, "Pending", None, None, None),
        (f"REQ-{yr}-0012", "simran.gill@example.com", "PH-001", "Duplex / Villa", True, True, 3, 0, "Pending", None, None, None),
        (f"REQ-{yr}-0013", "gurpreet.singh@example.com", "PH-002", "Independent House", True, False, 5, 0, "Pending", None, None, None),
        (f"REQ-{yr}-0014", "kabir.malhotra@example.com", "PH-009", "Apartment", False, False, 2, 0, "Pending", None, None, None),
        (f"REQ-{yr}-0015", "priya.verma@example.com", "PH-015", "Independent House", True, False, 3, 0, "Pending", None, None, None),
        (f"REQ-{yr}-0016", "neha.kapoor@example.com", "PH-010", "Apartment", False, False, 2, 0, "Pending", None, None, None),
        (f"REQ-{yr}-0017", "aarav.mehta@example.com", "PH-020", "Apartment", False, False, 2, 0, "Pending", None, None, None),
        # Rejected Historical
        (f"REQ-{yr}-0018", "kabir.malhotra@example.com", "PH-004", "Apartment", False, True, 2, 2, "Rejected", None, "Senior dog Rocky requires ground-floor access with zero stairs due to mild arthritis.", 2),
        (f"REQ-{yr}-0019", "simran.gill@example.com", "PH-005", "Apartment", False, False, 1, 1, "Rejected", None, "Puppy Daisy needs someone home every 3-4 hours during house training.", 1),
        # Cancelled by Adopter
        (f"REQ-{yr}-0020", "aarav.mehta@example.com", "PH-012", "Apartment", False, False, 2, 3, "Cancelled", None, "Cancelled by applicant due to work travel relocation.", 3),
        (f"REQ-{yr}-0021", "gurpreet.singh@example.com", "PH-016", "Farmhouse", True, True, 4, 2, "Cancelled", None, "Cancelled by applicant before shelter review.", 2),
        (f"REQ-{yr}-0022", "neha.kapoor@example.com", "PH-018", "Apartment", False, False, 2, 0, "Cancelled", None, "Cancelled by applicant before shelter review.", 0),
        (f"REQ-{yr}-0023", "aarav.mehta@example.com", "PH-022", "Independent House", True, False, 3, 3, "Adopted", "10:00 AM - 11:00 AM", "Meet-and-greet completed; Biscuit settled into his new Ludhiana home.", 3),
        (f"REQ-{yr}-0024", "neha.kapoor@example.com", "PH-023", "Apartment", False, False, 2, 1, "Adopted", "02:30 PM - 03:30 PM", "Window mesh checked; Pearl adopted smoothly.", 1),
        (f"REQ-{yr}-0025", "gurpreet.singh@example.com", "PH-024", "Farmhouse", True, False, 4, 0, "Adopted", "04:00 PM - 05:00 PM", "Indoor rabbit hutch inspected; Hazel adopted today.", 0),
    ]

    for idx, rspec in enumerate(requests_spec):
        (
            ref,
            email,
            code,
            res_type,
            yard,
            other_pets,
            members,
            m_created,
            status,
            slot,
            remarks,
            m_reviewed,
        ) = rspec
        created_dt = _months_ago_dt(m_created, day=6 + (idx % 16))
        reviewed_dt = (
            _months_ago_dt(m_reviewed, day=12 + (idx % 14))
            if m_reviewed is not None
            else None
        )
        # Keep Adopted request timestamps matching the animal's adopted_at month cleanly
        pet_obj = animals_by_code[code]
        if status == "Adopted" and pet_obj.adopted_at is not None:
            reviewed_dt = pet_obj.adopted_at

        db.session.add(
            AdoptionRequest(
                request_ref=ref,
                user_id=users_by_email[email].id,
                animal_id=pet_obj.id,
                residence_type=res_type,
                has_yard=yard,
                has_other_pets=other_pets,
                household_members=members,
                reason=(
                    f"Looking to welcome {pet_obj.name} into a safe, attentive home in "
                    f"{users_by_email[email].city} with regular vet checkups and daily playtime."
                ),
                preferred_visit_date=today + timedelta(days=2 + (idx % 7)),
                status=status,
                visit_slot=slot,
                admin_remarks=remarks,
                reviewed_by_id=admin_user.id if reviewed_dt is not None else None,
                created_at=created_dt,
                reviewed_at=reviewed_dt,
            )
        )

    db.session.commit()
    return {
        "users": User.query.count(),
        "animals": Animal.query.count(),
        "vaccinations": VaccinationRecord.query.count(),
        "favorites": Favorite.query.count(),
        "requests": AdoptionRequest.query.count(),
    }


def register_cli_commands(app) -> None:
    """Attach Flask CLI commands to the application instance."""

    @app.cli.command("seed-data")
    @click.option(
        "--reset",
        is_flag=True,
        default=False,
        help="Clear existing records and re-seed fresh demo data.",
    )
    def seed_data_command(reset: bool) -> None:
        """Seed idempotent PawsHome shelter dataset."""
        summary = seed_shelter_dataset(reset=reset)
        if summary.get("skipped"):
            click.echo(
                f"Seed skipped (database already has {summary['animals']} animals and {summary['users']} users). "
                "Use --reset to rebuild."
            )
        else:
            click.echo(
                "Seeded PawsHome dataset: "
                f"{summary['users']} users, {summary['animals']} animals, "
                f"{summary['vaccinations']} vaccinations, {summary['favorites']} favorites, "
                f"{summary['requests']} adoption requests."
            )
