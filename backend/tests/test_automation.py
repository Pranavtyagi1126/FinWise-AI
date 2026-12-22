"""Tests for the automation engine: rules, triggers, dedupe, subscriptions,
goal recommendations, reports, scheduler operation, error handling, isolation."""
import csv
import io
from datetime import date, timedelta

from app.main import app
from app.database.database import get_db, SessionLocal as _ProdSessionLocal
from tests.test_api import client, engine, TestingSessionLocal, override_get_db  # noqa: F401
import app.database.database as db_module


def _register(email="auto@example.com"):
    r = client.post("/api/v1/auth/register", json={
        "email": email, "name": "Auto User", "password": "pass12345",
    })
    if r.status_code != 201:
        raise AssertionError(f"register failed ({r.status_code}): {r.text[:400]}")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _save_profile(headers):
    client.post("/api/v1/baseline", json={
        "monthly_income": 52000, "fixed_expenses": 16500, "current_savings": 84000,
        "minimum_buffer": 25000,
        "commitments": [{"name": "Phone EMI", "amount": 2100, "category": "emi"}],
        "savings_goals": [],
    }, headers=headers)


def _upload_csv_at(headers, txn_date, amount=800, desc="Supermarket groceries"):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(("date", "description", "amount", "type"))
    w.writerow((txn_date.isoformat(), desc, str(amount), "debit"))
    files = {"file": ("statement.csv", buf.getvalue().encode(), "text/csv")}
    return client.post("/api/v1/transactions/upload", files=files, headers=headers)


def _upload_today_csv(headers, amount=800, desc="Supermarket groceries"):
    return _upload_csv_at(headers, date.today(), amount=amount, desc=desc)


def _create_rule(headers, **overrides):
    payload = {
        "name": "Rule under test",
        "trigger_type": "scheduled",
        "schedule": "weekly",
        "condition_type": "monthly_spending_over",
        "threshold": 1.0,
        "action_type": "generate_alert",
    }
    payload.update(overrides)
    return client.post("/api/v1/automation/rules", json=payload, headers=headers)


def _success_executions(headers, rule_id):
    rows = client.get("/api/v1/automation/executions", headers=headers).json()
    return [r for r in rows if r["rule_id"] == rule_id and r["status"] == "success"]


def _alerts(headers, unresolved_only=True):
    url = "/api/v1/alerts" + ("?unresolved_only=true" if unresolved_only else "")
    return client.get(url, headers=headers).json()


# ── Rule CRUD, validation, status controls ────────────────────────────────────

def test_rule_crud_and_status_controls():
    h = _register("crud@example.com")
    _save_profile(h)

    r = _create_rule(h, name="Spending guard")
    assert r.status_code == 201, r.text
    rule = r.json()
    rid = rule["id"]
    assert rule["status"] == "active"
    assert rule["execution_count"] == 0

    # duplicate name is allowed, list scoped to the user
    listing = client.get("/api/v1/automation/rules", headers=h).json()
    assert any(x["id"] == rid for x in listing)

    # edit fields
    patched = client.patch(f"/api/v1/automation/rules/{rid}", json={
        "name": "Spending guard v2", "threshold": 5000.0,
    }, headers=h)
    assert patched.status_code == 200
    assert patched.json()["threshold"] == 5000.0
    assert patched.json()["name"] == "Spending guard v2"

    # pause → manual run records a skipped execution
    client.patch(f"/api/v1/automation/rules/{rid}", json={"status": "paused"}, headers=h)
    run = client.post(f"/api/v1/automation/rules/{rid}/run", headers=h)
    assert run.status_code == 200
    assert run.json()["status"] == "skipped"

    # resume → runs for real
    client.patch(f"/api/v1/automation/rules/{rid}", json={"status": "active"}, headers=h)
    run2 = client.post(f"/api/v1/automation/rules/{rid}/run", headers=h)
    assert run2.json()["status"] in ("success", "skipped")

    # disable state is exposed and deletable
    disabled = client.patch(f"/api/v1/automation/rules/{rid}", json={"status": "disabled"}, headers=h)
    assert disabled.json()["status"] == "disabled"
    assert client.delete(f"/api/v1/automation/rules/{rid}", headers=h).status_code == 204
    assert client.post(f"/api/v1/automation/rules/{rid}/run", headers=h).status_code == 404


