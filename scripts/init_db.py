import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app, db
from app.models import User

def main():
    app = create_app()
    with app.app_context():
        db.create_all()

        username = app.config["ADMIN_USERNAME"]
        email = app.config["ADMIN_EMAIL"]
        password = app.config["ADMIN_PASSWORD"]

        admin = User.query.filter_by(email=email).first()
        if admin is None:
            admin = User(username=username, email=email, role="admin")
            admin.set_password(password)
            db.session.add(admin)
            db.session.commit()
            print(f"Created admin user: {email}")
        else:
            admin.username = username
            admin.role = "admin"
            admin.set_password(password)
            db.session.commit()
            print(f"Updated admin user: {email}")

        print("Database initialization completed.")


if __name__ == "__main__":
    main()
