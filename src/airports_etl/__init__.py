"""ETL pipeline that turns the OurAirports airports and countries tables into a per-country summary.

Modules, one per stage:

- extract: read the raw CSV files (local paths or URLs) as text
- transform: clean, validate, join, filter, derive, and summarize
- load: write CSV and JSON files, and optionally load a MySQL database
- pipeline: command-line entry point that runs the three stages and records run metrics
"""
