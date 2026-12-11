import base64
import io
import math
import os
import secrets
import sqlite3
from datetime import date

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure
from wtforms import HiddenField, SubmitField

from auth import CSRF_ERROR, login_required
from auth import bp as auth_bp
from db import get_db, init_db
from weather_service import CITY_COORDINATES, WeatherServiceError, compare_city_temperatures

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_or_create_secret_key(instance_path):
    """Reuse the key in instance/secret_key, creating a random one on first run."""
    key_path = os.path.join(instance_path, "secret_key")
    if os.path.exists(key_path):
        with open(key_path, encoding="ascii") as key_file:
            key = key_file.read().strip()
        if key:
            return key
    key = secrets.token_hex(32)
    with open(key_path, "w", encoding="ascii") as key_file:
        key_file.write(key)
    return key


# Pin the instance folder next to this file so `python app.py` works from any directory.
app = Flask(__name__, instance_path=os.path.join(BASE_DIR, "instance"))
os.makedirs(app.instance_path, exist_ok=True)
app.config.update(
    SECRET_KEY=load_or_create_secret_key(app.instance_path),
    DATABASE=os.path.join(app.instance_path, "weather.db"),
    SESSION_COOKIE_SAMESITE="Lax",
)
init_db(app)
app.register_blueprint(auth_bp)

DEFAULT_FORM = {
    "city_a": "Hays",
    "city_b": "Salina",
    "start_date": "2023-07-01",
    "end_date": "2023-07-31",
    "threshold_f": "100",
}


def validate_form(form):
    """Check the submitted values.

    Returns (error_message, None) if something is wrong, or
    (None, (start_date, end_date, threshold_f)) if the inputs are usable.
    """
    if form["city_a"] not in CITY_COORDINATES or form["city_b"] not in CITY_COORDINATES:
        return "Please choose both cities from the list.", None
    if form["city_a"] == form["city_b"]:
        return "Please choose two different cities to compare.", None

    try:
        start = date.fromisoformat(form["start_date"])
        end = date.fromisoformat(form["end_date"])
    except ValueError:
        return "Please enter valid start and end dates.", None
    if end < start:
        return "The end date must be on or after the start date.", None

    try:
        threshold_f = float(form["threshold_f"])
    except ValueError:
        threshold_f = math.nan
    if not math.isfinite(threshold_f):
        return "Please enter the temperature threshold as a number.", None

    return None, (start, end, threshold_f)


def days_label(count):
    return f"{count} qualifying day" if count == 1 else f"{count} qualifying days"


def comparison_sentence(city_a, city_b, results):
    count_a = results[city_a]["qualifying_days"]
    count_b = results[city_b]["qualifying_days"]
    if count_a == count_b:
        return f"{city_a} and {city_b} tied with {days_label(count_a)} each."
    leader, trailer = (city_a, city_b) if count_a > count_b else (city_b, city_a)
    return (
        f"{leader} had more qualifying days than {trailer} "
        f"({results[leader]['qualifying_days']} vs. {results[trailer]['qualifying_days']})."
    )


def build_chart(results, threshold_f, start, end):
    """Plot both cities' daily highs and return the PNG as a base64 string."""
    fig = Figure(figsize=(10, 5), layout="constrained")
    ax = fig.subplots()

    for city, data in results.items():
        dates = [date.fromisoformat(day) for day in data["dates"]]
        # Missing highs become NaN so Matplotlib leaves a gap instead of failing.
        highs = [math.nan if high is None else high for high in data["daily_highs_f"]]
        ax.plot(dates, highs, marker="o", markersize=3, label=city)

    ax.axhline(threshold_f, color="black", linestyle="--", linewidth=1,
               label=f"Threshold ({format_threshold(threshold_f)}°F)")

    locator = AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    # The title already shows the full date range, so hide the corner offset label.
    ax.xaxis.set_major_formatter(ConciseDateFormatter(locator, show_offset=False))
    ax.set_title(f"Daily High Temperatures, {start:%b %d, %Y} to {end:%b %d, %Y}")
    ax.set_xlabel("Date")
    ax.set_ylabel("Daily high temperature (°F)")
    ax.grid(alpha=0.3)
    ax.legend()

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=100)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


@app.template_filter("threshold")
def format_threshold(value):
    """Threshold text that converts back to exactly the same number (100.0 -> "100")."""
    return str(int(value)) if value.is_integer() else repr(value)