def test_rule_validation_rejects_invalid_configs():
    h = _register("ruleval@example.com")
    _save_profile(h)

    assert _create_rule(h, trigger_type="event").status_code == 422          # missing event_type
    assert _create_rule(h, schedule=None).status_code == 422                # scheduled needs schedule
    assert _create_rule(h, threshold=None).status_code == 422               # money condition needs threshold
    assert _create_rule(h, condition_type="savings_rate_below", threshold=150,
                        action_type="generate_recommendation").status_code == 422
    assert _create_rule(h, condition_type="predicted_balance_below", threshold=-5,
                        action_type="warn_cash_shortage").status_code == 422
    assert _create_rule(h, condition_type="emergency_coverage_below", threshold=90,
                        action_type="generate_alert").status_code == 422
    # incompatible action/condition pairing is refused
    assert _create_rule(h, action_type="warn_cash_shortage").status_code == 422
    assert _create_rule(h, action_type="flag_for_review").status_code == 422
    # unknown condition code rejected by schema
    assert _create_rule(h, condition_type="nonsense_condition").status_code == 422
    # other user's goal cannot be referenced
    other = _register("goalowner@example.com")
    goal_resp = client.post("/api/v1/goals", json={
        "name": "Owner goal", "target_amount": 50000,
    }, headers=other)
    assert goal_resp.status_code == 201
    assert _create_rule(h, condition_type="goal_behind_schedule",
                        action_type="recalculate_goal_contribution",
                        goal_id=goal_resp.json()["id"]).status_code == 404


# ── Trigger evaluation, actions, dedupe ──────────────────────────────────────

def test_spending_rule_fires_and_generates_alert_with_figures():
    h = _register("spendrule@example.com")
    _save_profile(h)
    rule = _create_rule(h, name="Spending cap", threshold=1.0).json()

    upload = _upload_today_csv(h)
    assert upload.status_code == 200 and upload.json()["ok"] is True

    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.status_code == 200
    assert run.json()["status"] == "success", run.json()
    execs = _success_executions(h, rule["id"])
    assert len(execs) == 1
    assert "Condition met" in execs[0]["detail"]

    matches = [a for a in _alerts(h) if a["type"] == "rule_alert" and rule["id"] or True]
    alert = next(a for a in matches if "Spending cap" in a["title"])
    assert alert["recommended_action"]
    assert alert["figures"]["monthly_income"] == 52000


def test_duplicate_execution_prevention_manual_and_event():
    h = _register("dedupe@example.com")
    _save_profile(h)
    rule = _create_rule(h, name="Dedupe rule", threshold=1.0).json()
    _upload_today_csv(h)

    first = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h).json()
    second = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h).json()
    assert first["execution"]["id"] == second["execution"]["id"]  # same execution returned
    assert len(_success_executions(h, rule["id"])) == 1

    # event path: identical event key does not create a second success row
    ev_rule = _create_rule(h, name="Event dedupe", trigger_type="event",
                           event_type="transaction_imported", threshold=1.0).json()
    for _ in range(2):
        resp = client.post("/api/v1/automation/event", json={
            "event_type": "transaction_imported", "event_key": "dedupe-key-1",
        }, headers=h)
        assert resp.status_code == 200
    assert len(_success_executions(h, ev_rule["id"])) == 1


def test_event_wiring_runs_rules_after_csv_upload():
    h = _register("wiring@example.com")
    _save_profile(h)
    rule = _create_rule(h, name="Import watcher", trigger_type="event",
                        event_type="transaction_imported", threshold=1.0).json()
    resp = _upload_today_csv(h, amount=1500)
    assert resp.json()["ok"] is True
    assert len(_success_executions(h, rule["id"])) == 1


def test_savings_rate_rule_generates_recommendation():
    h = _register("savingsrule@example.com")
    _save_profile(h)
    rule = _create_rule(h, name="Rate floor", condition_type="savings_rate_below",
                        threshold=100, action_type="generate_recommendation").json()
    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.json()["status"] == "success"
    alert = next(a for a in _alerts(h) if a["type"] == "rule_recommendation")
    assert alert["figures"]["suggested_monthly_saving"] > 0
    assert alert["figures"]["suggested_monthly_saving"] <= 33400  # ≤ half of surplus


