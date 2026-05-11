from datetime import datetime, timezone
from enum import Enum

from flask_login import UserMixin

from app import bcrypt, db, login_manager


def utcnow():
    return datetime.now(timezone.utc)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class User(db.Model, UserMixin):
    """RBAC user table. Role is simplified to a string to keep the lab readable."""

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    games = db.relationship("Game", backref="user", lazy=True, cascade="all, delete-orphan")

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

    def has_role(self, role_name):
        return self.role.lower() == role_name.lower()

    @property
    def is_admin(self):
        return self.has_role("admin")


class GameResult(Enum):
    USER_WIN = "USER_WIN"
    COMPUTER_WIN = "COMPUTER_WIN"
    TIE = "TIE"


class Game(db.Model):
    """Finished Tic-Tac-Toe games only. Unfinished games are kept in session."""

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    difficulty = db.Column(db.String(20), nullable=False)
    board_state = db.Column(db.String(9), nullable=False)
    result = db.Column(db.Enum(GameResult), nullable=False)
    moves_json = db.Column(db.Text, nullable=False, default="[]")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    @classmethod
    def newest_first(cls):
        return cls.query.order_by(cls.created_at.desc()).all()


class HoneypotAttempt(db.Model):
    """Database-backed decoy login attempts.

    This replaces local JSONL honeypot files so that Kubernetes pod restarts and
    multiple replicas do not lose or split honeypot evidence.
    """

    __tablename__ = "honeypot_attempts"

    id = db.Column(db.Integer, primary_key=True)
    timestamp_utc = db.Column(db.DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    event = db.Column(db.String(80), nullable=False, default="honeypot_login_attempt")
    path = db.Column(db.String(255), nullable=False)
    method = db.Column(db.String(16), nullable=False)
    ip = db.Column(db.String(80), index=True, nullable=False)
    x_forwarded_for = db.Column(db.String(500), nullable=True)
    host = db.Column(db.String(255), nullable=True)
    referrer = db.Column(db.String(500), nullable=True)
    browser = db.Column(db.String(120), nullable=True)
    browser_version = db.Column(db.String(120), nullable=True)
    platform = db.Column(db.String(120), nullable=True)
    user_agent = db.Column(db.Text, nullable=True)
    attempted_username = db.Column(db.String(250), nullable=True)

    # Keep raw value only temporarily. The cleanup CronJob clears this field.
    attempted_password = db.Column(db.String(250), nullable=True)
    attempted_password_masked = db.Column(db.String(32), nullable=True)

    captcha_submitted = db.Column(db.String(50), nullable=True)
    captcha_expected = db.Column(db.Integer, nullable=True)
    captcha_valid = db.Column(db.Boolean, nullable=False, default=False)
    cookie_names_json = db.Column(db.Text, nullable=False, default="[]")
    session_keys_json = db.Column(db.Text, nullable=False, default="[]")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "timestamp_utc": self.timestamp_utc.isoformat() if self.timestamp_utc else "",
            "event": self.event,
            "path": self.path,
            "method": self.method,
            "ip": self.ip,
            "x_forwarded_for": self.x_forwarded_for or "",
            "host": self.host or "",
            "referrer": self.referrer or "",
            "browser": self.browser or "",
            "browser_version": self.browser_version or "",
            "platform": self.platform or "",
            "user_agent": self.user_agent or "",
            "attempted_username": self.attempted_username or "",
            "attempted_password_masked": self.attempted_password_masked or "",
            "captcha_submitted": self.captcha_submitted or "",
            "captcha_expected": self.captcha_expected,
            "captcha_valid": bool(self.captcha_valid),
        }


class AuditEvent(db.Model):
    """Small audit trail for security-relevant application events."""

    __tablename__ = "audit_events"

    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(db.String(80), nullable=False, index=True)
    actor_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    ip = db.Column(db.String(80), nullable=True)
    user_agent = db.Column(db.Text, nullable=True)
    details_json = db.Column(db.Text, nullable=False, default="{}")
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False, index=True)
