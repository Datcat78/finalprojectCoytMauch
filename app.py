import base64
import io
import math
import os
import secrets
from datetime import date

from flask import Flask, render_template, request
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure

from auth import bp as auth_bp
from db import init_db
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
               label=f"Threshold ({threshold_f:g}°F)")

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


@app.route("/", methods=["GET", "POST"])
def index():
    form = dict(DEFAULT_FORM)
    error = None
    result = None

    if request.method == "POST":
        form = {key: request.form.get(key, "").strip() for key in DEFAULT_FORM}
        error, inputs = validate_form(form)

        if inputs:
            start, end, threshold_f = inputs
            city_a, city_b = form["city_a"], form["city_b"]
            try:
                results = compare_city_temperatures(
                    city_a, city_b, start.isoformat(), end.isoformat(), threshold_f
                )
            except WeatherServiceError as exc:
                error = (
                    "Weather data could not be loaded right now. "
                    f"Please try again in a moment. (Details: {exc})"
                )
            except ValueError as exc:
                error = str(exc)
            else:
                result = {
                    "cities": results,
                    "threshold_label": f"{threshold_f:g}°F",
                    "summary": comparison_sentence(city_a, city_b, results),
                    "chart": build_chart(results, threshold_f, start, end),
                }

    return render_template(
        "index.html",
        cities=list(CITY_COORDINATES),
        form=form,
        error=error,
        result=result,
    )


if __name__ == "__main__":
    app.run(debug=True)
