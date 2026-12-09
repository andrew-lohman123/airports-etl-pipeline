"""Shared test inputs.

tests/fixtures/airports_small.csv has 10 made-up rows in the OurAirports format. What
the pipeline must do with each row (the expected values in the tests follow from this):

| id | ident | what is special                           | expected outcome                 |
| -- | ----- | ----------------------------------------- | -------------------------------- |
| 1  | BIKF  | large airport, 171 ft                     | kept, 52.1 m                     |
| 2  | BIRK  | medium airport, 60 ft                     | kept, 18.3 m                     |
| 3  | FYWH  | large airport in Namibia ("NA"), 5640 ft  | kept, 1719.1 m                   |
| 4  | FYWE  | medium airport in Namibia, 5575 ft        | kept, 1699.3 m                   |
| 5  | FYXX  | country " na ", blank elevation and       | kept: country NA, elevation      |
|    |       | blank scheduled_service                   | missing, scheduled_service False |
| 6  | BIXX  | closed airport                            | excluded by type                 |
| 2  | BIRK  | id 2 again, name "(second copy)"          | removed: the first id 2 is kept  |
| 7  | QQ01  | country QQ is not in countries_small.csv  | rejected: unknown_country        |
| 8  | XX02  | latitude 95                               | rejected: invalid_latitude       |
| 9  | XX03  | no name, elevation "abc", service "maybe" | rejected with all three reasons  |
"""

from pathlib import Path

import pandas as pd
import pytest

TESTS_DIR = Path(__file__).resolve().parent
REPO_DIR = TESTS_DIR.parent


@pytest.fixture
def airports_csv():
    """Path to the small airports file described above."""
    return TESTS_DIR / "fixtures" / "airports_small.csv"


@pytest.fixture
def countries_csv():
    """Path to the small countries file: Iceland (IS), Namibia (NA), United States (US, continent NA)."""
    return TESTS_DIR / "fixtures" / "countries_small.csv"


@pytest.fixture
def make_airport():
    """Return a function that builds a one-row airports table from a valid row plus changes."""

    def build(**changes):
        row = {
            "id": "100",
            "ident": "TEST",
            "type": "small_airport",
            "name": "Test Airport",
            "latitude_deg": "64.0",
            "longitude_deg": "-21.0",
            "elevation_ft": "100",
            "continent": "EU",
            "iso_country": "IS",
            "iso_region": "IS-1",
            "municipality": "Test",
            "scheduled_service": "no",
            "iata_code": "",
        }
        row.update(changes)
        return pd.DataFrame([row], dtype=str)

    return build


@pytest.fixture
def countries_table():
    """The countries table as the extract stage returns it."""
    return pd.DataFrame(
        {"code": ["IS", "NA", "US"], "name": ["Iceland", "Namibia", "United States"], "continent": ["EU", "AF", "NA"]},
        dtype=str,
    )
