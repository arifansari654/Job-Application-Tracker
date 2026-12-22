import pytest

from app import Application, create_app, db


@pytest.fixture
def app():
    app = create_app({"SECRET_KEY": "test", "SQLALCHEMY_DATABASE_URI": "sqlite://",
                      "WTF_CSRF_ENABLED": False, "TESTING": True})
    with app.app_context():
        db.create_all()
        yield app


def login(client, name):
    creds = {"username": name, "password": "password123"}
    client.post("/register", data=creds)
    client.post("/login", data=creds)


def test_add_search_and_privacy(app):
    a, b = app.test_client(), app.test_client()
    login(a, "arif")
    a.post("/add", data={"company": "Acme", "role": "Developer", "status": "Applied",
                         "applied_on": "2026-12-01", "notes": ""})
    assert b"Acme" in a.get("/?q=acm").data
    assert b"Acme" not in a.get("/?status=Offer").data
    login(b, "other")
    item = Application.query.first()
    assert b.post(f"/delete/{item.id}").status_code == 404


def test_login_required(app):
    assert app.test_client().get("/").status_code == 302


def test_dashboard_interview_export_and_api(app):
    c = app.test_client()
    login(c, "arif")
    c.post("/add", data={"company": "=Acme", "role": "Dev", "status": "Applied",
                         "applied_on": "2026-12-01", "follow_up": "2026-12-05"})
    assert b"=Acme" in c.get("/dashboard").data
    c.post("/applications/1", data={"name": "HR", "held_on": "2026-12-10"})
    assert b"HR" in c.get("/applications/1").data
    assert b"'=Acme" in c.get("/export.csv").data
    token = c.post("/token").data.split(b"<code>")[1].split(b"</code>")[0].decode()
    auth = {"Authorization": f"Bearer {token}"}
    assert c.get("/api/applications").status_code == 401
    made = c.post("/api/applications", headers=auth,
                  json={"company": "Beta", "role": "SDE", "applied_on": "2026-12-02"})
    assert made.status_code == 201
    assert len(c.get("/api/applications", headers=auth).json["items"]) == 2
