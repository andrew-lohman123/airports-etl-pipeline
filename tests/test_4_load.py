"""Required test case 4, Loading: the saved files and database tables contain the expected fields and values."""

import json
import sqlite3

import pandas as pd
import pytest

from airports_etl.extract import extract
from airports_etl.load import database_url_from_env, load_database, load_files, write_json
from airports_etl.transform import CLEAN_COLUMNS, REJECTED_COLUMNS, SUMMARY_COLUMNS, transform


@pytest.fixture
def fixture_result(airports_csv, countries_csv):
    """The transform result for the 10-row fixture."""
    airports, countries = extract(airports_csv, countries_csv)
    return transform(airports, countries)


def read_text_csv(path):
    """Read a CSV file back exactly as text, like a person opening it would see it."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def test_load_files_writes_the_three_csv_files_with_expected_fields_and_values(fixture_result, tmp_path):
    """Input: the fixture result. Expected: 3 files with the documented columns and these values."""
    paths = load_files(fixture_result, tmp_path)

    summary = read_text_csv(paths["summary"])
    clean = read_text_csv(paths["airports"])
    rejected = read_text_csv(paths["rejected"])

    assert list(summary.columns) == SUMMARY_COLUMNS
    assert list(clean.columns) == CLEAN_COLUMNS
    assert list(rejected.columns) == REJECTED_COLUMNS
    assert summary.iloc[0].tolist() == ["NA", "Namibia", "AF", "3", "1", "1", "1", "2", "1709.2", "1719.1"]
    assert len(clean) == 5
    bikf = clean[clean["ident"] == "BIKF"].iloc[0]
    assert (bikf["elevation_ft"], bikf["elevation_m"], bikf["country_name"], bikf["scheduled_service"]) == (
        "171",
        "52.1",
        "Iceland",
        "True",
    )
    fyxx = clean[clean["ident"] == "FYXX"].iloc[0]
    assert (fyxx["elevation_ft"], fyxx["elevation_m"]) == ("", "")  # missing values are written as blanks
    assert rejected["reason"].tolist() == [
        "invalid_latitude",
        "missing_name; invalid_elevation; invalid_scheduled_service",
        "unknown_country",
    ]


def test_write_json_round_trip(tmp_path):
    """Input: a small dictionary. Expected: the JSON file reads back as the same dictionary."""
    data = {"records": {"airports_read": 10}, "database": {"loaded": False}}

    write_json(data, tmp_path / "metrics.json")

    assert json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8")) == data


def test_load_database_creates_tables_with_expected_rows_and_values(fixture_result, tmp_path):
    """Input: the fixture result, loaded into an SQLite file (same code path as MySQL).

    Expected: 2 summary rows and 5 airport rows; Namibia has 3 airports.
    """
    database_file = tmp_path / "airports.db"
    tables = {"airports_by_country": fixture_result.summary, "airports_clean": fixture_result.airports}

    row_counts = load_database(tables, f"sqlite:///{database_file}")

    assert row_counts == {"airports_by_country": 2, "airports_clean": 5}
    with sqlite3.connect(database_file) as connection:
        namibia = connection.execute(
            "SELECT country_name, total_airports, mean_elevation_m FROM airports_by_country WHERE country_code = 'NA'"
        ).fetchone()
        missing_elevation = connection.execute(
            "SELECT elevation_m FROM airports_clean WHERE ident = 'FYXX'"
        ).fetchone()
    assert namibia == ("Namibia", 3, 1709.2)
    assert missing_elevation == (None,)  # a missing value becomes NULL


def test_load_database_replaces_tables_on_a_second_run(fixture_result, tmp_path):
    """Input: the same load run twice. Expected: still 5 airport rows, not 10."""
    database_url = f"sqlite:///{tmp_path / 'airports.db'}"
    tables = {"airports_clean": fixture_result.airports}

    load_database(tables, database_url)
    row_counts = load_database(tables, database_url)

    assert row_counts == {"airports_clean": 5}


def test_database_url_is_built_from_environment_variables():
    """Input: the Class 04 variables. Expected: a MySQL URL for that host and database; the password is hidden in logs."""
    environ = {"DBHOST": "db.example.org", "DBUSER": "etl", "DBPASS": "not-a-real-password", "DBNAME": "airports"}

    url = database_url_from_env(environ)

    assert url.drivername == "mysql+pymysql"
    assert (url.host, url.port, url.database, url.username) == ("db.example.org", 3306, "airports", "etl")
    assert "not-a-real-password" not in url.render_as_string(hide_password=True)


def test_database_load_is_skipped_without_dbhost_and_fails_clearly_when_incomplete():
    """Input: no DBHOST, then DBHOST alone. Expected: None (skip), then a ValueError naming the missing variables."""
    assert database_url_from_env({}) is None

    with pytest.raises(ValueError, match="DBUSER, DBPASS, DBNAME"):
        database_url_from_env({"DBHOST": "db.example.org"})
