# Evidence of runs

The scripts save evidence of the optional runs here, so it can be committed with the project:

| Folder or file | Made by | Contents |
| --- | --- | --- |
| `mysql/` | `bash scripts/mysql_run.sh` | pipeline log, a query of the MySQL tables, and `run_metrics.json` with `"database": {"loaded": true, ...}` |
| `ec2/` | `bash scripts/ec2_run.sh` on an EC2 instance | instance ID, type, and zone; test results; pipeline log; the output files |
| `ghcr-image.txt` | `docker buildx imagetools inspect ghcr.io/andrew-lohman123/airports-etl:1.0.0` | the published image's name, digest, and platforms |

GitHub Actions also keeps the output of every run as downloadable artifacts (`sample-run-output`, `mysql-run-evidence`) on the run's page under the **Actions** tab.
