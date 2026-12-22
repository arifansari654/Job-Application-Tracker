"""Job Application Tracker: Flask + MySQL."""
import os
from datetime import date
from functools import wraps

from dotenv import load_dotenv
from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from sqlalchemy import or_
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()
db = SQLAlchemy()
csrf = CSRFProtect()
STATUSES = ["Applied", "Interview", "Offer", "Rejected"]


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    token_hash = db.Column(db.String(64), index=True)


class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    company = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(120), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Applied")
    applied_on = db.Column(db.Date, nullable=False, default=date.today)
    notes = db.Column(db.Text, nullable=False, default="")
    follow_up = db.Column(db.Date)
    interviews = db.relationship("Interview", cascade="all, delete-orphan",
                                 order_by="Interview.held_on")


class Interview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey("application.id"), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    held_on = db.Column(db.Date, nullable=False)
    feedback = db.Column(db.Text, nullable=False, default="")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def validate(f):
    """Validate application fields from a form or JSON. Returns (data, error)."""
    data = {k: str(f.get(k) or "").strip() for k in ("company", "role", "status", "notes")}
    data["status"] = data["status"] or "Applied"
    if not data["company"] or not data["role"]:
        return None, "Company and role are required."
    if len(data["company"]) > 120 or len(data["role"]) > 120:
        return None, "Company and role must be 120 characters or fewer."
    if data["status"] not in STATUSES:
        return None, "Choose a valid status."
    try:
        data["applied_on"] = date.fromisoformat(str(f.get("applied_on") or ""))
        follow = str(f.get("follow_up") or "")
        data["follow_up"] = date.fromisoformat(follow) if follow else None
    except ValueError:
        return None, "Enter a valid date."
    return data, None


def own_application(app_id):
    item = db.session.get(Application, app_id)
    if item is None or item.user_id != g.user.id:
        abort(404)
    return item


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL"),
    )
    app.config.update(config or {})
    if not app.config["SECRET_KEY"] or not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("Set SECRET_KEY and DATABASE_URL in your .env file.")
    db.init_app(app)
    csrf.init_app(app)

    @app.before_request
    def load_user():
        uid = session.get("user_id")
        g.user = db.session.get(User, uid) if uid else None

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if not 3 <= len(name) <= 80 or len(password) < 8:
                flash("Use a username of 3+ characters and a password of 8+.")
            elif User.query.filter_by(username=name).first():
                flash("That username is taken.")
            else:
                db.session.add(User(username=name, password_hash=generate_password_hash(password)))
                db.session.commit()
                flash("Account created. Log in.")
                return redirect(url_for("login"))
        return render_template("auth.html", title="Create account")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
            if user and check_password_hash(user.password_hash, request.form.get("password", "")):
                session.clear()
                session["user_id"] = user.id
                return redirect(url_for("index"))
            flash("Wrong username or password.")
        return render_template("auth.html", title="Log in")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/")
    @login_required
    def index():
        q = request.args.get("q", "").strip()
        status = request.args.get("status", "")
        query = Application.query.filter_by(user_id=g.user.id)
        if q:
            query = query.filter(or_(Application.company.contains(q, autoescape=True),
                                     Application.role.contains(q, autoescape=True)))
        if status in STATUSES:
            query = query.filter_by(status=status)
        page = query.order_by(Application.applied_on.desc()).paginate(per_page=10, error_out=False)
        return render_template("index.html", items=page.items, page=page, q=q, status=status, statuses=STATUSES)

    def save(item):
        if request.method == "POST":
            data, error = validate(request.form)
            if error:
                flash(error)
            else:
                for key, value in data.items():
                    setattr(item, key, value)
                db.session.add(item)
                db.session.commit()
                return redirect(url_for("index"))
        return render_template("form.html", item=item, statuses=STATUSES, today=date.today())

    @app.route("/add", methods=["GET", "POST"])
    @login_required
    def add():
        return save(Application(user_id=g.user.id))

    @app.route("/edit/<int:app_id>", methods=["GET", "POST"])
    @login_required
    def edit(app_id):
        return save(own_application(app_id))

    @app.post("/delete/<int:app_id>")
    @login_required
    def delete(app_id):
        db.session.delete(own_application(app_id))
        db.session.commit()
        return redirect(url_for("index"))

    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        print("Tables created.")

    from extras import api, web
    app.register_blueprint(web)
    app.register_blueprint(api)
    return app
