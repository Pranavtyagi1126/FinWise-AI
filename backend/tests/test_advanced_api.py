"""Integration tests for the advanced modules: insights, twin, transactions,
copilot, goals, alerts, reports, security center and user isolation."""
import csv
import io

from app.main import app
from app.database.database import Base, get_db
from tests.test_api import client, engine, TestingSessionLocal, override_get_db  # noqa: F401


def _register(email="adv@example.com"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "name": "Adv User", "password": "pass12345",
    })
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _save_profile(headers):
    client.post("/api/v1/baseline", json={
        "monthly_income": 52000, "fixed_expenses": 16500, "current_savings": 84000,
        "minimum_buffer": 25000,
        "commitments": [
            {"name": "Phone EMI", "amount": 2100, "category": "emi"},
            {"name": "Netflix", "amount": 199, "category": "subscription"},
        ],
        "savings_goals": [
            {"name": "Laptop", "target_amount": 60000, "current_amount": 20000, "monthly_contribution": 5000},
        ],
    }, headers=headers)


def _upload_csv(headers, rows=None):
    if rows is None:
        rows = [
            ("2025-01-05", "Swiggy food order", "640", "debit"),
            ("2025-02-05", "Bigbasket grocery", "3100", "debit"),
            ("2025-03-05", "Amazon purchase", "1250", "debit"),
            ("2025-04-05", "Uber ride", "260", "debit"),
            ("2025-05-05", "Airtel recharge", "299", "debit"),
            ("2025-06-05", "Swiggy food order", "690", "debit"),
            ("2025-06-08", "Salary credit", "52000", "credit"),
        ]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(("date", "description", "amount", "type"))
    w.writerows(rows)
    files = {"file": ("statement.csv", buf.getvalue().encode(), "text/csv")}
    return client.post("/api/v1/transactions/upload", files=files, headers=headers)


# ── Insights ──────────────────────────────────────────────────────────────────

def test_insights_requires_auth():
    assert client.get("/api/v1/insights/summary").status_code == 401
    assert client.get("/api/v1/insights/risk").status_code == 401


