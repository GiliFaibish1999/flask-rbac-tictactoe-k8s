import glob
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from flask import current_app, request, session

from app import db
from app.metrics import HONEYPOT_ATTEMPTS
from app.models import HoneypotAttempt


def _safe_ip_for_filename(ip_address: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]", "_", ip_address or "unknown")
    return cleaned[:80] or "unknown"


def get_client_ip() -> str:
    """Return the client IP, respecting a reverse proxy if one is configured."""
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.remote_addr or "unknown"


def _truncate(value: Any, max_length: int = 500) -> str:
    if value is None:
        return ""
    return str(value)[:max_length]


def _mask_password(value: str) -> str:
    if not value:
        return ""
    return "•" * min(len(value), 12)


def _build_record(
    *,
    attempted_username: str,
    attempted_password: str,
    submitted_answer: str,
    expected_answer: Optional[int],
) -> Dict[str, Any]:
    ip_address = get_client_ip()
    user_agent = request.user_agent
    try:
        captcha_valid = expected_answer is not None and int(submitted_answer) == int(expected_answer)
    except (TypeError, ValueError):
        captcha_valid = False

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "event": "honeypot_login_attempt",
        "path": request.path,
        "method": request.method,
        "ip": ip_address,
        "x_forwarded_for": _truncate(request.headers.get("X-Forwarded-For")),
        "host": _truncate(request.host),
        "referrer": _truncate(request.referrer),
        "browser": _truncate(user_agent.browser, 120),
        "browser_version": _truncate(user_agent.version, 120),
        "platform": _truncate(user_agent.platform, 120),
        "user_agent": _truncate(user_agent.string, 1000),
        "attempted_username": _truncate(attempted_username, 250),
        "attempted_password": _truncate(attempted_password, 250),
        "attempted_password_masked": _mask_password(_truncate(attempted_password, 250)),
        "captcha_submitted": _truncate(submitted_answer, 50),
        "captcha_expected": expected_answer,
        "captcha_valid": captcha_valid,
        "cookie_names": sorted(list(request.cookies.keys())),
        "session_keys": sorted(list(session.keys())),
    }


def _write_jsonl_record(record: Dict[str, Any]) -> None:
    log_dir = current_app.config["HONEYPOT_LOG_DIR"]
    os.makedirs(log_dir, mode=0o750, exist_ok=True)
    filename = f"{datetime.now(timezone.utc).strftime('%Y-%m-%d')}-{_safe_ip_for_filename(record['ip'])}.jsonl"
    filepath = os.path.join(log_dir, filename)
    with open(filepath, "a", encoding="utf-8") as log_file:
        log_file.write(json.dumps(record, ensure_ascii=False) + "\n")


def _write_database_record(record: Dict[str, Any]) -> HoneypotAttempt:
    attempt = HoneypotAttempt(
        timestamp_utc=datetime.now(timezone.utc),
        event=record["event"],
        path=record["path"],
        method=record["method"],
        ip=record["ip"],
        x_forwarded_for=record["x_forwarded_for"],
        host=record["host"],
        referrer=record["referrer"],
        browser=record["browser"],
        browser_version=record["browser_version"],
        platform=record["platform"],
        user_agent=record["user_agent"],
        attempted_username=record["attempted_username"],
        attempted_password=record["attempted_password"],
        attempted_password_masked=record["attempted_password_masked"],
        captcha_submitted=record["captcha_submitted"],
        captcha_expected=record["captcha_expected"],
        captcha_valid=record["captcha_valid"],
        cookie_names_json=json.dumps(record["cookie_names"]),
        session_keys_json=json.dumps(record["session_keys"]),
    )
    db.session.add(attempt)
    db.session.commit()
    return attempt


def log_honeypot_attempt(
    *,
    attempted_username: str,
    attempted_password: str,
    submitted_answer: str,
    expected_answer: Optional[int],
) -> Dict[str, Any]:
    """Store a fake-login attempt.

    Kubernetes default is database logging. JSONL remains available for local
    fallback or forensic comparison.
    """
    record = _build_record(
        attempted_username=attempted_username,
        attempted_password=attempted_password,
        submitted_answer=submitted_answer,
        expected_answer=expected_answer,
    )

    backend = current_app.config.get("HONEYPOT_LOG_BACKEND", "database")
    if backend == "jsonl":
        _write_jsonl_record(record)
    else:
        _write_database_record(record)

    HONEYPOT_ATTEMPTS.labels(
        browser=record.get("browser") or "unknown",
        platform=record.get("platform") or "unknown",
        captcha_valid=str(bool(record.get("captcha_valid"))).lower(),
    ).inc()
    return record


def _read_jsonl_attempts(limit: int) -> List[Dict[str, Any]]:
    log_dir = current_app.config["HONEYPOT_LOG_DIR"]
    if not os.path.isdir(log_dir):
        return []

    records: List[Dict[str, Any]] = []
    paths = sorted(glob.glob(os.path.join(log_dir, "*.jsonl")), reverse=True)
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as log_file:
                lines = log_file.readlines()
        except OSError:
            continue
        for line in reversed(lines):
            try:
                record = json.loads(line)
                record["attempted_password_masked"] = _mask_password(record.get("attempted_password", ""))
                records.append(record)
            except json.JSONDecodeError:
                continue
            if len(records) >= limit:
                return records
    return records


def read_honeypot_attempts(limit: int = 200) -> List[Dict[str, Any]]:
    """Read recent honeypot records for the admin dashboard."""
    backend = current_app.config.get("HONEYPOT_LOG_BACKEND", "database")
    if backend == "jsonl":
        return _read_jsonl_attempts(limit)

    return [
        attempt.to_dict()
        for attempt in HoneypotAttempt.query.order_by(HoneypotAttempt.timestamp_utc.desc()).limit(limit).all()
    ]
