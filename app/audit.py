import json

from flask import request
from flask_login import current_user

from app import db
from app.models import AuditEvent


def log_audit_event(event_type: str, details: dict | None = None) -> None:
    actor_id = current_user.id if getattr(current_user, "is_authenticated", False) else None
    event = AuditEvent(
        event_type=event_type,
        actor_user_id=actor_id,
        ip=request.remote_addr,
        user_agent=request.user_agent.string if request.user_agent else "",
        details_json=json.dumps(details or {}, sort_keys=True),
    )
    db.session.add(event)
    db.session.commit()
