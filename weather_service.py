"""Fetch and compare daily high temperatures for Kansas cities.

Data comes from the Open-Meteo Historical Weather (archive) API.
"""

import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
TIMEZONE = "America/Chicago"
REQUEST_TIMEOUT_SECONDS = 15

CITY_COORDINATES = {
    "Hays": {"latitude": 38.8792, "longitude": -99.3268},
    "Salina": {"latitude": 38.8403, "longitude": -97.6114},
    "Wichita": {"latitude": 37.6872, "longitude": -97.3301},
    "Dodge City": {"latitude": 37.7528, "longitude": -100.0171},
}


class WeatherServiceError(Exception):
    """Raised when weather data cannot be retrieved from Open-Meteo."""


def _error_reason(response):
    """Pull Open-Meteo's error message out of a failed response, if it sent one."""
    try:
        return response.json().get("reason", response.reason)
    except (ValueError, AttributeError):
        return response.reason


def fetch_daily_highs(city, start_date, end_date):
    """Return (dates, daily_highs_f) for one city.

    Dates are "YYYY-MM-DD" strings. Days with no recorded high stay None.
    """
    coords = CITY_COORDINATES[city]
    params = {
        "latitude": coords["latitude"],
        "longitude": coords["longitude"],
        "start_date": start_date,
        "end_date": end_date,
        "daily": "temperature_2m_max",
        "temperature_unit": "fahrenheit",
        "timezone": TIMEZONE,
    }

    try:
        response = requests.get(ARCHIVE_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.Timeout as exc:
        raise WeatherServiceError(
            f"The Open-Meteo request for {city} timed out after "
            f"{REQUEST_TIMEOUT_SECONDS} seconds."
        ) from exc
    except requests.RequestException as exc:
        raise WeatherServiceError(f"Could not reach Open-Meteo for {city}: {exc}") from exc

    if not response.ok:
        raise WeatherServiceError(
            f"Open-Meteo returned HTTP {response.status_code} for {city}: "
            f"{_error_reason(response)}"
        )

    try:
        daily = response.json()["daily"]
        dates = daily["time"]
        highs = daily["temperature_2m_max"]
    except (ValueError, KeyError, TypeError) as exc:
        raise WeatherServiceError(
            f"Open-Meteo returned an unexpected response for {city}."
        ) from exc

    return dates, highs


def compare_city_temperatures(city_a, city_b, start_date, end_date, threshold_f):
    """Compare daily highs for two Kansas cities over a date range.

    start_date and end_date are "YYYY-MM-DD" strings. A day qualifies when its
    high is greater than or equal to threshold_f. Missing highs are kept as None
    in daily_highs_f and skipped in both counts.

    Returns a dictionary keyed by city name:
        {
            "Hays": {
                "dates": [...],
                "daily_highs_f": [...],
                "qualifying_days": int,
                "days_with_data": int,
            },
            ...
        }

    Raises ValueError for an unknown or repeated city, and WeatherServiceError
    if the API request fails.
    """
    for city in (city_a, city_b):
        if city not in CITY_COORDINATES:
            known = ", ".join(CITY_COORDINATES)
            raise ValueError(f"Unknown city '{city}'. Choose from: {known}.")
    if city_a == city_b:
        raise ValueError("Choose two different cities to compare.")

    results = {}
    for city in (city_a, city_b):
        dates, highs = fetch_daily_highs(city, start_date, end_date)
        recorded = [high for high in highs if high is not None]
        results[city] = {
            "dates": dates,
            "daily_highs_f": highs,
            "qualifying_days": sum(1 for high in recorded if high >= threshold_f),
            "days_with_data": len(recorded),
        }
    return results
