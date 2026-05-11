from app import create_app, db
from app.models import User

app = create_app()


@app.cli.command("init-db")
def init_db():
    """Create database tables."""
    db.create_all()
    print("Database initialized.")


@app.cli.command("create-admin")
def create_admin():
    """Create a default admin user for local development."""
    username = app.config["ADMIN_USERNAME"]
    email = app.config["ADMIN_EMAIL"]
    password = app.config["ADMIN_PASSWORD"]

    existing = User.query.filter_by(email=email).first()
    if existing:
        print(f"Admin already exists: {email}")
        return

    admin = User(username=username, email=email, role="admin")
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    print(f"Created admin: {email}")


if __name__ == "__main__":
    with app.app_context():
        if app.config.get("AUTO_CREATE_TABLES"):
            db.create_all()
    app.run(debug=True)
