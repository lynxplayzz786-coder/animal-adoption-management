"""Authentication blueprint: Registration, Login with safe next check, Profile & Password."""
from __future__ import annotations

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import ChangePasswordForm, LoginForm, ProfileForm, RegistrationForm
from app.models import User
from app.utils import is_safe_url

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _default_home_for(user: User) -> str:
    if user.is_staff_or_admin:
        return url_for("admin.dashboard")
    return url_for("adopter.dashboard")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Public registration restricted strictly to adopter role."""
    if current_user.is_authenticated:
        return redirect(_default_home_for(current_user))

    form = RegistrationForm()
    if form.validate_on_submit():
        email_clean = form.email.data.strip().lower()
        if User.find_by_email(email_clean):
            flash(
                "An account with that email address already exists. Please sign in instead.",
                "danger",
            )
            return render_template("auth/register.html", form=form), 400

        user = User(
            full_name=form.full_name.data.strip(),
            email=email_clean,
            phone=form.phone.data.strip(),
            city=form.city.data.strip(),
            role="adopter",
            is_active_flag=True,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        flash(
            "Welcome to PawsHome! Your adopter account is ready. Please sign in.",
            "success",
        )
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate user with safe open-redirect validation."""
    if current_user.is_authenticated:
        return redirect(_default_home_for(current_user))

    form = LoginForm()
    next_param = (request.args.get("next") or request.form.get("next") or "").strip()

    if form.validate_on_submit():
        user = User.find_by_email(form.email.data)
        if not user or not user.check_password(form.password.data):
            flash("Invalid email address or password.", "danger")
            return (
                render_template(
                    "auth/login.html",
                    form=form,
                    next_url=next_param,
                    show_demo=current_app.config.get("SHOW_DEMO_LOGIN", False),
                ),
                401,
            )

        if not user.is_active:
            flash(
                "Your account is currently deactivated. Please contact the shelter administrator.",
                "warning",
            )
            return (
                render_template(
                    "auth/login.html",
                    form=form,
                    next_url=next_param,
                    show_demo=current_app.config.get("SHOW_DEMO_LOGIN", False),
                ),
                403,
            )

        login_user(user, remember=bool(form.remember.data))
        flash(f"Welcome back, {user.full_name}!", "success")

        if next_param and is_safe_url(next_param):
            return redirect(next_param)
        return redirect(_default_home_for(user))

    return render_template(
        "auth/login.html",
        form=form,
        next_url=next_param,
        show_demo=current_app.config.get("SHOW_DEMO_LOGIN", False),
    )


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """Sign out current user via CSRF-protected POST."""
    logout_user()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("public.index"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """View and update personal contact details and password."""
    profile_form = ProfileForm(obj=current_user, prefix="profile")
    password_form = ChangePasswordForm(prefix="pwd")

    if request.method == "POST":
        action = request.form.get("form_action", "")
        if action == "update_profile" and profile_form.validate_on_submit():
            current_user.full_name = profile_form.full_name.data.strip()
            current_user.phone = profile_form.phone.data.strip()
            current_user.city = profile_form.city.data.strip()
            db.session.commit()
            flash("Your profile details have been updated.", "success")
            return redirect(url_for("auth.profile"))

        if action == "change_password" and password_form.validate_on_submit():
            if not current_user.check_password(password_form.current_password.data):
                flash("Current password is incorrect.", "danger")
            else:
                current_user.set_password(password_form.new_password.data)
                db.session.commit()
                flash("Your password has been updated securely.", "success")
                return redirect(url_for("auth.profile"))

    return render_template(
        "auth/profile.html",
        profile_form=profile_form,
        password_form=password_form,
    )
