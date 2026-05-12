from datetime import timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app, db
from app.models import Game, HoneypotAttempt, utcnow


def main():
    app = create_app()
    with app.app_context():
        now = utcnow()
        raw_cutoff = now - timedelta(hours=app.config["CLEANUP_HONEYPOT_RAW_PASSWORD_HOURS"])
        attempt_cutoff = now - timedelta(days=app.config["CLEANUP_HONEYPOT_ATTEMPTS_DAYS"])
        games_cutoff = now - timedelta(days=app.config["CLEANUP_FINISHED_GAMES_DAYS"])

        masked = (
            HoneypotAttempt.query
            .filter(HoneypotAttempt.created_at < raw_cutoff)
            .filter(HoneypotAttempt.attempted_password.isnot(None))
            .update({HoneypotAttempt.attempted_password: None}, synchronize_session=False)
        )

        deleted_attempts = (
            HoneypotAttempt.query
            .filter(HoneypotAttempt.created_at < attempt_cutoff)
            .delete(synchronize_session=False)
        )

        deleted_games = (
            Game.query
            .filter(Game.created_at < games_cutoff)
            .delete(synchronize_session=False)
        )

        db.session.commit()
        print(
            "cleanup completed: "
            f"masked_passwords={masked}, "
            f"deleted_attempts={deleted_attempts}, "
            f"deleted_games={deleted_games}"
        )


if __name__ == "__main__":
    main()
