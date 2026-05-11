# Flask RBAC Tic-Tac-Toe Honeypot

A Flask-based RBAC Tic-Tac-Toe application with a built-in login honeypot, PostgreSQL persistence, Kubernetes deployment manifests, Prometheus metrics, and scheduled cleanup support.

This repository contains the **application layer only**. It is intended to run in a segmented lab or private Kubernetes environment, but the code can also run locally for development.

<img src="./pics/app-dia.png" alt="app"/>

## What this app does

The application has two login surfaces:

| Route | Purpose |
|---|---|
| `/login` | Honeypot login page. Captures suspicious login attempts. |
| `/loguser` | Real application login page. |
| `/admin` | Admin dashboard. |
| `/admin/honeypot` | Admin view of captured honeypot attempts. |
| `/games` | User game history. |
| `/healthz` | Liveness endpoint for Kubernetes. |
| `/readyz` | Readiness endpoint that checks database connectivity. |
| `/metrics` | Prometheus metrics endpoint. |

The honeypot is designed for controlled security-lab demonstrations. When a client submits credentials to `/login`, the app records metadata such as timestamp, source headers, browser/user-agent details, attempted username, masked password data, and CAPTCHA result. The real user flow uses `/loguser`.

## Key features

- Flask application factory structure.
- Role-based access control with normal users and admins.
- Tic-Tac-Toe game flow with persistent game history.
- Honeypot login route separated from the real login route.
- PostgreSQL-backed honeypot logging.
- Prometheus metrics for app health and security events.
- Kubernetes manifests for namespace, secrets, config, init job, deployment, NodePort service, and cleanup CronJob.
- Cleanup script for old games and sensitive honeypot fields.
- Dockerfile and Gunicorn configuration for containerized deployment.

## Configuration

The application is configured through environment variables.

| Variable | Purpose | Example |
|---|---|---|
| `SECRET_KEY` | Flask session secret | `change-me` |
| `DATABASE_URL` | SQLAlchemy database URL | `postgresql+psycopg2://rbac_app:<password>@10.10.20.10:5432/rbac_lab` |
| `HONEYPOT_LOG_BACKEND` | Honeypot backend | `database` |
| `HONEYPOT_RESPONSE_DELAY_SECONDS` | Optional delay for honeypot responses | `0.25` |
| `ADMIN_USERNAME` | Initial admin username | `admin` |
| `ADMIN_EMAIL` | Initial admin email | `admin@example.com` |
| `ADMIN_PASSWORD` | Initial admin password | `change-me` |
| `CLEANUP_FINISHED_GAMES_DAYS` | Days to keep finished games | `30` |
| `CLEANUP_HONEYPOT_RAW_PASSWORD_HOURS` | Hours to keep sensitive password fields before masking | `24` |
| `CLEANUP_HONEYPOT_ATTEMPTS_DAYS` | Days to keep honeypot attempts | `90` |

For local development, the app can fall back to SQLite. For Kubernetes/lab deployment, use PostgreSQL.

## Local development

Create a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Set local development variables:

```bash
export SECRET_KEY="dev-change-me"
export AUTO_CREATE_TABLES="true"
export HONEYPOT_LOG_BACKEND="database"
```

Run the app:

```bash
python run.py
```

Open:

```text
http://127.0.0.1:5000/login
http://127.0.0.1:5000/loguser
http://127.0.0.1:5000/metrics
```

## Docker build

Build the container image:

```bash
docker build -t rbac-lab-web:local .
```

Run locally with SQLite:

```bash
docker run --rm -p 8000:8000 \
  -e SECRET_KEY="dev-change-me" \
  -e AUTO_CREATE_TABLES="true" \
  rbac-lab-web:local
```

Open:

```text
http://127.0.0.1:8000/login
```

## Kubernetes deployment

The included Kubernetes manifests are designed for a private lab cluster. The default service type is `NodePort`, so the application can be reached through the Kubernetes node IP.

Example target URL:

```text
http://<kubernetes-node-ip>:30080/login
```

Create your real secret file from the example:

```bash
cp k8s/01-secret.example.yaml k8s/01-secret.yaml
nano k8s/01-secret.yaml
```

Deploy from the application root on the Kubernetes node:

```bash
chmod +x deploy/*.sh
./deploy/rbac-app-deploy.sh
```

Validate:

```bash
./deploy/rbac-app-check.sh
kubectl -n rbac-lab get pods -o wide
kubectl -n rbac-lab get svc
kubectl -n rbac-lab logs deploy/rbac-web
```

Expected Kubernetes objects:

```text
namespace/rbac-lab
secret/rbac-app-secret
configmap/rbac-app-config
job/rbac-db-init
deployment/rbac-web
service/rbac-web
cronjob/rbac-cleanup
```

## Database initialization

The database server should already exist before deploying the app. The app deployment uses a Kubernetes Job to initialize the application schema and initial admin user.

The init job runs:

```text
scripts/init_db.py
```

It creates the application tables and ensures that an initial admin account exists using the configured environment variables.

## Honeypot test flow

A typical lab test:

1. Open `/login` from a browser or minimal browser client.
2. Submit fake credentials.
3. The app records a `HoneypotAttempt` row in PostgreSQL.
4. Log in through `/loguser` as an admin.
5. Open `/admin/honeypot`.
6. Confirm that the attempt appears with timestamp, source metadata, and browser/user-agent details.

Example with curl:

```bash
curl -i http://<kubernetes-node-ip>:30080/login
```

When testing multiple browsers, compare `User-Agent`, browser, platform, and timestamp fields in `/admin/honeypot`.

## Prometheus monitoring

The app exposes metrics at:

```text
/metrics
```

Metrics include request counters, honeypot attempt counters, real-login counters, game counters, and database readiness indicators.

Prometheus scrape example:

```yaml
scrape_configs:
  - job_name: rbac-web
    metrics_path: /metrics
    static_configs:
      - targets:
          - "<kubernetes-node-ip>:30080"
```

Alert-rule examples are included in:

```text
monitoring/rbac-lab-rules.yml
```

## Cleanup

The cleanup logic is implemented in:

```text
scripts/cleanup_old_data.py
```

The Kubernetes CronJob runs it on a schedule. Its purpose is to:

- remove old finished games,
- mask or remove sensitive honeypot password fields after a short period,
- optionally remove old honeypot attempts after the configured retention window.

Prometheus should alert on growth or storage pressure; the CronJob should perform controlled cleanup. This keeps monitoring and destructive actions separate.

