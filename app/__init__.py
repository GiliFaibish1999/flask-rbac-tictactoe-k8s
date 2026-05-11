from flask import Flask
from flask_bcrypt import Bcrypt
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from config import Config


db = SQLAlchemy()
bcrypt = Bcrypt()
login_manager = LoginManager()
login_manager.login_view = "main.loguser"
login_manager.login_message_category = "info"


def create_app(config_class=Config):
    """Application factory.

    Production/Kubernetes startup should not silently mutate the database schema.
    The Kubernetes init Job runs scripts/init_db.py before the web Deployment starts.
    For local development only, set AUTO_CREATE_TABLES=true.
    """
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)

    from app.routes import main
    app.register_blueprint(main)

    from app.metrics import init_metrics
    init_metrics(app)

    if app.config.get("AUTO_CREATE_TABLES"):
        with app.app_context():
            db.create_all()

    return app