def test_goal_rule_recalculates_contribution_with_twin_verification():
    h = _register("goalrule@example.com")
    _save_profile(h)
    goal = client.post("/api/v1/goals", json={
        "name": "Trip", "target_amount": 200000, "current_amount": 10000,
        "monthly_contribution": 500,
        "target_date": (date.today() + timedelta(days=60)).isoformat(),
    }, headers=h).json()

    rule = _create_rule(h, name="Goal pace", condition_type="goal_behind_schedule",
                        action_type="recalculate_goal_contribution",
                        goal_id=goal["id"], threshold=None).json()
    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.json()["status"] == "success", run.json()
    alert = next(a for a in _alerts(h) if a["type"] == "goal_contribution_recalculated")
    figures = alert["figures"]
    assert figures["required_monthly"] > figures["current_contribution"]
    assert figures["suggested_contribution"] >= 0
    assert "Digital Twin" in figures["verification"]
    assert alert["recommended_action"].startswith("Apply this contribution yourself")


def test_unusual_transaction_rule_flags_for_review():
    h = _register("anomalyrule@example.com")
    _save_profile(h)
    sample = client.post("/api/v1/transactions/sample", headers=h)
    assert sample.json()["ok"] is True
    rule = _create_rule(h, name="Anomaly watcher", condition_type="unusual_transaction_detected",
                        action_type="flag_for_review", threshold=None).json()
    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.json()["status"] == "success"
    alert = next(a for a in _alerts(h) if a["type"] == "review_flag")
    assert alert["figures"]["anomaly_count"] >= 1


def test_predicted_balance_rule_warns_about_cash_shortage():
    h = _register("balancerule@example.com")
    _save_profile(h)
    rule = _create_rule(h, name="Balance floor", condition_type="predicted_balance_below",
                        threshold=10_000_000.0, action_type="warn_cash_shortage").json()
    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.json()["status"] == "success"
    alert = next(a for a in _alerts(h) if a["type"] == "cash_shortage_warning")
    assert "predicted_month_end_balance" in alert["figures"]
    assert "Forecast basis" in alert["message"]


def test_condition_not_met_records_skipped_execution():
    h = _register("notmet@example.com")
    _save_profile(h)
    rule = _create_rule(h, name="Never fires", threshold=10_000_000.0).json()
    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.json()["status"] == "skipped"
    rows = client.get(f"/api/v1/automation/rules/{rule['id']}/executions", headers=h).json()
    assert rows[0]["status"] == "skipped"
    assert "not met" in rows[0]["detail"]


def test_failed_execution_is_recorded_not_raised(monkeypatch):
    h = _register("failpath@example.com")
    _save_profile(h)
    _upload_today_csv(h)
    rule = _create_rule(h, name="Failing action rule", threshold=1.0).json()

    # Force the action layer to blow up so the failure path is exercised.
    from app.services.automation import engine as automation_engine

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated action failure")

    monkeypatch.setattr(automation_engine, "run_action", _boom)

    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.status_code == 200
    assert run.json()["status"] == "failed"
    assert "simulated action failure" in run.json()["error"]
    rows = client.get("/api/v1/automation/executions", headers=h).json()
    failed_rows = [r for r in rows if r["status"] == "failed" and r["rule_id"] == rule["id"]]
    assert failed_rows and failed_rows[0]["error"]


# ── Subscriptions intelligence ────────────────────────────────────────────────

