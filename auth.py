"""Registration, login, and logout."""

import functools
import sqlite3

from flask import Blueprint, flash, g, redirect, render_template, session, url_for
from flask_wtf import FlaskForm
from werkzeug.security import check_password_hash, generate_password_hash
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, Regexp

from db import get_db

bp = Blueprint("auth", __name__)

CSRF_ERROR = "Your form expired or is missing its security token. Please try again."


def strip_whitespace(value):
    return value.strip() if isinstance(value, str) else value


class RegistrationForm(FlaskForm):
    username = StringField(
        "Username",
        filters=[strip_whitespace],
        validators=[
            DataRequired(),
            Length(min=3, max=30, message="Username must be 3–30 characters long."),
            Regexp(r"^[A-Za-z0-9_]+$", message="Use only letters, numbers, and underscores."),
        ],
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, max=128, message="Password must be 8–128 characters long."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Register")


class LoginForm(FlaskForm):
    username = StringField("Username", filters=[strip_whitespace], validators=[DataRequired()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Log in")


class LogoutForm(FlaskForm):
    submit = SubmitField("Log out")


@bp.before_app_request
def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = get_db().execute(
            "SELECT id, username FROM users WHERE id = ?", (user_id,)
        ).fetchone()


def login_required(view):
    """Send visitors to the login page instead of running the view."""
    @functools.wraps(view)
    def wrapped_view(**kwargs):
        if g.user is None:
            flash("Please log in to use saved comparisons.", "error")
            return redirect(url_for("auth.login"))
        return view(**kwargs)
    return wrapped_view


@bp.app_context_processor
def inject_logout_form():
    # formdata=None keeps the nav form from picking up another form's submitted data.
    return {"logout_form": LogoutForm(formdata=None)} if g.get("user") else {}


@bp.route("/register", methods=["GET", "POST"])
def register():
    form = RegistrationForm()
    error = None

    if form.validate_on_submit():
        username = form.username.data
        db = get_db()
        try:
            db.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, generate_password_hash(form.password.data)),
            )
            db.commit()
        except sqlite3.IntegrityError:
            error = (
                f'The username "{username}" is already taken. '
                "Please choose a different one, or log in if it's yours."
            )
        else:
            flash("Your account was created. Please log in.", "success")
            return redirect(url_for("auth.login"))
    elif form.csrf_token.errors:
        error = CSRF_ERROR

    return render_template("register.html", form=form, error=error)


@bp.route("/login", methods=["GET", "POST"])
def login():
    form = LoginForm()
    error = None

    if form.validate_on_submit():
        user = get_db().execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (form.username.data,),
        ).fetchone()
        if user is None or not check_password_hash(user["password_hash"], form.password.data):
            error = "Incorrect username or password. Please try again."
        else:
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome, {user['username']}! You are now logged in.", "success")
            return redirect(url_for("index"))
    elif form.csrf_token.errors:
        error = CSRF_ERROR

    return render_template("login.html", form=form, error=error)


@bp.route("/logout", methods=["POST"])
def logout():
    if LogoutForm().validate_on_submit():
        session.clear()
        flash("You have been logged out.", "success")
    else:
        flash(CSRF_ERROR, "error")
    return redirect(url_for("index"))
