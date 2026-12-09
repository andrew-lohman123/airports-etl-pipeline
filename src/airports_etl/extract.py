"""Extract stage: read the raw OurAirports CSV files."""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

# Only the columns the pipeline uses are required; other columns in the files are ignored.
AIRPORT_COLUMNS = (
    "id",
    "ident",
    "type",
    "name",
    "latitude_deg",
    "longitude_deg",
    "elevation_ft",
    "continent",
    "iso_country",
    "iso_region",
    "municipality",
    "scheduled_service",
    "iata_code",
)
COUNTRY_COLUMNS = ("code", "name", "continent")


def read_csv_as_text(source):
    """Read a CSV file or URL and return every value as text, with blanks as empty strings.

    pandas normally turns the text "NA" into a missing value. In OurAirports, "NA" is
    Namibia's country code and North America's continent code, so missing-value
    detection is switched off here and blanks are handled in the transform stage.
    """
    return pd.read_csv(source, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8")


def check_columns(frame, required_columns, source):
    """Raise ValueError if the frame lacks any of the required columns."""
    missing = [column for column in required_columns if column not in frame.columns]
    if missing:
        raise ValueError(f"{source} is missing required column(s): {', '.join(missing)}")


def extract_airports(source):
    """Read the airports CSV and check that it has the expected columns."""
    airports = read_csv_as_text(source)
    check_columns(airports, AIRPORT_COLUMNS, source)
    logger.info("Extracted %d airport records from %s", len(airports), source)
    return airports


def extract_countries(source):
    """Read the countries CSV and check that it has the expected columns."""
    countries = read_csv_as_text(source)
    check_columns(countries, COUNTRY_COLUMNS, source)
    logger.info("Extracted %d country records from %s", len(countries), source)
    return countries


def extract(airports_source, countries_source):
    """Run the extract stage: return the raw airports and countries tables."""
    return extract_airports(airports_source), extract_countries(countries_source)
