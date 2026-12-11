# Kansas Weather Data Dashboard

**Author:** Coyt Mauch
**Course:** INF601 final project

## Project Purpose

The Kansas Weather Data Dashboard is a Flask web app for comparing daily high temperatures in two Kansas cities. You pick two cities, a date range, and a temperature threshold in Fahrenheit. The app then shows:

- a tile for each city showing its number of **qualifying days** in large type (days whose high was **greater than or equal to** the threshold) and its **days with data** (days with a recorded high),
- a summary banner saying which city had more qualifying days, or that they tied, with the leading city's tile highlighted in light blue, and
- a Matplotlib line chart of both cities' daily highs, with a dashed line at the threshold and the area above it shaded.

Anyone can run comparisons. Users who register and log in can also save comparisons and reopen them later. The same comparison is available to AI assistants through a local MCP tool.

## Supported Cities

| City       | Latitude | Longitude |
|------------|---------:|----------:|
| Hays       |  38.8792 |  -99.3268 |
| Salina     |  38.8403 |  -97.6114 |
| Wichita    |  37.6872 |  -97.3301 |
| Dodge City |  37.7528 | -100.0171 |

The coordinates are stored in `CITY_COORDINATES` in `weather_service.py`. The website's dropdowns and the MCP tool both read from that dictionary.

## How It Fits Together

```
Browser ──> Flask (app.py, auth.py) ──┬──> SQLite: instance/weather.db
                                      ├──> Matplotlib chart (in-memory PNG)
                                      └──> weather_service.py ──> Open-Meteo Historical Weather API
                                                   ▲
Claude Code ──stdio──> mcp_server.py (FastMCP) ────┘
```

- **Open-Meteo:** `weather_service.py` uses `requests` to call `https://archive-api.open-meteo.com/v1/archive`. It asks for `temperature_2m_max` in Fahrenheit, using the `America/Chicago` timezone. Each request has a 15-second timeout. `compare_city_temperatures()` returns, for each city, the dates, the daily highs (missing values stay `None`), `qualifying_days`, and `days_with_data`.
- **Flask:** `app.py` runs the dashboard form. It checks the inputs and calls `compare_city_temperatures()`. It then shows the results and handles saving, listing, and reopening comparisons. `auth.py` handles registration, login, and logout using Flask sessions.
  - Passwords are hashed with Werkzeug.
  - The account forms and the Save button are protected with CSRF tokens from Flask-WTF.
  - Logout is a POST request.
- **Matplotlib:** `app.py` draws the chart in memory for every comparison. The PNG is embedded straight into the page, so no image files are written. The chart is styled to match the site:
  - the two cities are drawn as black and gray lines,
  - the threshold is a blue dashed line, and
  - the area above the threshold (where days qualify) is shaded light blue.
- **Styling:** every page uses the shared header and footer from `templates/base.html`, and all styles live in one hand-written stylesheet, `static/style.css`. There's no CSS framework or CDN. The look is a black-and-white, weather-broadcast style:
  - a black header bar,
  - white cards,
  - a light-blue accent, and
  - Helvetica Neue (Macs show it; Windows shows Arial in its place).
  
  Light blue always marks qualifying days and the threshold. The layout stacks into one column on phones.
- **SQLite:** `db.py` uses Python's built-in `sqlite3` module and `instance/weather.db`. On startup it creates any missing tables and keeps existing data. The two tables are:
  - `users`: id, unique username (case-insensitive), and password hash.
  - `saved_comparisons`: linked to a user ID, with the two cities, the dates, and the threshold.
  
  All queries are parameterized. Saved comparisons are always looked up with the logged-in user's ID from the session, so users can only list or reopen their own.
- **MCP tool:** `mcp_server.py` uses FastMCP from the official MCP Python SDK. It exposes one tool, `compare_city_temperatures`, over stdio. The tool calls the same weather service function and returns the selected dates and threshold, plus `qualifying_days` and `days_with_data` for each city.

### Project files

| Path | What it does |
|------|--------------|
| `app.py` | Flask app setup, dashboard, chart, saved comparisons |
| `auth.py` | Registration, login, logout, `login_required` |
| `db.py` | SQLite connection and table creation |
| `weather_service.py` | Open-Meteo requests and day counting |
| `mcp_server.py` | MCP server with the `compare_city_temperatures` tool |
| `templates/` | Jinja HTML templates; `base.html` holds the shared header and footer |
| `static/style.css` | The site's stylesheet |
| `tests/test_weather_service.py` | Offline tests for the weather service |
| `requirements.txt` | Python dependencies |
| `instance/` | Created on first run, Git-ignored: `secret_key` and `weather.db` |