def run_comparison(form):
    """Validate the inputs and run the comparison.

    Returns (error_message, None) or (None, result). result["inputs"] holds the
    exact cities, dates, and threshold used for the chart, so they can be saved.
    """
    error, inputs = validate_form(form)
    if error:
        return error, None

    start, end, threshold_f = inputs
    city_a, city_b = form["city_a"], form["city_b"]
    try:
        results = compare_city_temperatures(
            city_a, city_b, start.isoformat(), end.isoformat(), threshold_f
        )
    except WeatherServiceError as exc:
        return (
            "Weather data could not be loaded right now. "
            f"Please try again in a moment. (Details: {exc})"
        ), None
    except ValueError as exc:
        return str(exc), None

    return None, {
        "cities": results,
        "threshold_label": f"{format_threshold(threshold_f)}°F",
        "summary": comparison_sentence(city_a, city_b, results),
        "chart": build_chart(results, threshold_f, start, end),
        "inputs": {
            "city_a": city_a,
            "city_b": city_b,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "threshold_f": format_threshold(threshold_f),
        },
    }


class SaveComparisonForm(FlaskForm):
    city_a = HiddenField()
    city_b = HiddenField()
    start_date = HiddenField()
    end_date = HiddenField()
    threshold_f = HiddenField()
    submit = SubmitField("Save comparison")


def render_dashboard(form, error=None, result=None, reopened=False):
    save_form = None
    if result and g.user and not reopened:
        save_form = SaveComparisonForm(formdata=None, data=result["inputs"])
    return render_template(
        "index.html",
        cities=list(CITY_COORDINATES),
        form=form,
        error=error,
        result=result,
        save_form=save_form,
        reopened=reopened,
    )


@app.route("/", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        form = {key: request.form.get(key, "").strip() for key in DEFAULT_FORM}
        error, result = run_comparison(form)
        return render_dashboard(form, error, result)
    return render_dashboard(dict(DEFAULT_FORM))


@app.route("/comparisons/save", methods=["POST"])
@login_required
def save_comparison():
    save_form = SaveComparisonForm()
    if not save_form.validate_on_submit():
        flash(CSRF_ERROR, "error")
        return redirect(url_for("index"))

    # Re-check the submitted values; hidden fields can be edited in the browser.
    form = {key: (save_form[key].data or "").strip() for key in DEFAULT_FORM}
    error, inputs = validate_form(form)
    if error:
        flash(f"That comparison couldn't be saved. {error}", "error")
        return redirect(url_for("index"))

    start, end, threshold_f = inputs
    db = get_db()
    try:
        db.execute(
            "INSERT INTO saved_comparisons"
            " (user_id, city_a, city_b, start_date, end_date, threshold_f)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (session["user_id"], form["city_a"], form["city_b"],
             start.isoformat(), end.isoformat(), threshold_f),
        )
        db.commit()
    except sqlite3.IntegrityError:
        flash("You've already saved that comparison.", "success")
    else:
        flash("Comparison saved.", "success")
    return redirect(url_for("my_comparisons"))


@app.route("/comparisons")
@login_required
def my_comparisons():
    comparisons = get_db().execute(
        "SELECT id, city_a, city_b, start_date, end_date, threshold_f"
        " FROM saved_comparisons WHERE user_id = ? ORDER BY id DESC",
        (session["user_id"],),
    ).fetchall()
    return render_template("my_comparisons.html", comparisons=comparisons)


@app.route("/comparisons/<int:comparison_id>")
@login_required
def reopen_comparison(comparison_id):
    # Matching on user_id too means other users' comparisons look like they don't exist.
    saved = get_db().execute(
        "SELECT city_a, city_b, start_date, end_date, threshold_f"
        " FROM saved_comparisons WHERE id = ? AND user_id = ?",
        (comparison_id, session["user_id"]),
    ).fetchone()
    if saved is None:
        abort(404)

    form = {
        "city_a": saved["city_a"],
        "city_b": saved["city_b"],
        "start_date": saved["start_date"],
        "end_date": saved["end_date"],
        "threshold_f": format_threshold(saved["threshold_f"]),
    }
    error, result = run_comparison(form)
    return render_dashboard(form, error, result, reopened=True)


if __name__ == "__main__":
    app.run(debug=True)
