"""Load stage: write the results to files and, optionally, to a MySQL database."""

import json
import logging
import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url

logger = logging.getLogger(__name__)

SUMMARY_FILE = "airports_by_country.csv"
CLEAN_FILE = "airports_clean.csv"
REJECTED_FILE = "rejected_records.csv"
METRICS_FILE = "run_metrics.json"

# Database settings use the same environment variable names as Class 04.
DATABASE_VARIABLES = ("DBHOST", "DBUSER", "DBPASS", "DBNAME")
DEFAULT_DATABASE_PORT = 3306


def write_csv(frame, path):
    """Write a table to a CSV file, creating the folder if needed; return the number of rows."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    logger.info("Wrote %d rows to %s", len(frame), path)
    return len(frame)


def write_json(data, path):
    """Write a dictionary to a JSON file with readable indentation."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    logger.info("Wrote %s", path)


def load_files(result, output_dir):
    """Write the summary, the clean airport records, and the rejected records; return their paths."""
    output_dir = Path(output_dir)
    paths = {
        "summary": output_dir / SUMMARY_FILE,
        "airports": output_dir / CLEAN_FILE,
        "rejected": output_dir / REJECTED_FILE,
    }
    write_csv(result.summary, paths["summary"])
    write_csv(result.airports, paths["airports"])
    write_csv(result.rejected, paths["rejected"])
    return paths


def database_url_from_env(environ=None):
    """Build a MySQL connection URL from DBHOST, DBUSER, DBPASS, DBNAME, and DBPORT.

    Returns None when DBHOST is not set, which means: no database load. Raises ValueError
    when DBHOST is set but another required variable is missing.
    """
    environ = os.environ if environ is None else environ
    if not environ.get("DBHOST"):
        return None
    missing = [name for name in DATABASE_VARIABLES if not environ.get(name)]
    if missing:
        raise ValueError(f"DBHOST is set, but these database variables are not: {', '.join(missing)}")
    return URL.create(
        "mysql+pymysql",
        username=environ["DBUSER"],
        password=environ["DBPASS"],
        host=environ["DBHOST"],
        port=int(environ.get("DBPORT") or DEFAULT_DATABASE_PORT),
        database=environ["DBNAME"],
        query={"charset": "utf8mb4"},
    )


def load_database(tables, database_url):
    """Replace each table in the database with the given DataFrame; return the row count of each table.

    tables maps table names to DataFrames. The names come from this program, never from
    user input, so it is safe to put them into the COUNT query.
    """
    database_url = make_url(database_url)
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            for table_name, frame in tables.items():
                frame.to_sql(table_name, connection, if_exists="replace", index=False)
            existing = set(inspect(connection).get_table_names())
            row_counts = {
                table_name: connection.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one()
                for table_name in tables
                if table_name in existing
            }
    finally:
        engine.dispose()
    logger.info(
        "Loaded tables into %s: %s",
        database_url.render_as_string(hide_password=True),
        ", ".join(f"{name} ({count} rows)" for name, count in row_counts.items()),
    )
    return row_counts


def load(result, output_dir, database_url=None):
    """Run the load stage: write the output files, and load the database if a URL is given."""
    paths = load_files(result, output_dir)
    row_counts = {}
    if database_url is not None:
        tables = {"airports_by_country": result.summary, "airports_clean": result.airports}
        row_counts = load_database(tables, database_url)
    return paths, row_counts
