"""Local MCP server for the Kansas Weather Data Dashboard.

Exposes one tool, compare_city_temperatures, that wraps the dashboard's
weather service. Run `python mcp_server.py` to serve it over stdio.
"""

import asyncio
from datetime import date
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field
# Pydantic (used by FastMCP for the output schema) requires typing_extensions.TypedDict
# instead of typing.TypedDict on Python versions before 3.12.
from typing_extensions import TypedDict

from weather_service import CITY_COORDINATES
from weather_service import compare_city_temperatures as compare_weather

# Built from weather_service so the tool always offers the same cities as the dashboard.
CityName = Literal[tuple(CITY_COORDINATES)]

TOOL_DESCRIPTION = (
    "Compare daily high temperatures for two Kansas cities using Open-Meteo historical weather data. "
    f"Supported cities: {', '.join(CITY_COORDINATES)}. "
    "start_date and end_date use YYYY-MM-DD format, and both days are included in the range. "
    "threshold_f is in degrees Fahrenheit and is inclusive: a day qualifies when its high is "
    "greater than or equal to threshold_f. "
    "Returns the selected dates and threshold, plus each city's qualifying_days and "
    "days_with_data (days that had a recorded high; days with missing data are not counted)."
)


class CityCounts(TypedDict):
    qualifying_days: int
    days_with_data: int


class ComparisonSummary(TypedDict):
    start_date: str
    end_date: str
    threshold_f: float
    cities: dict[str, CityCounts]


mcp = FastMCP("kansas-weather")


@mcp.tool(
    name="compare_city_temperatures",
    title="Compare Kansas city temperatures",
    description=TOOL_DESCRIPTION,
    annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True),
)
async def compare_city_temperatures(
    city_a: Annotated[CityName, Field(description="First city to compare.")],
    city_b: Annotated[CityName, Field(description="Second city to compare. Must differ from city_a.")],
    start_date: Annotated[date, Field(description="First day of the range, as YYYY-MM-DD.")],
    end_date: Annotated[date, Field(description="Last day of the range (included), as YYYY-MM-DD.")],
    threshold_f: Annotated[
        float,
        Field(allow_inf_nan=False, description="Inclusive threshold in °F: a day qualifies when its high >= threshold_f."),
    ],
) -> ComparisonSummary:
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date.")

    # The weather service uses blocking HTTP requests, so run it in a worker
    # thread to keep the server responsive while Open-Meteo answers.
    results = await asyncio.to_thread(
        compare_weather,
        city_a,
        city_b,
        start_date.isoformat(),
        end_date.isoformat(),
        threshold_f,
    )

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "threshold_f": threshold_f,
        "cities": {
            city: {
                "qualifying_days": data["qualifying_days"],
                "days_with_data": data["days_with_data"],
            }
            for city, data in results.items()
        },
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
