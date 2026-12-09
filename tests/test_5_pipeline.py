"""Required test case 5, Complete pipeline: extract through load on a fixed sample gives the expected final output."""

import json
from pathlib import Path

import pandas as pd

from airports_etl.load import CLEAN_FILE, METRICS_FILE, REJECTED_FILE, SUMMARY_FILE
from airports_etl.pipeline import main, run_pipeline

REPO_DIR = Path(__file__).resolve().parent.parent
EXPECTED_DIR = REPO_DIR / "expected_output"
SAMPLE_AIRPORTS = REPO_DIR / "data" / "airports.csv"
SAMPLE_COUNTRIES = REPO_DIR / "data" / "countries.csv"


def read_text_csv(path):
    """Read a CSV file as text, so that the comparison is exact and ignores line endings."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def test_complete_pipeline_on_the_fixture_writes_the_expected_summary(airports_csv, countries_csv, tmp_path):
    """Input: the 10-row fixture. Expected: exactly this summary file and these record counts."""
    metrics = run_pipeline(airports_csv, countries_csv, tmp_path)

    expected_summary = (
        "country_code,country_name,continent,total_airports,large_airports,medium_airports,"
        "small_airports,scheduled_service_airports,mean_elevation_m,max_elevation_m\n"
        "NA,Namibia,AF,3,1,1,1,2,1709.2,1719.1\n"
        "IS,Iceland,EU,2,1,1,0,2,35.2,52.1\n"
    )
    assert (tmp_path / SUMMARY_FILE).read_text(encoding="utf-8") == expected_summary
    assert metrics["records"] == {
        "airports_read": 10,
        "countries_read": 3,
        "duplicates_removed": 1,
        "rejected": 3,
        "excluded_by_type": 1,
        "airports_written": 5,
        "summary_rows_written": 2,
        "all_records_accounted_for": True,
    }
    saved_metrics = json.loads((tmp_path / METRICS_FILE).read_text(encoding="utf-8"))
    assert saved_metrics["records"] == metrics["records"]
    assert saved_metrics["database"] == {"loaded": False}


def test_complete_pipeline_on_the_sample_reproduces_expected_output(tmp_path):
    """Input: the sample in data/. Expected: the same three CSV files and record counts as in expected_output/."""
    metrics = run_pipeline(SAMPLE_AIRPORTS, SAMPLE_COUNTRIES, tmp_path)

    for file_name in (SUMMARY_FILE, CLEAN_FILE, REJECTED_FILE):
        pd.testing.assert_frame_equal(read_text_csv(tmp_path / file_name), read_text_csv(EXPECTED_DIR / file_name))
    expected_metrics = json.loads((EXPECTED_DIR / METRICS_FILE).read_text(encoding="utf-8"))
    assert metrics["records"] == expected_metrics["records"]
    assert metrics["rejected_by_reason"] == expected_metrics["rejected_by_reason"]


def test_sample_summary_has_seven_countries_led_by_namibia(tmp_path):
    """Input: the sample in data/. Expected: 7 countries; Namibia ("NA") first with 294 airports."""
    run_pipeline(SAMPLE_AIRPORTS, SAMPLE_COUNTRIES, tmp_path)

    summary = read_text_csv(tmp_path / SUMMARY_FILE)

    assert summary["country_code"].tolist() == ["NA", "IE", "IS", "CH", "BS", "FJ", "JM"]
    assert summary.iloc[0][["country_name", "total_airports"]].tolist() == ["Namibia", "294"]


def test_main_returns_0_on_success_and_1_for_a_missing_input(tmp_path):
    """Input: the command line, once with the sample and once with a missing file. Expected: exit status 0, then 1."""
    sample_args = ["--airports", str(SAMPLE_AIRPORTS), "--countries", str(SAMPLE_COUNTRIES), "--skip-database"]

    assert main([*sample_args, "--output-dir", str(tmp_path / "ok")]) == 0
    assert main(["--airports", str(tmp_path / "missing.csv"), "--output-dir", str(tmp_path / "bad"), "--skip-database"]) == 1
