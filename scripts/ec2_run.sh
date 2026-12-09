#!/usr/bin/env bash
# Run the tests and the pipeline on an EC2 instance, and save evidence of the run in evidence/ec2/.
#
# Start an instance with Docker as in Class 09, Part 3 ("Docker on an EC2 instance"),
# connect with ssh, and on the instance:
#
#   git clone https://github.com/andrew-lohman123/airports-etl-pipeline.git
#   cd airports-etl-pipeline
#   bash scripts/ec2_run.sh                                              # builds the image
#   bash scripts/ec2_run.sh ghcr.io/andrew-lohman123/airports-etl:1.0.0  # or pulls the published one
#
# Then copy evidence/ec2/ to your computer with scp (see README.md) before you terminate the instance.

set -euo pipefail

IMAGE="${1:-airports-etl:1.0.0}"
EVIDENCE_DIR="evidence/ec2"
METADATA="http://169.254.169.254/latest"

if [[ ! -f Dockerfile ]]; then
  echo "Run this script from the top directory of the repository." >&2
  exit 1
fi
mkdir -p "$EVIDENCE_DIR" output

# Which machine ran the pipeline, from the instance metadata service (IMDSv2)
token=$(curl -sS -X PUT "$METADATA/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
metadata() {
  curl -sS -H "X-aws-ec2-metadata-token: $token" "$METADATA/meta-data/$1"
}
{
  echo "date_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "instance_id: $(metadata instance-id)"
  echo "instance_type: $(metadata instance-type)"
  echo "availability_zone: $(metadata placement/availability-zone)"
  echo "architecture: $(uname -m)"
  echo "docker_server: $(docker version --format '{{.Server.Version}}')"
  echo "image: $IMAGE"
} | tee "$EVIDENCE_DIR/instance.txt"

if [[ "$IMAGE" == ghcr.io/* ]]; then
  docker pull "$IMAGE"
else
  docker build -t "$IMAGE" .
fi

docker run --rm --entrypoint pytest "$IMAGE" 2>&1 | tee "$EVIDENCE_DIR/tests.txt"

docker run --rm --user "$(id -u):$(id -g)" \
  -v "$PWD/data":/app/data:ro -v "$PWD/output":/app/output \
  "$IMAGE" 2>&1 | tee "$EVIDENCE_DIR/pipeline-run.txt"

ls -l output | tee "$EVIDENCE_DIR/output-listing.txt"
cp output/*.csv output/*.json "$EVIDENCE_DIR/"
echo "Evidence saved in $EVIDENCE_DIR/"
