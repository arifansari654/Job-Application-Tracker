"""Dashboard, interview rounds, CSV export and REST API."""
import csv
import hashlib
import io
import secrets
from datetime import date

from flask import (Blueprint, Response, abort, flash, g, jsonify,
                   redirect, render_template, request, url_for)

from app import (STATUSES, Application, Interview, User, csrf, db,
                 login_required, own_application, validate)

web = Blueprint("web", __name__)
api = Blueprint("api", __name__, url_prefix="/api")
csrf.exempt(api)  # the API uses a bearer token, not cookies


def mine():
    return Application.query.filter_by(user_id=g.user.id)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


@web.route("/dashboard")
@login_required
def dashboard():
    counts = dict(db.session.query(Application.status, db.func.count())
                  .filter(Application.user_id == g.user.id)
                  .group_by(Application.status).all())
    total = sum(counts.values())
    replied = total - counts.get("Applied", 0)
    due = (mine().filter(Application.follow_up <= date.today(),
                         Application.status.in_(["Applied", "Interview"]))
           .order_by(Application.follow_up).all())
    return render_template("dashboard.html", statuses=STATUSES, counts=counts, total=total,
                           rate=round(100 * replied / total) if total else 0, due=due)


@web.route("/applications/<int:app_id>", methods=["GET", "POST"])
@login_required
def detail(app_id):
    item = own_application(app_id)
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:80]
        try:
            held_on = date.fromisoformat(request.form.get("held_on", ""))
        except ValueError:
            held_on = None
        if name and held_on:
            item.interviews.append(Interview(name=name, held_on=held_on,
                                             feedback=request.form.get("feedback", "").strip()))
            db.session.commit()
            return redirect(url_for("web.detail", app_id=item.id))
        flash("Enter a round name and a date.")
    return render_template("detail.html", item=item)


def safe_cell(value):
    """Stop spreadsheet apps from running cell text as a formula."""
    text = str(value or "")
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


@web.route("/export.csv")
@login_required
def export():
    out = io.StringIO()
    writer = csv.writer(out)
    fields = ["company", "role", "status", "applied_on", "follow_up", "notes"]
    writer.writerow(fields)
    for item in mine().all():
        writer.writerow([safe_cell(getattr(item, f)) for f in fields])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=applications.csv"})


@web.route("/token", methods=["GET", "POST"])
@login_required
def token():
    new = None
    if request.method == "POST":
        new = secrets.token_urlsafe(32)
        g.user.token_hash = token_hash(new)
        db.session.commit()
    return render_template("token.html", token=new)


def api_user():
    scheme, _, value = request.headers.get("Authorization", "").partition(" ")
    user = User.query.filter_by(token_hash=token_hash(value)).first() if value else None
    if scheme != "Bearer" or user is None:
        abort(401)
    return user


def to_json(a):
    return {"id": a.id, "company": a.company, "role": a.role, "status": a.status,
            "applied_on": a.applied_on.isoformat(),
            "follow_up": a.follow_up.isoformat() if a.follow_up else None, "notes": a.notes}


@api.route("/applications", methods=["GET", "POST"])
def applications():
    user = api_user()
    if request.method == "GET":
        page = Application.query.filter_by(user_id=user.id).order_by(Application.id).paginate(
            per_page=20, error_out=False)
        return jsonify(items=[to_json(a) for a in page.items], page=page.page, pages=page.pages)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error="Send a JSON object."), 400
    data, error = validate(body)
    if error:
        return jsonify(error=error), 400
    item = Application(user_id=user.id, **data)
    db.session.add(item)
    db.session.commit()
    return jsonify(to_json(item)), 201
