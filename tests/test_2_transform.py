"""Required test case 2, Transformation: the chosen transformations produce specific, correct values."""

import pandas as pd
import pytest

from airports_etl.extract import extract
from airports_etl.transform import (
    add_elevation_m,
    convert_types,
    filter_airport_types,
    join_countries,
    normalize_airports,
    remove_duplicates,
    summarize_by_country,
    transform,
)


def test_normalize_trims_spaces_and_upper_cases_country_codes(make_airport):
    """Input: iso_country " na " and type " Small_Airport ". Expected: "NA" and "small_airport"."""
    airports = make_airport(iso_country=" na ", type=" Small_Airport ")

    normalized = normalize_airports(airports)

    assert normalized.loc[0, "iso_country"] == "NA"
    assert normalized.loc[0, "type"] == "small_airport"


def test_remove_duplicates_keeps_the_first_record_of_each_id(airports_csv, countries_csv):
    """Input: 10 rows, id 2 appears twice with different names. Expected: 9 rows, the first id 2 kept."""
    airports, _ = extract(airports_csv, countries_csv)

    unique, removed = remove_duplicates(airports)

    assert removed == 1
    assert len(unique) == 9
    assert unique.loc[unique["id"] == "2", "name"].tolist() == ["Reykjavik Airport"]


def test_convert_types_gives_numbers_and_booleans(make_airport):
    """Input: text values. Expected: float coordinates, whole-number elevation, True for "yes"."""
    converted = convert_types(make_airport(latitude_deg="63.985001", elevation_ft="171", scheduled_service="yes"))

    assert converted.loc[0, "latitude_deg"] == pytest.approx(63.985001)
    assert converted.loc[0, "elevation_ft"] == 171
    assert str(converted["elevation_ft"].dtype) == "Int64"
    assert converted["scheduled_service"].tolist() == [True]


def test_add_elevation_m_converts_feet_to_meters(make_airport):
    """Input: 171 ft and 5640 ft. Expected: 52.1 m and 1719.1 m (x 0.3048, rounded to 0.1 m)."""
    airports = convert_types(pd.concat([make_airport(elevation_ft="171"), make_airport(id="101", elevation_ft="5640")]))

    with_meters = add_elevation_m(airports)

    assert with_meters["elevation_m"].tolist() == [52.1, 1719.1]


def test_join_adds_country_name_and_continent(make_airport, countries_table):
    """Input: an airport in NA (Namibia). Expected: country_name "Namibia", country_continent "AF"."""
    joined, rejected = join_countries(make_airport(iso_country="NA"), countries_table)

    assert joined.loc[0, "country_name"] == "Namibia"
    assert joined.loc[0, "country_continent"] == "AF"
    assert rejected.empty


def test_filter_keeps_only_the_chosen_types(make_airport):
    """Input: one large airport, one heliport, one closed airport. Expected: only the large airport is kept."""
    airports = pd.concat(
        [
            make_airport(id="1", type="large_airport"),
            make_airport(id="2", type="heliport"),
            make_airport(id="3", type="closed"),
        ]
    )

    kept, excluded = filter_airport_types(airports, ["large_airport"])

    assert kept["id"].tolist() == ["1"]
    assert excluded == 2


def test_filter_rejects_an_unknown_type_name(make_airport):
    """Input: keep type "airport", which OurAirports does not use. Expected: a ValueError."""
    with pytest.raises(ValueError, match="Unknown airport type"):
        filter_airport_types(make_airport(), ["airport"])


def test_summary_counts_and_elevations_per_country(airports_csv, countries_csv):
    """Input: the 10-row fixture. Expected: 2 country rows with these exact values.

    Namibia: FYWH (large, 1719.1 m), FYWE (medium, 1699.3 m), FYXX (small, no elevation)
    -> 3 airports, mean (1719.1 + 1699.3) / 2 = 1709.2 m; 2 with scheduled service.
    Iceland: BIKF (large, 52.1 m), BIRK (medium, 18.3 m) -> 2 airports, mean 35.2 m.
    """
    airports, countries = extract(airports_csv, countries_csv)

    summary = transform(airports, countries).summary

    expected = pd.DataFrame(
        {
            "country_code": ["NA", "IS"],
            "country_name": ["Namibia", "Iceland"],
            "continent": ["AF", "EU"],
            "total_airports": [3, 2],
            "large_airports": [1, 1],
            "medium_airports": [1, 1],
            "small_airports": [1, 0],
            "scheduled_service_airports": [2, 2],
            "mean_elevation_m": [1709.2, 35.2],
            "max_elevation_m": [1719.1, 52.1],
        }
    )
    pd.testing.assert_frame_equal(summary, expected, check_dtype=False)


def test_summarize_by_country_on_a_hand_made_table():
    """Input: three Icelandic airports, one with unknown elevation. Expected: mean of the two known elevations."""
    airports = pd.DataFrame(
        {
            "id": ["1", "2", "3"],
            "type": ["large_airport", "small_airport", "small_airport"],
            "iso_country": ["IS", "IS", "IS"],
            "country_name": ["Iceland"] * 3,
            "country_continent": ["EU"] * 3,
            "scheduled_service": [True, False, False],
            "elevation_m": pd.array([10.0, 20.0, None], dtype="Float64"),
        }
    )

    summary = summarize_by_country(airports)

    row = summary.iloc[0]
    assert (row["total_airports"], row["large_airports"], row["small_airports"]) == (3, 1, 2)
    assert row["scheduled_service_airports"] == 1
    assert row["mean_elevation_m"] == 15.0
    assert row["max_elevation_m"] == 20.0
