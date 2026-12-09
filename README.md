# Airports ETL pipeline

DS 2022 Data Project 1: a containerized ETL pipeline.

The pipeline **extracts** the [OurAirports](https://ourairports.com/data/) airports and countries tables (CSV), **transforms** them (cleans, validates, removes duplicates, joins the two tables, converts types, filters by airport type, converts feet to meters, and summarizes by country), and **loads** the results into CSV files in a folder that is mounted from the host, so they stay after the container exits. It also writes run metrics, and it can load the results into a MySQL database. Everything runs in one Docker image; the host needs only Docker.

**The question it answers:** for each country, how many open airports with runways are there (large, medium, small), how many have scheduled airline service, and how high are they?

## Quick start

Requirements: Docker (Rancher Desktop with the `dockerd (moby)` engine, or Docker Desktop) and a terminal on macOS, Linux, or WSL. Nothing else is installed on the host.

```bash
git clone https://github.com/andrew-lohman123/airports-etl-pipeline.git
cd airports-etl-pipeline
```

**Build** the image (about a minute the first time):

```bash
docker build -t airports-etl:1.0.0 .
```

**Run** the complete pipeline on the sample data (one command):

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/data":/app/data:ro -v "$PWD/output":/app/output airports-etl:1.0.0
```

**Test**: run all automated tests inside the container (exit status 0 if all pass, 1 if any fails):

```bash
docker run --rm --entrypoint pytest airports-etl:1.0.0
```

The results are in **`./output/`** on your computer. Compare them with the reference copy in [`expected_output/`](expected_output/):

```bash
diff output/airports_by_country.csv expected_output/airports_by_country.csv && echo "same as expected"
```

| Option in `docker run` | What it does |
| --- | --- |
| `--rm` | removes the container when the pipeline ends; the results stay in `./output/` |
| `--user "$(id -u):$(id -g)"` | runs the pipeline as your own user, so it may write to `./output/` and the files belong to you. Without it, the container runs as its user `app` (uid 1000), which works on macOS and on most WSL setups |
| `-v "$PWD/data":/app/data:ro` | mounts the input folder read-only (Class 09, Part 2.4) |
| `-v "$PWD/output":/app/output` | mounts the output folder; this is where the results persist |

`output/` is part of the repository (with an empty `.gitkeep`), so Docker mounts it instead of creating it as `root`.

## Where each requirement is

| Requirement | Where |
| --- | --- |
| Extract from a source, with a fixed sample | [`src/airports_etl/extract.py`](src/airports_etl/extract.py), sample in [`data/`](data/) |
| At least two meaningful transformations | [`src/airports_etl/transform.py`](src/airports_etl/transform.py): eight steps, see [Transformations](#transformations) |
| Load to a mounted folder, with an expected result | [`src/airports_etl/load.py`](src/airports_etl/load.py), `./output/`, [`expected_output/`](expected_output/) |
| One function per stage | `extract()`, `transform()`, `load()`, called by `run_pipeline()` in [`pipeline.py`](src/airports_etl/pipeline.py) |
| Dockerfile and dependency files | [`Dockerfile`](Dockerfile), [`pyproject.toml`](pyproject.toml), [`uv.lock`](uv.lock) |
| Build, run, and test commands | [Quick start](#quick-start) |
| Five required test cases | [`tests/`](tests/), see [Tests](#tests) |
| Architecture diagram | [`assets/architecture.svg`](assets/architecture.svg), [below](#architecture) |
| LICENSE, credits, `.env.example` | [`LICENSE`](LICENSE), [Credits](#credits), [`.env.example`](.env.example) |
| Extra credit: run metrics | [`run_metrics.json`](#run-metrics-extra-credit) |
| Extra credit: database | [Load into MySQL](#load-into-mysql-extra-credit), [`compose.yaml`](compose.yaml) |
| Extra credit: GitHub Container Registry | [Published image](#published-image-on-ghcrio-extra-credit), [workflow](.github/workflows/docker.yml) |
| Extra credit: cloud run | [Run on EC2](#run-on-ec2-extra-credit), [`scripts/ec2_run.sh`](scripts/ec2_run.sh) |

## Architecture

![Architecture: host folders, the Docker container with Extract, Transform, and Load, the saved output, and the optional MySQL container](assets/architecture.svg)

The input folder `./data` and the output folder `./output` are on the host and mounted into the container. The dashed blue box is the container that runs all three stages; the dashed orange box is the optional MySQL container (a second container, started by Docker Compose). A PNG copy is in [`assets/architecture.png`](assets/architecture.png).

## Data source

[OurAirports](https://ourairports.com/data/) publishes open data on more than 86,000 airports, heliports, and airfields worldwide, released into the **public domain**. Two files are used:

| File | Rows in the sample | Columns used |
| --- | --- | --- |
| [`data/airports.csv`](data/airports.csv) | 817 | `id`, `ident`, `type`, `name`, `latitude_deg`, `longitude_deg`, `elevation_ft`, `continent`, `iso_country`, `iso_region`, `municipality`, `scheduled_service`, `iata_code` |
| [`data/countries.csv`](data/countries.csv) | 249 | `code`, `name`, `continent` |

OurAirports updates its files daily, so the sample is a fixed snapshot, taken from the [ourairports-data](https://github.com/davidmegginson/ourairports-data) repository at commit `f40eed2` (December 9, 2026). [`scripts/make_sample.py`](scripts/make_sample.py) rebuilds it exactly from that commit:

- `countries.csv`: the complete countries table, unchanged.
- `airports.csv`: every record of seven countries on five continents, unchanged: Namibia, Ireland, Iceland, Switzerland, the Bahamas, Fiji, and Jamaica (810 records), followed by **7 rows added on purpose** so that the sample run exercises the validation rules. Six have ids 9000001 to 9000006 and names that start with `Injected test row:` (a missing country, a latitude of 91.5, a longitude of `east`, the type `spaceport`, the country code `QQ`, an elevation of `high`); the seventh is an exact copy of a real row (Waterford Airport, id 2539). The real data has no such errors, and the assignment asks for a missing or invalid value in that case.

**Why Namibia and the Bahamas?** Namibia's country code is `NA`, and so is the continent code of North America. A default `pandas.read_csv()` turns the text `NA` into a missing value: on the full dataset, it silently loses the country of all 303 Namibian airports and the continent of 39,935 North American ones. The extract stage reads every value as text to prevent that, and a test checks it.

**Run on the live, full dataset.** `--airports` and `--countries` also accept https URLs:

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/output":/app/output airports-etl:1.0.0 \
  --airports https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv \
  --countries https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/countries.csv
```

On December 9, 2026 this read 86,502 airports and wrote 48,093 airports in 239 countries in about 2 seconds.

## Transformations

[`transform()`](src/airports_etl/transform.py) runs eight steps, each in its own function:

| # | Function | What it does |
| --- | --- | --- |
| 1 | `normalize_airports`, `normalize_countries` | Trims spaces and standardizes letter case (`" na "` becomes `NA`); drops blank or repeated country codes |
| 2 | `remove_duplicates` | Keeps the first record of each airport `id` |
| 3 | `validate_airports` | Rejects records that break a rule (table below); each rejected record keeps the list of reasons |
| 4 | `join_countries` | Adds `country_name` and the country's continent by joining `iso_country` to `code`; rejects codes that are not in the countries table |
| 5 | `convert_types` | Coordinates to decimal numbers, `elevation_ft` to whole numbers (blank stays missing), `scheduled_service` from `yes`/`no` to True/False |
| 6 | `filter_airport_types` | Keeps `large_airport`, `medium_airport`, and `small_airport` (change with `--types`); heliports, seaplane bases, balloonports, and closed airports are excluded and counted |
| 7 | `add_elevation_m` | New field `elevation_m` = `elevation_ft` x 0.3048, rounded to 0.1 m |
| 8 | `summarize_by_country` | One row per country: airport counts by type, airports with scheduled service, mean and maximum elevation |

**Invalid and missing data.** Each rule, and what happens to a record that breaks it:

| Rule (reason in `rejected_records.csv`) | Behavior |
| --- | --- |
| `missing_<field>`: blank `id`, `ident`, `type`, `name`, `latitude_deg`, `longitude_deg`, or `iso_country` | rejected |
| `invalid_latitude`, `invalid_longitude`: not a number, or outside -90..90 or -180..180 | rejected |
| `invalid_elevation`: not a number, or outside -1,500..30,000 ft (the lowest airport is about 1,266 ft below sea level) | rejected |
| `unknown_type`: a type that OurAirports does not use | rejected |
| `invalid_scheduled_service`: anything but `yes`, `no`, or blank | rejected |
| `unknown_country`: `iso_country` not in the countries table | rejected |
| blank `elevation_ft` | **kept**; the elevation stays missing and is left out of the mean |
| blank `scheduled_service` | **kept** with the default value False |

Every record read ends up in exactly one place: removed as a duplicate, rejected, excluded by type, or written. The run metrics check this (`all_records_accounted_for`).

## Output

Written to **`./output/`** on the host (`/app/output` in the container). The expected result of the sample run is in [`expected_output/`](expected_output/); the test suite checks that a run reproduces it.

| File | Contents |
| --- | --- |
| `airports_by_country.csv` | the summary: one row per country, 7 rows for the sample |
| `airports_clean.csv` | the 642 cleaned airport records, with `country_name` and `elevation_m` |
| `rejected_records.csv` | the 6 rejected records, each with its `reason` |
| `run_metrics.json` | counts and timing of the run (below) |

`airports_by_country.csv` for the sample:

| country_code | country_name | continent | total_airports | large_airports | medium_airports | small_airports | scheduled_service_airports | mean_elevation_m | max_elevation_m |
|---|---|---|---|---|---|---|---|---|---|
| NA | Namibia | AF | 294 | 2 | 12 | 280 | 11 | 1166.0 | 1848.0 |
| IE | Ireland | EU | 104 | 4 | 6 | 94 | 10 | 62.0 | 202.7 |
| IS | Iceland | EU | 77 | 2 | 11 | 64 | 9 | 114.8 | 800.1 |
| CH | Switzerland | EU | 68 | 2 | 11 | 55 | 5 | 600.0 | 2160.1 |
| BS | Bahamas | NA | 53 | 3 | 25 | 25 | 22 | 3.3 | 13.7 |
| FJ | Fiji | OC | 26 | 2 | 1 | 23 | 17 | 22.8 | 109.1 |
| JM | Jamaica | NA | 20 | 2 | 3 | 15 | 4 | 161.6 | 896.1 |

### Run metrics (extra credit)

Every run writes `run_metrics.json` and logs the same numbers. For the sample:

```json
"records": {
  "airports_read": 817,
  "countries_read": 249,
  "duplicates_removed": 1,
  "rejected": 6,
  "excluded_by_type": 168,
  "airports_written": 642,
  "summary_rows_written": 7,
  "all_records_accounted_for": true
},
"rejected_by_reason": {
  "invalid_elevation": 1, "invalid_latitude": 1, "invalid_longitude": 1,
  "missing_iso_country": 1, "unknown_country": 1, "unknown_type": 1
}
```

The file also records the start time (UTC), `elapsed_seconds`, the host (the container ID), the Python version, the inputs, the airport types kept, the output paths, and whether the database was loaded. The last log line sums it up:

```text
INFO Done in 0.04 s. Airports read: 817, countries read: 249, duplicates removed: 1, rejected: 6, excluded by type: 168, airports written: 642, country summary rows: 7. Results are in output/
```

## Tests

37 automated tests in [`tests/`](tests/), written with pytest, one file per required test case. They use the small fixture [`tests/fixtures/airports_small.csv`](tests/fixtures/airports_small.csv) (10 rows; [`tests/conftest.py`](tests/conftest.py) lists what should happen to each one) and the sample in `data/`.

| Required test case | File | Examples |
| --- | --- | --- |
| Extraction | [`test_1_extract.py`](tests/test_1_extract.py) | 10 records and all required fields; `NA` stays `NA`; a file without `iso_country` raises a clear error |
| Transformation | [`test_2_transform.py`](tests/test_2_transform.py) | 171 ft is 52.1 m; the first of two records with id 2 is kept; the exact summary values for Namibia and Iceland |
| Invalid or missing data | [`test_3_invalid_data.py`](tests/test_3_invalid_data.py) | each rule rejects with its reason (9 cases); blank elevation kept as missing; blank service becomes False |
| Loading | [`test_4_load.py`](tests/test_4_load.py) | the CSV files have the documented columns and values; the database tables (SQLite, same code as MySQL) have the expected rows; the database settings come from the environment |
| Complete pipeline | [`test_5_pipeline.py`](tests/test_5_pipeline.py) | the fixture gives exactly the expected summary file and counts; the sample reproduces `expected_output/`; the exit status is 0 on success and 1 for a missing input |

```bash
docker run --rm --entrypoint pytest airports-etl:1.0.0
```

The output lists each test with `PASSED` or `FAILED` and ends with `37 passed`. Add `-q` after the image name for a short report, or a file name such as `tests/test_3_invalid_data.py` to run one file.

## Configuration

The sample run needs **no configuration**. Options go after the image name:

| Option | Default | Meaning |
| --- | --- | --- |
| `--airports` | `data/airports.csv` | airports CSV: a path in the container or an https URL |
| `--countries` | `data/countries.csv` | countries CSV: a path or an https URL |
| `--output-dir` | `output` | folder for the results (`/app/output` in the container) |
| `--types` | `large_airport medium_airport small_airport` | airport types to keep |
| `--skip-database` | off | do not load the database, even if `DBHOST` is set |
| `--log-level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, or `ERROR` |

`docker run --rm airports-etl:1.0.0 --help` prints them.

Environment variables, only for the optional database load (the same names as in Class 04):

| Variable | Meaning |
| --- | --- |
| `DBHOST` | MySQL host; **when it is not set, the database load is skipped** |
| `DBPORT` | port, default `3306` |
| `DBUSER`, `DBPASS`, `DBNAME` | user, password, and database; required when `DBHOST` is set |

No credentials are in the image or in the repository. [`.env.example`](.env.example) lists the variables; copy it to `.env` (which git ignores) for Docker Compose.

## Load into MySQL (extra credit)

[`compose.yaml`](compose.yaml) starts a MySQL 8.4 container and runs the pipeline with `DBHOST=db`. The pipeline writes the CSV files as usual and also replaces two tables in the database, `airports_by_country` and `airports_clean`, through SQLAlchemy and PyMySQL. One script runs it, shows what the database holds, and saves the evidence in `evidence/mysql/`:

```bash
cp .env.example .env        # then change the two passwords in .env
bash scripts/mysql_run.sh
```

It ends with a query of the database: the 7 summary rows and `airports_clean_rows` 642. Add `--keep` to leave MySQL running and query it yourself, then remove it with `docker compose down -v`. The same steps without the script:

```bash
HOST_UID=$(id -u) HOST_GID=$(id -g) docker compose run --rm --build etl
docker compose exec db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u "$MYSQL_USER" "$MYSQL_DATABASE" -e "SELECT * FROM airports_by_country"'
docker compose down -v
```

**Another MySQL server**, such as the one from Class 04: set the variables in your terminal and pass them by name, so the password appears neither in the command nor in your shell history:

```bash
docker run --rm --user "$(id -u):$(id -g)" -e DBHOST -e DBPORT -e DBUSER -e DBPASS -e DBNAME \
  -v "$PWD/data":/app/data:ro -v "$PWD/output":/app/output airports-etl:1.0.0
```

## Published image on ghcr.io (extra credit)

The workflow [`.github/workflows/docker.yml`](.github/workflows/docker.yml) builds the image on every push, runs the tests and the sample in it, compares the output with `expected_output/`, and loads MySQL with Docker Compose. When a version tag is pushed, it also publishes the image for `linux/amd64` and `linux/arm64` to the GitHub Container Registry:

```bash
git tag v1.0.0
git push origin v1.0.0
```

**Run the published image without building it.** The sample data is inside the image, so only the output folder is mounted:

```bash
mkdir -p output
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/output":/app/output ghcr.io/andrew-lohman123/airports-etl:1.0.0
docker run --rm --entrypoint pytest ghcr.io/andrew-lohman123/airports-etl:1.0.0
```

To publish by hand instead, as in Lab 09, Step 5: log in with a personal access token (classic) with `write:packages`, then

```bash
docker buildx build --platform linux/amd64,linux/arm64 -t ghcr.io/andrew-lohman123/airports-etl:1.0.0 --push .
docker buildx imagetools inspect ghcr.io/andrew-lohman123/airports-etl:1.0.0 | tee evidence/ghcr-image.txt
```

## Run on EC2 (extra credit)

Start an Ubuntu instance with Docker as in [Class 09, Part 3: Docker on an EC2 instance](https://github.com/ksiller/DS2022/blob/main/class/09-containers/README.md#docker-on-an-ec2-instance) (`bash launch-ec2-docker.sh`), connect with `ssh`, wait for `cloud-init status --wait`, and on the instance:

```bash
git clone https://github.com/andrew-lohman123/airports-etl-pipeline.git
cd airports-etl-pipeline
bash scripts/ec2_run.sh
```

[`scripts/ec2_run.sh`](scripts/ec2_run.sh) records the instance ID, type, and zone, builds the image (or pulls the published one, if you give its name), runs the tests and the pipeline, and saves the logs and the output in `evidence/ec2/`. Copy that folder to your computer before you terminate the instance. In the terminal on your computer, in the repository, with the IP address that the launch script printed:

```bash
scp -r -i ~/.ssh/labsuser.pem ubuntu@<public-ip>:airports-etl-pipeline/evidence/ec2 evidence/
```

## Run without Docker (development)

With [uv](https://docs.astral.sh/uv/) and Python 3.13:

```bash
uv sync
uv run python -m airports_etl.pipeline
uv run pytest
```

## Repository layout

```text
airports-etl-pipeline/
├── Dockerfile, .dockerignore      # the image: python:3.13-slim + uv + locked packages
├── pyproject.toml, uv.lock        # dependencies (pandas, SQLAlchemy, PyMySQL; pytest for tests)
├── compose.yaml, .env.example     # optional MySQL database load
├── src/airports_etl/
│   ├── extract.py                 # Extract stage
│   ├── transform.py               # Transform stage
│   ├── load.py                    # Load stage
│   └── pipeline.py                # command line, runs the three stages, run metrics
├── data/                          # fixed sample input (mounted read-only)
├── expected_output/               # expected result of the sample run
├── output/                        # results of your runs (mounted; ignored by git)
├── tests/                         # 37 pytest tests and a 10-row fixture
├── assets/architecture.svg        # architecture diagram (and a PNG copy)
├── scripts/                       # make_sample.py, mysql_run.sh, ec2_run.sh
├── evidence/                      # saved evidence of the MySQL, ghcr.io, and EC2 runs
└── .github/workflows/docker.yml   # build, test, and publish on GitHub Actions
```

## Troubleshooting

| Message | Cause and fix |
| --- | --- |
| `Cannot connect to the Docker daemon` | Start Rancher Desktop or Docker Desktop and wait until it is running. |
| `Permission denied: output/...` | The container may not write to `./output`. Add `--user "$(id -u):$(id -g)"` to `docker run`, as in the Quick start. If `./output` was created by Docker as `root`, remove it with `sudo rm -r output` and run `mkdir output`. |
| `Input not found: data/airports.csv` | The data folder is not mounted where the pipeline expects it: run `docker run` from the top directory of the repository, so that `$PWD/data` exists. |
| `exec format error` | The image was built for another CPU type. Build it on the computer that runs it, or use the multi-platform image from ghcr.io. |
| `Database load failed: ... Access denied` | `DBUSER` or `DBPASS` does not match the database; for Compose, check `.env`, then `docker compose down -v` and run again (the database keeps the first password it was created with). |

## Credits

- **Data:** [OurAirports](https://ourairports.com/data/), by David Megginson and contributors, public domain; snapshot from [davidmegginson/ourairports-data](https://github.com/davidmegginson/ourairports-data). The 7 added rows described in [Data source](#data-source) are not OurAirports data.
- **Code:** [pandas](https://pandas.pydata.org/), [SQLAlchemy](https://www.sqlalchemy.org/), [PyMySQL](https://github.com/PyMySQL/PyMySQL), [pytest](https://pytest.org/), [uv](https://docs.astral.sh/uv/), and the [python](https://hub.docker.com/_/python) and [mysql](https://hub.docker.com/_/mysql) Docker images.
- **Course materials:** the Dockerfile follows [Lab 09](https://github.com/ksiller/lab-09-containers) and the mounts follow [Class 09](https://github.com/ksiller/DS2022/blob/main/class/09-containers/README.md) of [DS 2022](https://github.com/ksiller/DS2022) at the University of Virginia; the database variables follow Class 04.

## License

The code is released under the [MIT License](LICENSE). The OurAirports data is in the public domain.
