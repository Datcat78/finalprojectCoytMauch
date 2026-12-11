"""Offline tests for weather_service.compare_city_temperatures.

Open-Meteo is replaced with mock responses, so no internet access is needed.
Run from the project folder:

    python -m unittest -v
"""

import unittest
from unittest import mock

import requests

import weather_service
from weather_service import CITY_COORDINATES, WeatherServiceError, compare_city_temperatures

JULY_1_TO_4_2023 = ["2023-07-01", "2023-07-02", "2023-07-03", "2023-07-04"]


def open_meteo_response(dates, highs):
    """A successful Open-Meteo archive response with the given daily highs."""
    response = mock.Mock(spec=requests.Response)
    response.ok = True
    response.status_code = 200
    response.json.return_value = {"daily": {"time": dates, "temperature_2m_max": highs}}
    return response


def fake_open_meteo(dates, highs_by_city):
    """A stand-in for requests.get that answers with each city's highs, matched by latitude."""
    city_by_latitude = {coords["latitude"]: city for city, coords in CITY_COORDINATES.items()}

    def fake_get(url, params, timeout):
        city = city_by_latitude[params["latitude"]]
        return open_meteo_response(dates, highs_by_city[city])

    return fake_get


class CompareCityTemperaturesTest(unittest.TestCase):
    def test_counts_qualifying_days_and_days_with_data(self):
        fake_get = fake_open_meteo(JULY_1_TO_4_2023, {
            "Hays": [99.9, 100.0, 101.0, None],
            "Salina": [98.0, 99.0, 99.9, 97.0],
        })

        with mock.patch("weather_service.requests.get", side_effect=fake_get) as mock_get:
            results = compare_city_temperatures("Hays", "Salina", "2023-07-01", "2023-07-04", 100)

        # 100.0 counts because the threshold is inclusive; the None day is skipped.
        self.assertEqual(results["Hays"]["qualifying_days"], 2)
        self.assertEqual(results["Hays"]["days_with_data"], 3)
        self.assertEqual(results["Salina"]["qualifying_days"], 0)
        self.assertEqual(results["Salina"]["days_with_data"], 4)

        # The missing high is still returned as None alongside its date.
        self.assertEqual(results["Hays"]["dates"], JULY_1_TO_4_2023)
        self.assertEqual(results["Hays"]["daily_highs_f"], [99.9, 100.0, 101.0, None])

        # One request per city, asking for the chosen dates in Fahrenheit with a timeout.
        self.assertEqual(mock_get.call_count, 2)
        for call in mock_get.call_args_list:
            params = call.kwargs["params"]
            self.assertEqual((params["start_date"], params["end_date"]), ("2023-07-01", "2023-07-04"))
            self.assertEqual(params["temperature_unit"], "fahrenheit")
            self.assertEqual(call.kwargs["timeout"], weather_service.REQUEST_TIMEOUT_SECONDS)

    def test_timeout_reports_clear_failure(self):
        # No message on the fake exception, so "timed out" must come from the weather service.
        with mock.patch("weather_service.requests.get", side_effect=requests.Timeout()):
            with self.assertRaises(WeatherServiceError) as caught:
                compare_city_temperatures("Hays", "Salina", "2023-07-01", "2023-07-04", 100)

        message = str(caught.exception)
        self.assertIn("timed out", message)
        self.assertIn("Hays", message)
        self.assertIsInstance(caught.exception.__cause__, requests.Timeout)


if __name__ == "__main__":
    unittest.main()