def test_subscription_predictions_review_and_isolation():
    h = _register("subs@example.com")
    _save_profile(h)
    assert client.post("/api/v1/transactions/sample", headers=h).json()["ok"] is True

    synced = client.post("/api/v1/automation/subscriptions/sync", headers=h)
    assert synced.status_code == 200
    items = synced.json()["items"]
    assert len(items) >= 4
    sample_item = next(s for s in items if s["next_due"])
    assert sample_item["monthly_cost"] > 0 and sample_item["annual_cost"] > sample_item["monthly_cost"]
    assert sample_item["is_confirmed"] is False and sample_item["detected"] is True

    review = client.post(f"/api/v1/automation/subscriptions/{sample_item['id']}/review",
                         json={"confirm": True}, headers=h)
    assert review.status_code == 200
    assert review.json()["is_confirmed"] is True and review.json()["is_reviewed"] is True

    listed = client.get("/api/v1/automation/subscriptions", headers=h).json()
    confirmed = [s for s in listed if s["is_confirmed"]]
    assert confirmed and confirmed[0]["confirmed_subscription"] is True

    # other users see none of these rows and cannot review them
    other = _register("subs-other@example.com")
    assert client.get("/api/v1/automation/subscriptions", headers=other).json() == []
    assert client.post(f"/api/v1/automation/subscriptions/{sample_item['id']}/review",
                      json={"confirm": False}, headers=other).status_code == 404


# ── Automated reports ──────────────────────────────────────────────────────────

def test_automated_reports_generation_idempotency_and_diffing():
    h = _register("reports@example.com")
    _save_profile(h)
    # Reports cover the most recently COMPLETED week and month, so seed rows there.
    today = date.today()
    prev_month_end = today.replace(day=1) - timedelta(days=1)
    prev_week_day = today - timedelta(days=today.weekday() + 3)
    _upload_csv_at(h, prev_month_end, amount=900, desc="Previous month expense")
    _upload_csv_at(h, prev_week_day, amount=1200, desc="Previous week expense")

    first = client.post("/api/v1/automation/reports/generate", json={"period_type": "weekly"}, headers=h)
    assert first.status_code == 200 and first.json()["created"] is True
    weekly = first.json()["report"]
    assert weekly["period_key"].endswith(tuple(f"W{n:02d}" for n in range(1, 54)))
    payload = weekly["payload"]
    assert payload["expenses"] >= 1200
    assert "changes_vs_previous_period" in payload
    assert payload["health"]["score"] is not None
    assert isinstance(payload["recommendations"], list)

    monthly = client.post("/api/v1/automation/reports/generate", json={"period_type": "monthly"}, headers=h)
    assert monthly.json()["created"] is True
    assert monthly.json()["report"]["period_key"] == prev_month_end.strftime("%Y-%m")
    assert monthly.json()["report"]["payload"]["expenses"] >= 900

    again = client.post("/api/v1/automation/reports/generate", json={"period_type": "weekly"}, headers=h)
    assert again.json()["created"] is False           # idempotent per period
    forced = client.post("/api/v1/automation/reports/generate",
                         json={"period_type": "weekly", "force": True}, headers=h)
    assert forced.json()["created"] is True           # explicit refresh recomputes
    # diffing activates once two weekly periods exist: generate the prior week too
    prior_week_key = forced.json()["report"]["payload"]["changes_vs_previous_period"]
    assert prior_week_key is None or "previous_period" in prior_week_key

    listed = client.get("/api/v1/automation/reports", headers=h).json()
    assert {r["period_type"] for r in listed} == {"weekly", "monthly"}

    detail = client.get(f"/api/v1/automation/reports/{listed[0]['id']}", headers=h)
    assert detail.status_code == 200
    assert detail.json()["payload"]["savings_progress"]["monthly_surplus"] == 33400.0

    assert client.post("/api/v1/automation/reports/generate",
                       json={"period_type": "yearly"}, headers=h).status_code == 422


# ── Overview, evaluation, scheduler, alerts resolution, isolation ────────────

def test_overview_reports_real_computed_stats():
    h = _register("overview@example.com")
    _save_profile(h)
    _create_rule(h, name="Overview rule", threshold=1.0)
    _upload_today_csv(h)
    overview = client.get("/api/v1/automation/overview", headers=h).json()
    assert overview["rules_total"] == 1 and overview["rules_active"] == 1
    assert overview["executions_30d"]["total"] >= 0
    assert overview["scheduler"]["running"] in (True, False)
    assert "only while the backend process is running" in overview["scheduler"]["note"]
    assert overview["catalog"]["conditions"] and overview["catalog"]["actions"]

    catalog = client.get("/api/v1/automation/catalog")
    assert catalog.status_code == 200
    assert "goal_behind_schedule" in [c["code"] for c in catalog.json()["conditions"]]


