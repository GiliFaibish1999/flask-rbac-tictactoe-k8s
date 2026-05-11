import time

from flask import Response, g, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from sqlalchemy import text

from app import db

HTTP_REQUESTS = Counter(
    "flask_http_requests_total",
    "Total Flask HTTP requests",
    ["method", "endpoint", "status"],
)
HTTP_LATENCY = Histogram(
    "flask_http_request_duration_seconds",
    "Flask HTTP request duration in seconds",
    ["method", "endpoint"],
)
HONEYPOT_ATTEMPTS = Counter(
    "honeypot_attempts_total",
    "Total honeypot login attempts",
    ["browser", "platform", "captcha_valid"],
)
REAL_LOGIN_ATTEMPTS = Counter(
    "real_login_attempts_total",
    "Total real login attempts",
    ["result"],
)
GAMES_CREATED = Counter("games_created_total", "Finished games created")
GAMES_DELETED = Counter("games_deleted_total", "Games deleted by admin")
APP_DB_READY = Gauge("app_db_ready", "1 when the app can query the database, otherwise 0")


def init_metrics(app):
    @app.before_request
    def _metrics_start_timer():
        g._metrics_start = time.perf_counter()

    @app.after_request
    def _metrics_record_response(response):
        if request.path != "/metrics":
            endpoint = request.endpoint or "unknown"
            HTTP_REQUESTS.labels(request.method, endpoint, str(response.status_code)).inc()
            elapsed = time.perf_counter() - getattr(g, "_metrics_start", time.perf_counter())
            HTTP_LATENCY.labels(request.method, endpoint).observe(elapsed)
        return response


def metrics_response():
    try:
        db.session.execute(text("SELECT 1"))
        APP_DB_READY.set(1)
    except Exception:
        APP_DB_READY.set(0)
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)
