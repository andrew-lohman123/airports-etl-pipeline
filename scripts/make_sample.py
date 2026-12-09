#!/usr/bin/env python3
"""Rebuild the fixed sample in data/ from a pinned snapshot of OurAirports.

This is a one-off helper that documents how data/airports.csv and data/countries.csv
were made. It is not part of the pipeline, and the pipeline never calls it.

OurAirports updates its files daily, so the URLs below are pinned to one commit of
the davidmegginson/ourairports-data repository. Running this script again gives
the same files.

What it writes:

- data/countries.csv: the complete countries table (about 250 rows), unchanged.
- data/airports.csv: every airport in seven countries, unchanged, followed by
  seven rows that were added on purpose to exercise the pipeline's validation
  rules. Their ids start at 9000001, their names start with "Injected test row",
  and one of them is an exact copy of a real row (Waterford Airport, id 2539).

Usage (from the top directory of the repository):

    uv run python scripts/make_sample.py
"""

import csv
import io
import logging
import sys
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)

SNAPSHOT_COMMIT = "f40eed21eb19af61b02a06d3b210300ab044ace8"  # 2026-12-09
BASE_URL = f"https://raw.githubusercontent.com/davidmegginson/ourairports-data/{SNAPSHOT_COMMIT}"

# Countries chosen to cover five continents and two well-known pitfalls:
# Namibia's code is "NA", and North American airports have continent "NA".
# A default pandas read_csv() turns both into missing values.
SAMPLE_COUNTRIES = ["NA", "IS", "IE", "CH", "JM", "BS", "FJ"]

DUPLICATE_OF_ID = "2539"  # Waterford Airport (EIWF), Ireland

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def download_csv(file_name):
    """Download one OurAirports CSV file and return its header and rows."""
    url = f"{BASE_URL}/{file_name}"
    logger.info("Downloading %s", url)
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            text = response.read().decode("utf-8")
    except OSError as error:
        logger.error("Cannot download %s: %s", url, error)
        raise
    reader = csv.DictReader(io.StringIO(text))
    return reader.fieldnames, list(reader)


def injected_rows(header, real_rows):
    """Return the rows that exercise each validation rule of the pipeline."""
    template = {column: "" for column in header}
    template.update(
        {
            "type": "small_airport",
            "latitude_deg": "64.0",
            "longitude_deg": "-21.0",
            "elevation_ft": "100",
            "continent": "EU",
            "iso_country": "IS",
            "iso_region": "IS-1",
            "municipality": "Test",
            "scheduled_service": "no",
        }
    )
    cases = [
        ("9000001", "XX01", "missing country", {"iso_country": ""}),
        ("9000002", "XX02", "latitude out of range", {"latitude_deg": "91.5"}),
        ("9000003", "XX03", "non-numeric longitude", {"longitude_deg": "east"}),
        ("9000004", "XX04", "unknown airport type", {"type": "spaceport"}),
        ("9000005", "XX05", "country code not in countries.csv", {"iso_country": "QQ"}),
        ("9000006", "XX06", "non-numeric elevation", {"elevation_ft": "high"}),
    ]
    rows = []
    for row_id, ident, problem, changes in cases:
        row = dict(template, id=row_id, ident=ident, name=f"Injected test row: {problem}")
        row.update(changes)
        rows.append(row)
    duplicate = next(row for row in real_rows if row["id"] == DUPLICATE_OF_ID)
    rows.append(dict(duplicate))
    return rows


def write_csv(path, header, rows):
    """Write rows to a CSV file with the given header."""
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    logger.info("Wrote %d rows to %s", len(rows), path)


def main():
    """Download the snapshot, select the sample, and write it to data/."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    country_header, countries = download_csv("countries.csv")
    airport_header, airports = download_csv("airports.csv")

    sample = [row for row in airports if row["iso_country"] in SAMPLE_COUNTRIES]
    sample.extend(injected_rows(airport_header, sample))

    DATA_DIR.mkdir(exist_ok=True)
    write_csv(DATA_DIR / "countries.csv", country_header, countries)
    write_csv(DATA_DIR / "airports.csv", airport_header, sample)
    return 0


if __name__ == "__main__":
    sys.exit(main())