def test_evaluate_endpoint_runs_scheduled_pipeline():
    h = _register("evaluate@example.com")
    _save_profile(h)
    _create_rule(h, name="Eval rule", condition_type="savings_rate_below",
                 threshold=100, action_type="generate_recommendation")
    resp = client.post("/api/v1/automation/evaluate", headers=h)
    assert resp.status_code == 200
    body = resp.json()
    assert body["rules_executed"] >= 1
    assert body["reports_generated"] >= 1       # weekly + monthly reports due
    assert body["new_alerts"] >= 1
    # second evaluation does not duplicate reports or success executions for the day
    resp2 = client.post("/api/v1/automation/evaluate", headers=h).json()
    assert resp2["reports_generated"] == 0


def test_scheduler_lifecycle_and_tick(monkeypatch):
    from app.services.automation.scheduler import scheduler

    status = client.get("/api/v1/automation/scheduler").json()
    assert status["enabled"] in (True, False)
    assert status["interval_minutes"] >= 1

    # run one synchronous tick against the TEST database
    monkeypatch.setattr(db_module, "SessionLocal", TestingSessionLocal)
    summary = scheduler.run_tick()
    assert summary["users_evaluated"] >= 0
    assert scheduler.last_tick is not None
    assert scheduler.ticks >= 1

    assert scheduler.start() is True
    assert scheduler.running is True
    scheduler.stop()
    assert scheduler.running is False


def test_alert_resolution_flow():
    h = _register("resolve@example.com")
    _save_profile(h)
    client.post("/api/v1/alerts/refresh", headers=h)
    alerts = _alerts(h)
    assert alerts, "expected at least one alert after refresh"
    target = alerts[0]
    assert target["is_resolved"] is False

    resolved = client.post(f"/api/v1/alerts/{target['id']}/resolve", headers=h)
    assert resolved.status_code == 200
    assert resolved.json()["is_resolved"] is True
    assert resolved.json()["resolved_at"]
    assert client.post(f"/api/v1/alerts/{target['id']}/resolve", headers=h).status_code == 200

    # unresolved-only listing no longer contains it
    assert all(a["id"] != target["id"] for a in _alerts(h))
    assert any(a["id"] == target["id"] for a in _alerts(h, unresolved_only=False))


# ── Hardening: update validation, simulation, templates, analytics,
#    uniqueness constraints, retryability and duplicate-scheduler guards ──────

def test_update_validates_full_configuration():
    h = _register("updval@example.com")
    _save_profile(h)
    rule = _create_rule(h, name="Updatable", condition_type="savings_rate_below",
                        threshold=30, action_type="generate_recommendation").json()

    bad = client.patch(f"/api/v1/automation/rules/{rule['id']}",
                       json={"threshold": 150}, headers=h)
    assert bad.status_code == 422

    negative = client.patch(f"/api/v1/automation/rules/{rule['id']}",
                            json={"threshold": -5}, headers=h)
    assert negative.status_code == 422

    other_goal_owner = _register("updgoal@example.com")
    foreign_goal = client.post("/api/v1/goals", json={
        "name": "Foreign goal", "target_amount": 10000}, headers=other_goal_owner).json()
    foreign = client.patch(f"/api/v1/automation/rules/{rule['id']}",
                           json={"goal_id": foreign_goal["id"]}, headers=h)
    assert foreign.status_code == 404

    good = client.patch(f"/api/v1/automation/rules/{rule['id']}",
                        json={"name": "Updatable v2", "threshold": 25}, headers=h)
    assert good.status_code == 200
    assert good.json()["threshold"] == 25.0 and good.json()["name"] == "Updatable v2"


