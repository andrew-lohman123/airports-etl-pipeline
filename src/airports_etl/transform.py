"""Transform stage: clean, validate, join, filter, derive, and summarize the airport records.

The order of the steps in transform():

1. normalize_airports / normalize_countries: trim whitespace, standardize letter case
2. remove_duplicates: keep the first record of each airport id
3. validate_airports: reject records with missing or invalid values
4. join_countries: add the country name and continent; reject unknown country codes
5. convert_types: text to numbers and booleans; a blank scheduled_service means "no"
6. filter_airport_types: keep only the chosen airport types (by default large, medium,
   and small airports; heliports, seaplane bases, balloonports, and closed airports are left out)
7. add_elevation_m: derive the elevation in meters
8. summarize_by_country: one row per country with counts and elevation statistics
"""

import logging
from dataclasses import dataclass, field

import pandas as pd

logger = logging.getLogger(__name__)

# Every type that OurAirports uses. A value outside this list is a data error.
KNOWN_AIRPORT_TYPES = (
    "large_airport",
    "medium_airport",
    "small_airport",
    "heliport",
    "seaplane_base",
    "balloonport",
    "closed",
)
DEFAULT_AIRPORT_TYPES = ("large_airport", "medium_airport", "small_airport")

REQUIRED_FIELDS = ("id", "ident", "type", "name", "latitude_deg", "longitude_deg", "iso_country")

# The lowest airport on Earth is about 1,266 ft below sea level and the highest about
# 14,500 ft above it; values outside this generous range are typing errors.
ELEVATION_RANGE_FT = (-1500, 30000)
FEET_TO_METERS = 0.3048

CLEAN_COLUMNS = [
    "id",
    "ident",
    "iata_code",
    "name",
    "type",
    "latitude_deg",
    "longitude_deg",
    "elevation_ft",
    "elevation_m",
    "continent",
    "iso_country",
    "country_name",
    "iso_region",
    "municipality",
    "scheduled_service",
]
REJECTED_COLUMNS = [
    "id",
    "ident",
    "name",
    "type",
    "latitude_deg",
    "longitude_deg",
    "elevation_ft",
    "iso_country",
    "scheduled_service",
    "reason",
]
SUMMARY_COLUMNS = [
    "country_code",
    "country_name",
    "continent",
    "total_airports",
    "large_airports",
    "medium_airports",
    "small_airports",
    "scheduled_service_airports",
    "mean_elevation_m",
    "max_elevation_m",
]


@dataclass
class TransformResult:
    """Everything the transform stage produces, plus the counts the run metrics need."""

    airports: pd.DataFrame
    summary: pd.DataFrame
    rejected: pd.DataFrame
    duplicates_removed: int = 0
    excluded_by_type: int = 0
    rejected_by_reason: dict = field(default_factory=dict)


def strip_text(frame):
    """Return a copy of the frame with leading and trailing whitespace removed from every value."""
    return frame.apply(lambda column: column.str.strip())


def normalize_airports(airports):
    """Trim whitespace and standardize letter case, so that " is " and "IS" match."""
    normalized = strip_text(airports)
    for column in ("ident", "iso_country", "iso_region", "iata_code"):
        normalized[column] = normalized[column].str.upper()
    for column in ("type", "scheduled_service"):
        normalized[column] = normalized[column].str.lower()
    return normalized


def normalize_countries(countries):
    """Trim and upper-case the country table, and drop blank or repeated country codes.

    A repeated code would match one airport to two countries in the join.
    """
    normalized = strip_text(countries)
    normalized["code"] = normalized["code"].str.upper()
    normalized["continent"] = normalized["continent"].str.upper()
    normalized = normalized[normalized["code"] != ""]
    unique = normalized.drop_duplicates(subset="code", keep="first")
    if len(unique) < len(normalized):
        logger.warning("Dropped %d repeated country codes", len(normalized) - len(unique))
    return unique


def remove_duplicates(airports):
    """Keep the first record of each airport id; return the records and how many were removed."""
    unique = airports.drop_duplicates(subset="id", keep="first")
    return unique, len(airports) - len(unique)


def find_problems(airports):
    """Return a table with one boolean column per validation rule; True means the rule failed."""
    latitude = pd.to_numeric(airports["latitude_deg"], errors="coerce")
    longitude = pd.to_numeric(airports["longitude_deg"], errors="coerce")
    elevation = pd.to_numeric(airports["elevation_ft"], errors="coerce")

    checks = {f"missing_{column}": airports[column] == "" for column in REQUIRED_FIELDS}
    # A blank coordinate is already reported as missing, so these rules check non-blank values.
    # between() is False for values that did not parse (NaN), so they fail too.
    checks["invalid_latitude"] = (airports["latitude_deg"] != "") & ~latitude.between(-90, 90)
    checks["invalid_longitude"] = (airports["longitude_deg"] != "") & ~longitude.between(-180, 180)
    # elevation_ft is optional: blank is allowed, but a value must be a plausible number.
    checks["invalid_elevation"] = (airports["elevation_ft"] != "") & ~elevation.between(*ELEVATION_RANGE_FT)
    checks["unknown_type"] = (airports["type"] != "") & ~airports["type"].isin(KNOWN_AIRPORT_TYPES)
    checks["invalid_scheduled_service"] = ~airports["scheduled_service"].isin(["yes", "no", ""])
    return pd.DataFrame(checks, index=airports.index)


