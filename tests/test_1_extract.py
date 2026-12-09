"""Required test case 1, Extraction: a known input produces the expected records and fields."""

import pytest

from airports_etl.extract import AIRPORT_COLUMNS, extract, extract_airports


def test_extract_reads_all_10_records_with_expected_fields(airports_csv, countries_csv):
    """Input: the 10-row fixture. Expected: 10 airport rows, 3 country rows, all required columns, values as text."""
    airports, countries = extract(airports_csv, countries_csv)

    assert len(airports) == 10
    assert len(countries) == 3
    assert set(AIRPORT_COLUMNS) <= set(airports.columns)
    first = airports.iloc[0]
    assert first["ident"] == "BIKF"
    assert first["name"] == "Keflavik International Airport"
    assert first["latitude_deg"] == "63.985001"  # text, not yet a number
    assert first["municipality"] == "Reykjavík"  # UTF-8 accents survive


def test_extract_keeps_the_code_NA_as_text(airports_csv, countries_csv):
    """Input: Namibia ("NA") and a country on continent "NA". Expected: both stay "NA", not missing values."""
    airports, countries = extract(airports_csv, countries_csv)

    assert airports.loc[airports["ident"] == "FYWH", "iso_country"].item() == "NA"
    assert countries.loc[countries["code"] == "NA", "name"].item() == "Namibia"
    assert countries.loc[countries["code"] == "US", "continent"].item() == "NA"
    assert airports.isna().sum().sum() == 0  # blanks are empty strings, never NaN


def test_extract_blank_cells_are_empty_strings(airports_csv):
    """Input: FYXX has blank elevation_ft and scheduled_service. Expected: both read as ""."""
    airports = extract_airports(airports_csv)
    farm_strip = airports[airports["ident"] == "FYXX"].iloc[0]

    assert farm_strip["elevation_ft"] == ""
    assert farm_strip["scheduled_service"] == ""


def test_extract_rejects_a_file_without_required_columns(tmp_path):
    """Input: a CSV without iso_country. Expected: a ValueError that names the missing column."""
    bad_file = tmp_path / "airports.csv"
    bad_file.write_text("id,ident,type,name\n1,TEST,small_airport,Test\n", encoding="utf-8")

    with pytest.raises(ValueError, match="iso_country"):
        extract_airports(bad_file)