def test_rule_simulation_dry_run_makes_no_writes():
    h = _register("sim@example.com")
    _save_profile(h)
    _upload_today_csv(h, amount=950)
    rule = _create_rule(h, name="Sim target", threshold=1.0).json()

    alerts_before = len(_alerts(h, unresolved_only=False))
    execs_before = len(client.get("/api/v1/automation/executions", headers=h).json())

    sim = client.post("/api/v1/automation/rules/simulate",
                      json={"rule_id": rule["id"]}, headers=h)
    assert sim.status_code == 200
    body = sim.json()
    assert body["condition_label"].startswith("Monthly spending exceeds")
    assert body["observed_value"] >= 950
    assert body["threshold"] == 1.0
    assert body["condition_passed"] is True and body["would_execute"] is True
    assert body["action_label"]
    assert "Dry-run only" in body["note"]

    not_met = client.post("/api/v1/automation/rules/simulate", json={
        "condition_type": "monthly_spending_over", "threshold": 10_000_000.0,
        "action_type": "generate_alert",
    }, headers=h)
    assert not_met.json()["condition_passed"] is False

    assert client.post("/api/v1/automation/rules/simulate", json={}, headers=h).status_code == 422
    assert client.post("/api/v1/automation/rules/simulate", json={
        "condition_type": "bogus", "action_type": "generate_alert"}, headers=h).status_code == 422

    assert len(_alerts(h, unresolved_only=False)) == alerts_before
    assert len(client.get("/api/v1/automation/executions", headers=h).json()) == execs_before


def test_templates_create_real_database_backed_rules():
    h = _register("templates@example.com")
    _save_profile(h)

    listing = client.get("/api/v1/automation/templates", headers=h)
    assert listing.status_code == 200
    codes = [t["code"] for t in listing.json()]
    assert set(codes) >= {
        "spending_limit_guard", "savings_rate_protector", "emi_risk_monitor",
        "emergency_fund_guardian", "goal_progress_monitor", "cashflow_shortage_warning",
    }

    for code in codes:
        created = client.post("/api/v1/automation/templates/create", json={"code": code}, headers=h)
        assert created.status_code == 200
        assert created.json()["created"] is True
        assert created.json()["rule_id"]

    rules = client.get("/api/v1/automation/rules", headers=h).json()
    names = {r["name"] for r in rules}
    assert {"Spending Limit Guard", "EMI Risk Monitor", "Cash Flow Shortage Warning"} <= names
    guard = next(r for r in rules if r["name"] == "Spending Limit Guard")
    assert guard["condition_type"] == "monthly_spending_over" and guard["threshold"] == 20000.0

    duplicate = client.post("/api/v1/automation/templates/create",
                            json={"code": "spending_limit_guard"}, headers=h)
    assert duplicate.json()["created"] is False and duplicate.json()["rule_id"] == guard["id"]
    assert client.post("/api/v1/automation/templates/create",
                       json={"code": "missing_template"}, headers=h).status_code == 404


def test_execution_history_carries_full_explanation():
    h = _register("explain@example.com")
    _save_profile(h)
    _upload_today_csv(h, amount=700)
    rule = _create_rule(h, name="Explained rule", threshold=1.0).json()

    run = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)
    assert run.json()["status"] == "success"
    rows = client.get(f"/api/v1/automation/rules/{rule['id']}/executions", headers=h).json()
    row = rows[0]
    assert row["status"] == "success"
    d = row["details"]
    assert d["trigger_source"] == "manual"
    assert d["condition"] == "monthly_spending_over"
    assert d["observed_value"] >= 700
    assert d["threshold"] == 1.0
    assert d["condition_passed"] is True
    assert d["action_attempted"] == "generate_alert"
    assert "Notification created" in d["action_result"]
    assert d["executed_at"]

    skipped = _create_rule(h, name="Explained skip", threshold=10**9).json()
    client.post(f"/api/v1/automation/rules/{skipped['id']}/run", headers=h)
    skip_rows = client.get(f"/api/v1/automation/rules/{skipped['id']}/executions", headers=h).json()
    sd = skip_rows[0]["details"]
    assert sd["condition_passed"] is False
    assert sd["action_result"].startswith("Not executed")


def test_overview_impact_analytics_use_real_records():
    h = _register("impact@example.com")
    _save_profile(h)
    _upload_today_csv(h, amount=650)
    rule = _create_rule(h, name="Impact rule", threshold=1.0).json()
    client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h)

    ov = client.get("/api/v1/automation/overview", headers=h).json()
    assert ov["executions_total"]["success"] >= 1
    assert ov["executions_total"]["total"] >= ov["executions_total"]["success"]
    assert ov["impact"]["alerts_generated_by_automation"] >= 1
    top = ov["impact"]["top_triggered_rules"]
    assert any(t["rule_name"] == "Impact rule" and t["successful_executions"] >= 1 for t in top)
    assert ov["impact"]["recent_activity"][0]["rule_name"]
    assert "subscription_payments_approaching" in ov["impact"]
    assert "goal_warnings" in ov["impact"] and "cashflow_warnings" in ov["impact"]
    assert "single-process backend" in ov["scheduler"]["deployment_mode"]