def describe_problems(problems):
    """Turn the rule table into one text per record, such as "missing_name; invalid_latitude"."""
    rule_names = list(problems.columns)
    reasons = [
        "; ".join(name for name, failed in zip(rule_names, flags, strict=True) if failed)
        for flags in problems.itertuples(index=False)
    ]
    return pd.Series(reasons, index=problems.index, dtype=str)


def validate_airports(airports):
    """Split the records into valid ones and rejected ones; rejected records get a reason column."""
    reasons = describe_problems(find_problems(airports))
    is_valid = reasons == ""
    rejected = airports[~is_valid].assign(reason=reasons[~is_valid])
    return airports[is_valid], rejected


def join_countries(airports, countries):
    """Add country_name and country_continent; reject airports whose country code is not in the table."""
    lookup = countries[["code", "name", "continent"]].rename(
        columns={"code": "iso_country", "name": "country_name", "continent": "country_continent"}
    )
    # many_to_one makes pandas raise an error if a country code were repeated.
    joined = airports.merge(lookup, on="iso_country", how="left", validate="many_to_one", indicator=True)
    joined.index = airports.index
    matched = joined["_merge"] == "both"
    rejected = airports[~matched].assign(reason="unknown_country")
    return joined[matched].drop(columns="_merge"), rejected


def convert_types(airports):
    """Convert coordinates and elevation to numbers and scheduled_service to True or False.

    A blank scheduled_service becomes False: without a "yes", no scheduled airline service is known.
    """
    converted = airports.copy()
    converted["latitude_deg"] = pd.to_numeric(converted["latitude_deg"]).astype("float64")
    converted["longitude_deg"] = pd.to_numeric(converted["longitude_deg"]).astype("float64")
    # Int64 (capital I) is pandas' whole-number type that can also hold missing values.
    # Blank elevations become missing values; invalid ones were already rejected by validate_airports().
    elevation = pd.to_numeric(converted["elevation_ft"], errors="coerce")
    converted["elevation_ft"] = elevation.round().astype("Int64")
    converted["scheduled_service"] = converted["scheduled_service"].eq("yes")
    return converted


def filter_airport_types(airports, keep_types=DEFAULT_AIRPORT_TYPES):
    """Keep only the listed airport types; return the records and how many were excluded."""
    unknown = sorted(set(keep_types) - set(KNOWN_AIRPORT_TYPES))
    if unknown:
        raise ValueError(f"Unknown airport type(s): {', '.join(unknown)}. Choose from: {', '.join(KNOWN_AIRPORT_TYPES)}")
    kept = airports[airports["type"].isin(keep_types)]
    return kept, len(airports) - len(kept)


def add_elevation_m(airports):
    """Add elevation_m, the elevation in meters rounded to 0.1 m; missing stays missing."""
    meters = (airports["elevation_ft"].astype("Float64") * FEET_TO_METERS).round(1)
    return airports.assign(elevation_m=meters)


def summarize_by_country(airports):
    """Return one row per country: airport counts by type, scheduled service, and elevation statistics."""
    flags = airports.assign(
        is_large=airports["type"].eq("large_airport"),
        is_medium=airports["type"].eq("medium_airport"),
        is_small=airports["type"].eq("small_airport"),
    )
    summary = flags.groupby(["iso_country", "country_name", "country_continent"], as_index=False).agg(
        total_airports=("id", "size"),
        large_airports=("is_large", "sum"),
        medium_airports=("is_medium", "sum"),
        small_airports=("is_small", "sum"),
        scheduled_service_airports=("scheduled_service", "sum"),
        mean_elevation_m=("elevation_m", "mean"),
        max_elevation_m=("elevation_m", "max"),
    )
    summary = summary.rename(columns={"iso_country": "country_code", "country_continent": "continent"})
    summary["mean_elevation_m"] = summary["mean_elevation_m"].astype("Float64").round(1)
    summary["max_elevation_m"] = summary["max_elevation_m"].astype("Float64")
    summary = summary.sort_values(["total_airports", "country_code"], ascending=[False, True])
    return summary[SUMMARY_COLUMNS].reset_index(drop=True)


def count_reasons(rejected):
    """Count how often each rule failed. A record that failed two rules counts for both."""
    counts = {}
    for reason_text in rejected["reason"]:
        for reason in reason_text.split("; "):
            counts[reason] = counts.get(reason, 0) + 1
    return dict(sorted(counts.items()))


def transform(airports, countries, keep_types=DEFAULT_AIRPORT_TYPES):
    """Run the transform stage on the raw tables and return a TransformResult."""
    airports = normalize_airports(airports)
    countries = normalize_countries(countries)

    airports, duplicates_removed = remove_duplicates(airports)
    valid, rejected_invalid = validate_airports(airports)
    joined, rejected_country = join_countries(valid, countries)
    typed = convert_types(joined)
    kept, excluded_by_type = filter_airport_types(typed, keep_types)
    clean = add_elevation_m(kept)

    summary = summarize_by_country(clean)
    clean = clean.sort_values(["iso_country", "type", "ident"])[CLEAN_COLUMNS].reset_index(drop=True)
    rejected = pd.concat([rejected_invalid, rejected_country])[REJECTED_COLUMNS].reset_index(drop=True)

    logger.info(
        "Transformed: %d duplicates removed, %d rejected, %d excluded by type, %d kept in %d countries",
        duplicates_removed,
        len(rejected),
        excluded_by_type,
        len(clean),
        len(summary),
    )
    return TransformResult(
        airports=clean,
        summary=summary,
        rejected=rejected,
        duplicates_removed=duplicates_removed,
        excluded_by_type=excluded_by_type,
        rejected_by_reason=count_reasons(rejected),
    )