def test_insights_summary_bundle():
    h = _register("insights@example.com")
    _save_profile(h)
    r = client.get("/api/v1/insights/summary", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["profile_ready"] is True
    assert data["monthly_surplus"] == 33201.0
    assert 0 <= data["health"]["score"] <= 100
    assert data["health"]["classification"] in ("Excellent", "Good", "Fair", "Needs Improvement", "Critical")
    assert data["risk"]["classification"] in ("low", "moderate", "high", "very_high")
    assert data["goals"][0]["name"] == "Laptop"
    assert data["emergency_fund"]["target_amount"] > 0
    assert isinstance(data["recommendations"], list)
    assert data["unread_alerts"] >= 0


def test_health_and_risk_endpoints():
    h = _register("hr@example.com")
    _save_profile(h)
    assert client.get("/api/v1/insights/health-score", headers=h).status_code == 200
    r = client.get("/api/v1/insights/risk", headers=h)
    assert r.status_code == 200
    indicators = r.json()["indicators"]
    assert indicators and all("reason" in i for i in indicators)


def test_recommendations_endpoint_requires_profile():
    h = _register("norec@example.com")
    assert client.get("/api/v1/insights/recommendations", headers=h).status_code == 400


# ── Digital twin ──────────────────────────────────────────────────────────────

def test_twin_requires_profile():
    h = _register("notwin@example.com")
    r = client.post("/api/v1/twin/simulate", json={"months": 6}, headers=h)
    assert r.status_code == 400


def test_twin_simulate_and_scenario_crud():
    h = _register("twin@example.com")
    _save_profile(h)
    payload = {
        "months": 6,
        "income_change_pct": -10,
        "additional_emi_amount": 40000,
        "additional_emi_tenure": 12,
        "additional_emi_rate": 12.0,
        "emergency_expense": 15000,
    }
    r = client.post("/api/v1/twin/simulate", json=payload, headers=h)
    assert r.status_code == 200
    data = r.json()
    assert len(data["baseline"]["rows"]) == 6
    assert data["scenario"]["monthly_surplus"] < data["baseline"]["monthly_surplus"]
    assert data["scenario"]["total_new_interest"] > 0

    payload["name"] = "Income dip + new laptop EMI"
    r2 = client.post("/api/v1/twin/scenarios", json=payload, headers=h)
    assert r2.status_code == 201
    sid = r2.json()["id"]
    assert r2.json()["result"]["scenario"]["rows"]

    listing = client.get("/api/v1/twin/scenarios", headers=h)
    assert any(s["id"] == sid for s in listing.json())

    assert client.delete(f"/api/v1/twin/scenarios/{sid}", headers=h).status_code == 204
    assert client.delete(f"/api/v1/twin/scenarios/{sid}", headers=h).status_code == 404


def test_twin_rejects_bad_payload():
    h = _register("twinbad@example.com")
    _save_profile(h)
    r = client.post("/api/v1/twin/simulate", json={"months": 5}, headers=h)
    assert r.status_code == 422
    r = client.post("/api/v1/twin/simulate", json={"months": 6, "purchase_mode": "lease"}, headers=h)
    assert r.status_code == 422


# ── Transactions ──────────────────────────────────────────────────────────────

def test_upload_rejects_non_csv():
    h = _register("badcsv@example.com")
    files = {"file": ("statement.xlsx", b"bytes", "application/octet-stream")}
    r = client.post("/api/v1/transactions/upload", files=files, headers=h)
    assert r.status_code == 200
    assert r.json()["ok"] is False


def test_upload_list_summary_and_isolation():
    h = _register("tx@example.com")
    _save_profile(h)
    r = _upload_csv(h)
    assert r.status_code == 200
    report = r.json()
    assert report["ok"] is True
    assert report["imported"] == 7

    # duplicate upload skips everything
    dup = _upload_csv(h)
    assert dup.json()["duplicates_skipped"] == 7
    assert dup.json()["imported"] == 0

    listing = client.get("/api/v1/transactions", headers=h)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 7
    types = {t["txn_type"] for t in body["items"]}
    assert types == {"income", "expense"}
    cats = {t["category"] for t in body["items"]}
    assert "dining" in cats and "groceries" in cats

    filtered = client.get("/api/v1/transactions", params={"txn_type": "expense", "category": "dining"}, headers=h)
    assert filtered.json()["total"] == 2

    summary = client.get("/api/v1/transactions/summary", headers=h)
    assert summary.status_code == 200
    s = summary.json()
    assert s["count"] == 7
    assert s["totals"]["income"] == 52000
    assert len(s["monthly"]) >= 1

    # Another user must not see these transactions
    other = _register("other@example.com")
    assert client.get("/api/v1/transactions", headers=other).json()["total"] == 0


def test_sample_data_endpoint_and_clear():
    h = _register("sample@example.com")
    r = client.post("/api/v1/transactions/sample", headers=h)
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert client.get("/api/v1/transactions", headers=h).json()["total"] > 50
    # anomaly pipeline ran
    flagged = client.get("/api/v1/transactions", params={"flag": "anomaly"}, headers=h).json()
    assert flagged["total"] >= 1
    assert client.delete("/api/v1/transactions/all", headers=h).status_code == 204
    assert client.get("/api/v1/transactions", headers=h).json()["total"] == 0


def test_analytics_endpoint_uses_transactions():
    h = _register("analytics@example.com")
    _save_profile(h)
    _upload_csv(h)
    r = client.get("/api/v1/insights/analytics", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["data_sufficiency"]["months_of_history"] >= 5
    assert data["cashflow_forecast"]


# ── Copilot ───────────────────────────────────────────────────────────────────

def test_copilot_chat_fallback_and_history():
    h = _register("chat@example.com")
    _save_profile(h)
    r = client.post("/api/v1/copilot/chat", json={"message": "Can I afford a big purchase?"}, headers=h)
    assert r.status_code == 200
    assert r.json()["reply"]
    assert r.json()["is_ai_generated"] is False  # no Groq key in tests

    r2 = client.post("/api/v1/copilot/chat", json={"message": "How much can I save in six months?"}, headers=h)
    assert "₹" in r2.json()["reply"]

    hist = client.get("/api/v1/copilot/history", headers=h)
    roles = [m["role"] for m in hist.json()]
    assert roles == ["user", "assistant", "user", "assistant"]

    assert client.delete("/api/v1/copilot/history", headers=h).status_code == 204
    assert client.get("/api/v1/copilot/history", headers=h).json() == []


def test_copilot_rejects_empty_message():
    h = _register("empty@example.com")
    assert client.post("/api/v1/copilot/chat", json={"message": "  "}, headers=h).status_code == 422


def test_copilot_suggestions_reflect_data():
    h = _register("sugg@example.com")
    _save_profile(h)
    r = client.get("/api/v1/copilot/suggestions", headers=h)
    assert r.status_code == 200
    assert len(r.json()["suggestions"]) >= 4


# ── Goals ─────────────────────────────────────────────────────────────────────

def test_goal_crud_contributions_emergency():
    h = _register("goals@example.com")
    _save_profile(h)
    r = client.post("/api/v1/goals", json={
        "name": "Trip", "target_amount": 120000, "current_amount": 10000,
        "monthly_contribution": 4000,
    }, headers=h)
    assert r.status_code == 201
    gid = r.json()["id"]
    assert r.json()["months_to_complete"] == 27.5

    patch = client.patch(f"/api/v1/goals/{gid}", json={"monthly_contribution": 8000}, headers=h)
    assert patch.json()["months_to_complete"] == 13.8

    contrib = client.post(f"/api/v1/goals/{gid}/contributions", json={"amount": 5000}, headers=h)
    assert contrib.status_code == 201
    assert client.get(f"/api/v1/goals/{gid}/contributions", headers=h).json()[0]["amount"] == 5000

    listing = client.get("/api/v1/goals", headers=h)
    trip = next(g for g in listing.json() if g["id"] == gid)
    assert trip["current_amount"] == 15000
    assert trip["progress_pct"] == 12.5

    ef = client.get("/api/v1/goals/emergency-fund", headers=h)
    assert ef.status_code == 200
    assert ef.json()["target_amount"] == (16500 + 2299) * 6

    assert client.delete(f"/api/v1/goals/{gid}", headers=h).status_code == 204
    assert client.delete(f"/api/v1/goals/{gid}", headers=h).status_code == 404


def test_goal_validation():
    h = _register("goalbad@example.com")
    assert client.post("/api/v1/goals", json={"name": "", "target_amount": 100}, headers=h).status_code == 422
    assert client.post("/api/v1/goals", json={"name": "X", "target_amount": -5}, headers=h).status_code == 422


# ── Alerts / automation ───────────────────────────────────────────────────────

def test_alerts_refresh_list_and_read():
    h = _register("alerts@example.com")
    _save_profile(h)
    r = client.post("/api/v1/alerts/refresh", headers=h)
    assert r.status_code == 200
    assert r.json()["total_alerts"] >= 2  # commitments renewed + goal unfunded none... at least payments

    listing = client.get("/api/v1/alerts", headers=h)
    assert listing.status_code == 200
    items = listing.json()
    assert items
    nid = items[0]["id"]
    assert client.post(f"/api/v1/alerts/{nid}/read", headers=h).status_code == 204
    assert client.post("/api/v1/alerts/read-all", headers=h).status_code == 204
    assert client.get("/api/v1/alerts", params={"unread_only": True}, headers=h).json() == []


# ── Reports ───────────────────────────────────────────────────────────────────

def test_reports_overview_and_csv_export():
    h = _register("reports@example.com")
    _save_profile(h)
    _upload_csv(h)
    r = client.get("/api/v1/reports/overview", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["health"]["score"] is not None
    assert data["risk"]["classification"]
    assert data["spending"]["transaction_count"] == 7

    csv_resp = client.get("/api/v1/reports/export/csv", params={"kind": "transactions"}, headers=h)
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"].startswith("text/csv")
    assert "Swiggy" in csv_resp.text

    summary_csv = client.get("/api/v1/reports/export/csv", params={"kind": "summary"}, headers=h)
    assert "Health score" in summary_csv.text


# ── Security center & isolation ───────────────────────────────────────────────

def test_security_overview_and_password_change():
    h = _register("sec@example.com")
    _save_profile(h)
    client.post("/api/v1/auth/login", json={"email": "sec@example.com", "password": "pass12345"})
    r = client.get("/api/v1/security/overview", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["authentication"]["method"].startswith("JWT")
    assert data["data_isolation"]["enforced"] is True
    assert any(e["event"] == "login_success" for e in data["recent_login_activity"])
    assert any(e["event"] == "register_success" for e in data["security_events"])
    assert isinstance(data["not_implemented"], list)  # honest capability reporting

    bad = client.post("/api/v1/security/change-password",
                      json={"current_password": "wrong", "new_password": "NewPass123"}, headers=h)
    assert bad.status_code == 400

    weak = client.post("/api/v1/security/change-password",
                       json={"current_password": "pass12345", "new_password": "short"}, headers=h)
    assert weak.status_code == 422

    good = client.post("/api/v1/security/change-password",
                       json={"current_password": "pass12345", "new_password": "NewPass123"}, headers=h)
    assert good.status_code == 204

    # old token still valid (stateless JWT), but login must use the new password
    login_new = client.post("/api/v1/auth/login", json={
        "email": "sec@example.com", "password": "NewPass123"})
    assert login_new.status_code == 200
    login_old = client.post("/api/v1/auth/login", json={
        "email": "sec@example.com", "password": "pass12345"})
    assert login_old.status_code == 401


def test_cross_user_isolation_on_every_personal_route():
    a = _register("iso-a@example.com")
    b = _register("iso-b@example.com")
    _save_profile(a)
    client.post("/api/v1/goals", json={"name": "A goal", "target_amount": 10000}, headers=a)
    client.post("/api/v1/twin/scenarios", json={"months": 3, "name": "A scenario"}, headers=a)
    _upload_csv(a)
    client.post("/api/v1/decisions/log", json={
        "item_name": "Phone", "purchase_amount": 1000, "purchase_type": "upfront",
        "final_decision": "proceed"}, headers=a)

    # user B sees none of A's personal records
    assert client.get("/api/v1/decisions/log", headers=b).json() == []
    assert client.get("/api/v1/goals", headers=b).json() == []
    assert client.get("/api/v1/twin/scenarios", headers=b).json() == []
    assert client.get("/api/v1/transactions", headers=b).json()["total"] == 0
    assert client.get("/api/v1/copilot/history", headers=b).json() == []
    assert client.get("/api/v1/baseline", headers=b).status_code == 404

    # B cannot mutate A's goal (unknown id → 404, never a cross-user write)
    goals_a = client.get("/api/v1/goals", headers=a).json()
    gid = goals_a[0]["id"]
    assert client.patch(f"/api/v1/goals/{gid}", json={"target_amount": 1}, headers=b).status_code == 404
    assert client.delete(f"/api/v1/goals/{gid}", headers=b).status_code == 404


def test_invalid_token_rejected():
    r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert r.status_code in (401, 403)
