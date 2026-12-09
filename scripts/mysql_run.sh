#!/usr/bin/env bash
# Run the pipeline with Docker Compose against a MySQL container, show what the database
# holds, and save evidence of the run in evidence/mysql/.
#
#   cp .env.example .env        # once; then change the two passwords in .env
#   bash scripts/mysql_run.sh          # removes the database container and its volume at the end
#   bash scripts/mysql_run.sh --keep   # keeps MySQL running, so you can query it yourself

set -euo pipefail

EVIDENCE_DIR="evidence/mysql"

if [[ ! -f compose.yaml ]]; then
  echo "Run this script from the top directory of the repository." >&2
  exit 1
fi
if [[ ! -f .env ]]; then
  echo "No .env file. Create it first: cp .env.example .env (then change the passwords)." >&2
  exit 1
fi

# Let the container write output/ as your own user (compose.yaml reads these two variables)
export HOST_UID="${HOST_UID:-$(id -u)}"
export HOST_GID="${HOST_GID:-$(id -g)}"
mkdir -p "$EVIDENCE_DIR" output

# Starts MySQL, waits until it is healthy, then runs the pipeline with DBHOST=db
docker compose run --rm -T --build etl 2>&1 | tee "$EVIDENCE_DIR/pipeline-run.txt"

# Query the database inside the db container; the password comes from that container's environment
docker compose exec -T db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u "$MYSQL_USER" "$MYSQL_DATABASE" --table -e "
  SHOW TABLES;
  SELECT * FROM airports_by_country;
  SELECT COUNT(*) AS airports_clean_rows FROM airports_clean;"' | tee "$EVIDENCE_DIR/mysql-query.txt"

cp output/run_metrics.json "$EVIDENCE_DIR/"
echo "Evidence saved in $EVIDENCE_DIR/"

if [[ "${1:-}" == "--keep" ]]; then
  echo "MySQL is still running. Remove it when you are done: docker compose down -v"
else
  docker compose down -v
fi
