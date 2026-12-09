"""Command-line entry point: run extract, transform, and load, and record run metrics.

Run it from the top directory of the repository, or in the container (WORKDIR /app):

    python -m airports_etl.pipeline [--airports PATH_OR_URL] [--countries PATH_OR_URL]
                                    [--output-dir DIR] [--types TYPE ...]
                                    [--skip-database] [--log-level LEVEL]

Exit status: 0 on success, 1 if an input is missing or invalid, an output cannot be
written, or the database load fails.
"""

import argparse
import logging
import platform
import socket
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from airports_etl.extract import extract
from airports_etl.load import METRICS_FILE, database_url_from_env, load, write_json
from airports_etl.transform import DEFAULT_AIRPORT_TYPES, KNOWN_AIRPORT_TYPES, transform

logger = logging.getLogger("airports_etl.pipeline")

DEFAULT_AIRPORTS = "data/airports.csv"
DEFAULT_COUNTRIES = "data/countries.csv"
DEFAULT_OUTPUT_DIR = "output"


def parse_args(argv=None):
    """Parse the command-line options; every option has a default that runs the sample."""
    parser = argparse.ArgumentParser(
        prog="airports-etl",
        description="Summarize OurAirports airports by country: extract two CSV files, "
        "clean and join them, and write the results to an output folder.",
    )
    parser.add_argument(
        "--airports", default=DEFAULT_AIRPORTS, help="airports CSV, a path or an https URL (default: %(default)s)"
    )
    parser.add_argument(
        "--countries", default=DEFAULT_COUNTRIES, help="countries CSV, a path or an https URL (default: %(default)s)"
    )
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="folder for the results (default: %(default)s)")
    parser.add_argument(
        "--types",
        nargs="+",
        default=list(DEFAULT_AIRPORT_TYPES),
        choices=KNOWN_AIRPORT_TYPES,
        metavar="TYPE",
        help=f"airport types to keep (default: {' '.join(DEFAULT_AIRPORT_TYPES)}; choices: {' '.join(KNOWN_AIRPORT_TYPES)})",
    )
    parser.add_argument("--skip-database", action="store_true", help="do not load the database, even if DBHOST is set")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"], help="default: %(default)s")
    return parser.parse_args(argv)


def count_records(airports_read, countries_read, result):
    """Return the record counts of a run, and check that every airport record is accounted for.

    Each record read ends up in exactly one place: removed as a duplicate, rejected,
    excluded by its type, or written to the clean output.
    """
    records = {
        "airports_read": airports_read,
        "countries_read": countries_read,
        "duplicates_removed": result.duplicates_removed,
        "rejected": len(result.rejected),
        "excluded_by_type": result.excluded_by_type,
        "airports_written": len(result.airports),
        "summary_rows_written": len(result.summary),
    }
    accounted = records["duplicates_removed"] + records["rejected"] + records["excluded_by_type"] + records["airports_written"]
    records["all_records_accounted_for"] = accounted == airports_read
    if accounted != airports_read:
        logger.warning("Record counts do not add up: %d read, %d accounted for", airports_read, accounted)
    return records


def run_pipeline(airports_source, countries_source, output_dir, keep_types=DEFAULT_AIRPORT_TYPES, database_url=None):
    """Run the whole pipeline, write the run metrics next to the results, and return the metrics."""
    started_at = datetime.now(UTC)
    started = time.perf_counter()

    raw_airports, raw_countries = extract(airports_source, countries_source)
    result = transform(raw_airports, raw_countries, keep_types)
    paths, table_rows = load(result, output_dir, database_url)

    elapsed_seconds = round(time.perf_counter() - started, 3)
    metrics_path = Path(output_dir) / METRICS_FILE
    records = count_records(len(raw_airports), len(raw_countries), result)
    metrics = {
        "run_started_utc": started_at.isoformat(timespec="seconds"),
        "elapsed_seconds": elapsed_seconds,
        "host": socket.gethostname(),
        "python_version": platform.python_version(),
        "inputs": {"airports": str(airports_source), "countries": str(countries_source)},
        "airport_types_kept": list(keep_types),
        "records": records,
        "rejected_by_reason": result.rejected_by_reason,
        "outputs": {name: str(path) for name, path in paths.items()} | {"metrics": str(metrics_path)},
        "database": {"loaded": False},
    }
    if database_url is not None:
        metrics["database"] = {
            "loaded": True,
            "target": make_url(database_url).render_as_string(hide_password=True),
            "tables": table_rows,
        }
    write_json(metrics, metrics_path)

    logger.info(
        "Done in %.2f s. Airports read: %d, countries read: %d, duplicates removed: %d, rejected: %d, "
        "excluded by type: %d, airports written: %d, country summary rows: %d. Results are in %s/",
        elapsed_seconds,
        records["airports_read"],
        records["countries_read"],
        records["duplicates_removed"],
        records["rejected"],
        records["excluded_by_type"],
        records["airports_written"],
        records["summary_rows_written"],
        output_dir,
    )
    return metrics


def main(argv=None):
    """Parse the options, run the pipeline, and return the exit status."""
    args = parse_args(argv)
    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    try:
        database_url = None if args.skip_database else database_url_from_env()
        if database_url is None:
            logger.info("DBHOST is not set or --skip-database was given: the database load is skipped")
        run_pipeline(args.airports, args.countries, args.output_dir, args.types, database_url)
    except FileNotFoundError as error:
        logger.error("Input not found: %s. Is the data folder mounted? See README.md.", error.filename)
        return 1
    except PermissionError as error:
        logger.error(
            "Permission denied: %s. Add --user \"$(id -u):$(id -g)\" to docker run so the container "
            "writes as your user. See README.md.",
            error.filename,
        )
        return 1
    except ValueError as error:
        # Missing columns, unreadable CSV, or incomplete database settings
        logger.error("%s", error)
        return 1
    except SQLAlchemyError as error:
        logger.error("Database load failed: %s", error)
        return 1
    except OSError as error:
        # For example, a URL that cannot be reached
        logger.error("Cannot read or write data: %s", error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