## Requirements

- Windows with PowerShell
- Python 3.10 or newer (the MCP SDK requires 3.10+; I developed and tested with Python 3.13)
- Internet access for live weather data (the offline tests don't need it)
- [Claude Code](https://claude.com/claude-code), only for the MCP demo

`requirements.txt` installs Flask, Flask-WTF, requests, Matplotlib, and `mcp>=1.30,<2`. The MCP SDK is pinned below version 2 because FastMCP is part of the 1.x SDK; version 2 renamed it to `MCPServer`.

## Setup (Windows PowerShell)

Run these from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If activation fails with "running scripts is disabled on this system", allow scripts for this PowerShell window only and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Start the Website

With the virtual environment active:

```powershell
python app.py
```

Open http://127.0.0.1:5000 in a browser. Press `Ctrl+C` in PowerShell to stop the server.

The first start creates the `instance/` folder with a random Flask secret key (`instance/secret_key`) and the SQLite database (`instance/weather.db`). Later starts reuse both, so accounts, saved comparisons, and logins are kept across restarts.

## Using the Dashboard

### Compare two cities (no account needed)

1. The form opens with Hays, Salina, July 1–31, 2023, and 100°F filled in.
2. Choose a first city and a second city, a start date, an end date, and a threshold.
3. Click **Compare**. The results appear below the form, and your selections stay filled in:
   - **City tiles:** each city's tile shows its qualifying days in large type and its days with data. The city with more qualifying days gets a light-blue header and a "More qualifying days" badge. Ties get no highlight.
   - **Summary banner:** a black banner states which city had more qualifying days, or that they tied.
   - **Chart:** the chart of daily highs appears below the banner.

The app shows a message instead of results if both cities are the same, if the end date is before the start date, or if the Open-Meteo request fails.

### Register and log in

1. Click **Register** in the navigation bar.
2. Choose a username of 3–30 letters, numbers, or underscores. Usernames are unique and not case-sensitive, so "Coyt" and "coyt" are the same account. Enter a password of at least 8 characters twice, then click **Register**.
3. You are taken to the login page. Enter the same username and password and click **Log in**.
4. The navigation bar now shows **Logged in as *your name***, a **My comparisons** link, and a **Log out** button.

Trying to register a username that already exists, or entering a wrong password, shows a message explaining what to fix.

### Save a comparison

1. While logged in, run a comparison and click **Compare**.
2. If it succeeds, a **Save comparison** button appears next to the summary banner (below it on a phone). Click it.
3. You are taken to **My comparisons**, where the new entry is listed. The app saves the exact cities, dates, and threshold used for the chart you saw. Saving the same comparison twice doesn't create a duplicate.

### Reopen a saved comparison

1. Click **My comparisons** in the navigation bar. Each row shows both cities, the date range, the threshold, and a **Reopen** button.
2. Click **Reopen**. The app fetches the data again through the weather service using the saved inputs, and redraws the dashboard with the form filled in.

Each user sees only their own saved comparisons. Opening another user's comparison by its URL returns "Not Found".

### Log out

Click **Log out** in the navigation bar. You can keep using the dashboard as a visitor.

## Example: July 2023

When I ran the default comparison (Hays vs. Salina, 2023-07-01 to 2023-07-31, threshold 100°F), I got:

| City   | Qualifying days (high ≥ 100°F) | Days with data |
|--------|-------------------------------:|---------------:|
| Hays   | 3                              | 31             |
| Salina | 5                              | 31             |

The dashboard summed this up as "Salina had more qualifying days than Hays (5 vs. 3)." With these numbers, Salina's tile is the one highlighted in light blue.

## About the Weather Data

Temperatures come from the [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api). They are **historical estimates, not thermometer readings from a weather station**. Open-Meteo builds its historical data from weather reanalysis models (ERA5, ERA5-Land, and ECMWF IFS). Each city's value is the model's estimate for the grid cell nearest its coordinates.

Because of this, the numbers can differ from official National Weather Service station records for the same day. Open-Meteo calculates each daily high from hourly values; this app asks for those days in Kansas local time (`America/Chicago`).

The most recent days can be missing or incomplete, because some of Open-Meteo's reanalysis sources are updated with about a 5-day delay. Days without a high are left out of both counts, so a date range that ends near today can show fewer days with data.

No API key is needed. Weather data is provided by [Open-Meteo.com](https://open-meteo.com/).

## Run the Offline Tests

With the virtual environment active, from the project folder:

```powershell
python -m unittest discover -s tests -v
```

The tests in `tests/test_weather_service.py` use `unittest` and `unittest.mock` to replace the Open-Meteo HTTP responses, so they run the real comparison code without internet access. They check that:

- **Counting:** for July 1–4, 2023, at 100°F, Hays (99.9, 100.0, 101.0, missing) has 2 qualifying days and 3 days with data. Salina (98.0, 99.0, 99.9, 97.0) has 0 qualifying days and 4 days with data.
- **Timeouts:** a simulated request timeout raises a `WeatherServiceError` with a clear "timed out" message.

## MCP Tool in Claude Code

`mcp_server.py` runs a local MCP server over stdio with one tool, `compare_city_temperatures`.

| Input | Type | Notes |
|-------|------|-------|
| `city_a` | string | One of Hays, Salina, Wichita, Dodge City |
| `city_b` | string | One of the same cities, different from `city_a` |
| `start_date` | string | `YYYY-MM-DD` |
| `end_date` | string | `YYYY-MM-DD`, on or after `start_date`; both days are included |
| `threshold_f` | number | Degrees Fahrenheit; a day qualifies when its high is ≥ `threshold_f` |

It returns `start_date`, `end_date`, `threshold_f`, and, for each city, `qualifying_days` and `days_with_data`.

### Register the server

Complete the [Setup](#setup-windows-powershell) steps first, so that `.venv` exists and the requirements are installed. Then run this from the project folder in PowerShell:

```powershell
claude mcp add kansas-weather -- (Resolve-Path .\.venv\Scripts\python.exe).Path (Resolve-Path .\mcp_server.py).Path
```

`Resolve-Path` turns the relative paths into full paths for your own checkout. That way Claude Code always starts the server with this project's virtual environment, whatever folder it launches from. The server is registered in Claude Code's default local scope, which means only for this project folder. It is saved in your Claude Code settings, not in the repository.

Check that Claude Code can start it:

```powershell
claude mcp list
claude mcp get kansas-weather
```

`kansas-weather` should show as connected.

### Demo

From the project folder, ask Claude Code to use the tool in one command:

```powershell
claude -p "Use the kansas-weather compare_city_temperatures tool to compare Hays and Salina from 2023-07-01 to 2023-07-31 with a threshold of 100 degrees Fahrenheit. Report each city's qualifying_days and days_with_data." --allowedTools "mcp__kansas-weather__compare_city_temperatures"
```

`--allowedTools` lets this one command call the tool without asking for permission. To try it interactively instead:

1. Run `claude` in the project folder.
2. Type `/mcp` to see that `kansas-weather` is connected.
3. Ask: *Compare Hays and Salina from 2023-07-01 to 2023-07-31 at 100°F using the compare_city_temperatures tool.*
4. Approve the tool call when Claude Code asks.

The tool should report the same counts as the website: Hays 3 qualifying days out of 31, and Salina 5 out of 31.

To unregister the server later:

```powershell
claude mcp remove kansas-weather
```

## AI Usage

I used AI tools on this project. I reviewed, tested, and committed every change myself.

**Claude Code: implementation and tests.** For each milestone, I gave Claude Code the requirements. It read the existing files and implemented the feature:

- the Flask app and templates
- `weather_service.py`
- the Matplotlib chart
- SQLite accounts with CSRF-protected forms
- saved comparisons with ownership checks
- the FastMCP server
- the offline `unittest` tests
- the website's visual design: `static/style.css`, the restyled templates, and the matching chart style

It also wrote this README from the project files. While it worked, Claude Code ran its own automated checks with mocked Open-Meteo data rather than the live API. For the redesign, it also took screenshots of the pages in a headless browser. Some issues it found and fixed:

- **MCP SDK version:** version 2 of the MCP SDK no longer includes FastMCP, so it pinned `mcp>=1.30,<2`.
- **Timeout test:** its first version could have passed even without the timeout handling, so it tightened the test.
- **Chart colors:** the first redesign drew one city's line in blue while blue also marked the leading city's tile. It switched the city lines to black and gray so blue means the same thing everywhere.

**How I checked the work myself:** I ran and tested each milestone on my own computer before committing it.

- **Website:** I ran `python app.py` and used the dashboard in my browser. That included the live July 2023 Hays vs. Salina comparison shown above. I also checked registering, logging in and out, saving a comparison, and reopening it from My comparisons.
- **MCP tool:** I registered `mcp_server.py` in Claude Code and called the `compare_city_temperatures` tool.
