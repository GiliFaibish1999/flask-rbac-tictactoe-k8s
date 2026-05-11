import json
import random
import time

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import text

from app import db
from app.decorators import role_required
from app.forms import LoginForm, NewGameForm, RegistrationForm
from app.game_logic import (
    COMPUTER,
    USER,
    board_to_state,
    computer_move,
    empty_board,
    make_move,
    state_to_board,
    winner,
)
from app.honeypot import log_honeypot_attempt, read_honeypot_attempts
from app.metrics import GAMES_CREATED, GAMES_DELETED, REAL_LOGIN_ATTEMPTS, metrics_response
from app.models import Game, GameResult, User

main = Blueprint("main", __name__)


def _session_game():
    return session.get("current_game")


def _save_session_game(game):
    session["current_game"] = game
    session.modified = True


def _clear_session_game():
    session.pop("current_game", None)
    session.modified = True


def _result_from_winner(result):
    if result == USER:
        return GameResult.USER_WIN
    if result == COMPUTER:
        return GameResult.COMPUTER_WIN
    return GameResult.TIE


def _persist_finished_game(game):
    board = state_to_board(game["board_state"])
    result = winner(board)
    if not result:
        return None

    saved = Game(
        user_id=current_user.id,
        difficulty=game["difficulty"],
        board_state=game["board_state"],
        result=_result_from_winner(result),
        moves_json=json.dumps(game["moves"]),
    )
    db.session.add(saved)
    db.session.commit()
    GAMES_CREATED.inc()
    _clear_session_game()
    return saved


@main.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return render_template("index.html")


@main.route("/healthz")
def healthz():
    return jsonify(status="ok", component="rbac-honeypot-app")


@main.route("/readyz")
def readyz():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ready", database="ok")
    except Exception as exc:
        return jsonify(status="not-ready", database="error", error=str(exc)), 503


@main.route("/metrics")
def metrics():
    return metrics_response()


@main.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(username=form.username.data, email=form.email.data, role="user")
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash("Your account has been created. You can now log in.", "success")
        return redirect(url_for("main.loguser"))
    return render_template("register.html", form=form, title="Register")


def _new_honeypot_challenge():
    left = random.randint(1, 9)
    right = random.randint(1, 9)
    session["honeypot_captcha_answer"] = left + right
    session["honeypot_captcha_challenge"] = f"{left} + {right}"
    session.modified = True
    return left, right


@main.route("/login", methods=["GET", "POST"])
def login():
    """Decoy login page. The real login is intentionally moved to /loguser."""
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    error_message = None
    if request.method == "POST":
        expected_answer = session.get("honeypot_captcha_answer")
        log_honeypot_attempt(
            attempted_username=request.form.get("username", ""),
            attempted_password=request.form.get("password", ""),
            submitted_answer=request.form.get("answer", ""),
            expected_answer=expected_answer,
        )
        delay = current_app.config.get("HONEYPOT_RESPONSE_DELAY_SECONDS", 0)
        if delay:
            time.sleep(float(delay))
        error_message = "Invalid username or password."

    left, right = _new_honeypot_challenge()
    return render_template(
        "honeypot_login.html",
        title="Login",
        left=left,
        right=right,
        error_message=error_message,
    )


@main.route("/loguser", methods=["GET", "POST"])
def loguser():
    """Real application login page."""
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            REAL_LOGIN_ATTEMPTS.labels(result="success").inc()
            return redirect(request.args.get("next") or url_for("main.dashboard"))
        REAL_LOGIN_ATTEMPTS.labels(result="failure").inc()
        flash("Login unsuccessful. Please check email and password.", "danger")
    return render_template("login.html", form=form, title="Login")


@main.route("/logout")
def logout():
    _clear_session_game()
    logout_user()
    return redirect(url_for("main.index"))


@main.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@main.route("/games")
@login_required
def games():
    if current_user.is_admin:
        games_list = Game.newest_first()
    else:
        games_list = Game.query.filter_by(user_id=current_user.id).order_by(Game.created_at.desc()).all()
    return render_template("games.html", games=games_list)


@main.route("/games/<int:game_id>/delete", methods=["POST"])
@login_required
@role_required("admin")
def delete_game(game_id):
    game = db.session.get(Game, game_id)
    if game is None:
        flash("Game not found.", "danger")
        return redirect(url_for("main.games"))
    db.session.delete(game)
    db.session.commit()
    GAMES_DELETED.inc()
    flash("Game deleted.", "success")
    return redirect(url_for("main.games"))


@main.route("/game/new", methods=["GET", "POST"])
@login_required
def new_game():
    form = NewGameForm()
    if form.validate_on_submit():
        game = {
            "difficulty": form.difficulty.data,
            "board_state": board_to_state(empty_board()),
            "moves": [],
        }
        _save_session_game(game)
        return redirect(url_for("main.play_game"))
    return render_template("new_game.html", form=form)


@main.route("/game/cancel", methods=["POST"])
@login_required
def cancel_game():
    _clear_session_game()
    flash("Game cancelled. Unfinished games are not saved.", "info")
    return redirect(url_for("main.dashboard"))


@main.route("/game/play", methods=["GET", "POST"])
@login_required
def play_game():
    game = _session_game()
    if not game:
        flash("Start a new game first.", "info")
        return redirect(url_for("main.new_game"))

    board = state_to_board(game["board_state"])
    result = winner(board)
    saved_game = None

    if request.method == "POST" and not result:
        try:
            position = int(request.form.get("position"))
            make_move(board, position, USER)
            game["moves"].append({"player": "user", "position": position})
            result = winner(board)

            if not result:
                bot_pos = computer_move(board, game["difficulty"])
                if bot_pos is not None:
                    make_move(board, bot_pos, COMPUTER)
                    game["moves"].append({"player": "computer", "position": bot_pos})
                result = winner(board)

            game["board_state"] = board_to_state(board)
            _save_session_game(game)

            if result:
                saved_game = _persist_finished_game(game)
                flash("Game finished and saved.", "success")
        except (TypeError, ValueError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "play_game.html",
        board=board,
        game=game,
        result=result,
        saved_game=saved_game,
    )


@main.route("/admin")
@login_required
@role_required("admin")
def admin_dashboard():
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin.html", users=users)


@main.route("/admin/honeypot")
@login_required
@role_required("admin")
def honeypot_attempts():
    attempts = read_honeypot_attempts(limit=200)
    return render_template("honeypot_attempts.html", attempts=attempts)


@main.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@login_required
@role_required("admin")
def delete_user(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        flash("User not found.", "danger")
        return redirect(url_for("main.admin_dashboard"))
    if user.id == current_user.id:
        flash("You cannot delete your own account while logged in.", "danger")
        return redirect(url_for("main.admin_dashboard"))
    db.session.delete(user)
    db.session.commit()
    flash("User deleted.", "success")
    return redirect(url_for("main.admin_dashboard"))


@main.route("/admin/users/<int:user_id>/role", methods=["POST"])
@login_required
@role_required("admin")
def change_user_role(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        flash("User not found.", "danger")
        return redirect(url_for("main.admin_dashboard"))
    new_role = request.form.get("role")
    if new_role not in {"user", "admin"}:
        flash("Invalid role.", "danger")
        return redirect(url_for("main.admin_dashboard"))
    user.role = new_role
    db.session.commit()
    flash("Role updated.", "success")
    return redirect(url_for("main.admin_dashboard"))
