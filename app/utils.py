"""Domain helpers, security guards, CSV sanitization, and upload handling."""
from __future__ import annotations

import os
import re
import uuid
from functools import wraps
from urllib.parse import urljoin, urlparse

from flask import abort, current_app, request
from flask_login import current_user
from PIL import Image
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models import AdoptionRequest, Animal

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def is_safe_url(target: str | None) -> bool:
    """Verify redirect target stays on the same origin (blocks open redirects)."""
    if not target:
        return False
    cleaned = target.strip()
    if cleaned.startswith("//") or "\\" in cleaned:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, cleaned))
    return (
        test_url.scheme in {"http", "https"}
        and ref_url.netloc == test_url.netloc
    )


def safe_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection payloads (=, +, -, @, tab, CR)."""
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip()
    if text.startswith(_CSV_FORMULA_PREFIXES) or stripped.startswith(
        _CSV_FORMULA_PREFIXES
    ):
        return f"'{text}"
    return text


def infer_age_group(age_months: int) -> str:
    """Classify pet age in months into shelter adoption brackets."""
    months = max(0, int(age_months))
    if months <= 6:
        return "Baby"
    if months <= 24:
        return "Young"
    if months <= 84:
        return "Adult"
    return "Senior"


def generate_next_pet_code() -> str:
    """Generate sequential unique pet code like PH-001, PH-025."""
    codes = db.session.query(Animal.pet_code).all()
    max_num = 0
    for (code,) in codes:
        m = re.search(r"PH-(\d+)", code or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"PH-{max_num + 1:03d}"


def generate_next_request_ref(year: int | None = None) -> str:
    """Generate sequential adoption reference like REQ-2026-0001."""
    from datetime import datetime, timezone

    yr = year or datetime.now(timezone.utc).year
    prefix = f"REQ-{yr}-"
    refs = (
        db.session.query(AdoptionRequest.request_ref)
        .filter(AdoptionRequest.request_ref.like(f"{prefix}%"))
        .all()
    )
    max_num = 0
    for (ref,) in refs:
        m = re.search(r"REQ-\d{4}-(\d+)", ref or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefix}{max_num + 1:04d}"


def allowed_image_filename(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


def save_pet_photo(file_storage) -> str | None:
    """Validate, re-encode with Pillow, and save uploaded pet photo safely."""
    if not file_storage or not file_storage.filename:
        return None
    filename = secure_filename(file_storage.filename)
    if not allowed_image_filename(filename):
        raise ValueError("Unsupported image format. Please upload PNG, JPG, or WEBP.")

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    unique_name = f"pet_{uuid.uuid4().hex[:12]}.png"
    dest_path = os.path.join(upload_dir, unique_name)

    try:
        file_storage.stream.seek(0)
        with Image.open(file_storage.stream) as img:
            img = img.convert("RGB")
            img.thumbnail((960, 720))
            img.save(dest_path, format="PNG", optimize=True)
    except Exception as exc:
        raise ValueError("Uploaded file is not a valid image.") from exc

    return f"uploads/{unique_name}"


def admin_or_staff_required(view_func):
    """Restrict route access to active Shelter Admins and Staff Caretakers."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return current_app.login_manager.unauthorized()
        if not current_user.is_staff_or_admin:
            abort(403)
        return view_func(*args, **kwargs)

    return wrapped


def admin_only_required(view_func):
    """Restrict route access exclusively to Shelter Administrators."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return current_app.login_manager.unauthorized()
        if not current_user.is_admin:
            abort(403)
        return view_func(*args, **kwargs)

    return wrapped