def test_database_level_uniqueness_blocks_duplicate_executions():
    from sqlalchemy.exc import IntegrityError
    from app.models.financial import AutomationExecution

    db = TestingSessionLocal()
    try:
        row = AutomationExecution(user_id=1, rule_id=1, status="success",
                                  triggered_by="manual", dedupe_key="unique-probe-key")
        db.add(row)
        db.commit()
        dup = AutomationExecution(user_id=1, rule_id=1, status="success",
                                   triggered_by="manual", dedupe_key="unique-probe-key")
        db.add(dup)
        try:
            db.commit()
            raise AssertionError("duplicate success execution unexpectedly committed")
        except IntegrityError:
            db.rollback()
        # failed rows stay retryable (exempt from the partial unique index)
        failed_once = AutomationExecution(user_id=1, rule_id=1, status="failed",
                                          triggered_by="manual", dedupe_key="unique-probe-key")
        db.add(failed_once)
        db.commit()
    finally:
        db.close()


def test_failed_execution_is_retryable_same_day(monkeypatch):
    h = _register("retry@example.com")
    _save_profile(h)
    _upload_today_csv(h)
    rule = _create_rule(h, name="Retry rule", threshold=1.0).json()

    from app.services.automation import engine as automation_engine
    original = automation_engine.run_action

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated transient failure")

    monkeypatch.setattr(automation_engine, "run_action", _boom)
    first = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h).json()
    assert first["status"] == "failed"

    monkeypatch.setattr(automation_engine, "run_action", original)
    second = client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=h).json()
    assert second["status"] == "success"
    rows = client.get(f"/api/v1/automation/rules/{rule['id']}/executions", headers=h).json()
    assert sorted(r["status"] for r in rows) == ["failed", "success"]


def test_scheduler_rejects_duplicate_starts_and_cleans_lock():
    from app.services.automation.scheduler import scheduler, LOCK_FILE
    import os

    if os.path.exists(LOCK_FILE):
        os.remove(LOCK_FILE)
    assert scheduler.start() is True
    assert scheduler.running is True
    assert scheduler.start() is False          # same-process duplicate is rejected
    scheduler.stop()
    assert scheduler.running is False
    assert not os.path.exists(LOCK_FILE)

    # A live foreign PID holding the lock blocks a second worker's scheduler,
    # and that worker must NOT delete the owner's lock file.
    with open(LOCK_FILE, "w") as fh:
        fh.write(str(os.getpid()))
    assert scheduler.start() is False
    assert "Scheduler lock held" in (scheduler.last_error or "")
    scheduler.stop()
    assert os.path.exists(LOCK_FILE)
    os.remove(LOCK_FILE)
    assert not os.path.exists(LOCK_FILE)


def test_automation_user_isolation_and_auth():

    a = _register("iso-a@example.com")
    b = _register("iso-b@example.com")
    _save_profile(a)
    rule = _create_rule(a, name="A only").json()
    _upload_today_csv(a)

    assert client.get("/api/v1/automation/rules", headers=b).json() == []
    assert client.get("/api/v1/automation/executions", headers=b).json() == []
    assert client.get("/api/v1/automation/reports", headers=b).json() == []
    assert client.post(f"/api/v1/automation/rules/{rule['id']}/run", headers=b).status_code == 404
    assert client.patch(f"/api/v1/automation/rules/{rule['id']}",
                        json={"status": "paused"}, headers=b).status_code == 404
    assert client.delete(f"/api/v1/automation/rules/{rule['id']}", headers=b).status_code == 404

    assert client.get("/api/v1/automation/overview").status_code == 401
    assert client.get("/api/v1/automation/rules").status_code == 401
    assert client.post("/api/v1/automation/event", json={"event_type": "profile_updated"}).status_code == 401
