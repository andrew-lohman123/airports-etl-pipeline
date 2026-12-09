"""Required test case 3, Invalid or missing data: each problem produces the intended behavior.

Intended behavior:
- a missing required value, an out-of-range or non-numeric number, an unknown type, an
  unexpected scheduled_service value, or an unknown country code: the record is rejected,
  and the reason is written to rejected_records.csv
- a blank elevation_ft: the record is kept, and its elevation stays missing
- a blank scheduled_service: the record is kept with the default value False
"""

import pytest

from airports_etl.extract import extract
from airports_etl.transform import join_countries, transform, validate_airports


@pytest.mark.parametrize(
    ("changes", "expected_reason"),
    [
        pytest.param({"name": ""}, "missing_name", id="blank name"),
        pytest.param({"iso_country": ""}, "missing_iso_country", id="blank country"),
        pytest.param({"latitude_deg": "95.0"}, "invalid_latitude", id="latitude 95"),
        pytest.param({"latitude_deg": "north"}, "invalid_latitude", id="latitude not a number"),
        pytest.param({"longitude_deg": "-181"}, "invalid_longitude", id="longitude -181"),
        pytest.param({"elevation_ft": "high"}, "invalid_elevation", id="elevation not a number"),
        pytest.param({"elevation_ft": "99999"}, "invalid_elevation", id="elevation 99999 ft"),
        pytest.param({"type": "spaceport"}, "unknown_type", id="type spaceport"),
        pytest.param({"scheduled_service": "maybe"}, "invalid_scheduled_service", id="service maybe"),
    ],
)
def test_a_record_with_one_problem_is_rejected_with_its_reason(make_airport, changes, expected_reason):
    """Input: a valid record with one bad value. Expected: no valid rows, one rejected row with that reason."""
    valid, rejected = validate_airports(make_airport(**changes))

    assert valid.empty
    assert rejected["reason"].tolist() == [expected_reason]


def test_a_valid_record_passes_validation(make_airport):
    """Input: a record without problems. Expected: it is valid, nothing is rejected."""
    valid, rejected = validate_airports(make_airport())

    assert len(valid) == 1
    assert rejected.empty


def test_a_record_with_several_problems_lists_every_reason(make_airport):
    """Input: no name, elevation "abc", scheduled_service "maybe". Expected: all three reasons, in rule order."""
    _, rejected = validate_airports(make_airport(name="", elevation_ft="abc", scheduled_service="maybe"))

    assert rejected.loc[0, "reason"] == "missing_name; invalid_elevation; invalid_scheduled_service"


def test_an_unknown_country_code_is_rejected(make_airport, countries_table):
    """Input: iso_country "QQ", which is not in the countries table. Expected: rejected as unknown_country."""
    joined, rejected = join_countries(make_airport(iso_country="QQ"), countries_table)

    assert joined.empty
    assert rejected["reason"].tolist() == ["unknown_country"]


def test_blank_elevation_is_kept_as_missing_and_blank_service_defaults_to_false(airports_csv, countries_csv):
    """Input: FYXX with blank elevation_ft and blank scheduled_service. Expected: kept, elevation missing, False."""
    airports, countries = extract(airports_csv, countries_csv)

    clean = transform(airports, countries).airports
    farm_strip = clean[clean["ident"] == "FYXX"]

    assert len(farm_strip) == 1
    assert farm_strip["elevation_ft"].isna().all()
    assert farm_strip["elevation_m"].isna().all()
    assert farm_strip["scheduled_service"].tolist() == [False]


def test_fixture_rejections_and_reason_counts(airports_csv, countries_csv):
    """Input: the 10-row fixture. Expected: ids 8, 9, 7 rejected; each reason counted once."""
    airports, countries = extract(airports_csv, countries_csv)

    result = transform(airports, countries)

    assert result.rejected["id"].tolist() == ["8", "9", "7"]
    assert result.rejected_by_reason == {
        "invalid_elevation": 1,
        "invalid_latitude": 1,
        "invalid_scheduled_service": 1,
        "missing_name": 1,
        "unknown_country": 1,
    }
