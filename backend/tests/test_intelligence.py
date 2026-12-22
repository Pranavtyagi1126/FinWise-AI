"""Tests for health score, risk engine, twin engine and recommendations."""
import pytest

from app.services.health import compute_health_score
from app.services.risk import build_risk_assessment
from app.services.twin import run_twin_simulation
from app.services.recommendations import generate_recommendations
from app.services.forecasting import build_analytics, monthly_aggregates


GOALS = [{"name": "Laptop", "target_amount": 60000, "current_amount": 20000, "monthly_contribution": 5000}]


def _good_profile():
    return dict(
        monthly_income=50000, fixed_expenses=15000, commitments_total=3000,
        current_savings=120000, minimum_buffer=20000, savings_goals=GOALS,
    )


def _tight_profile():
    return dict(
        monthly_income=30000, fixed_expenses=22000, commitments_total=6000,
        current_savings=8000, minimum_buffer=15000, savings_goals=GOALS,
    )


# ── Health score ──────────────────────────────────────────────────────────────

def test_health_score_bounds_and_factors():
    out = compute_health_score(50000, 15000, 3000, 120000, GOALS)
    assert 0 <= out["score"] <= 100
    assert len(out["factors"]) == 5
    assert sum(f["weight"] for f in out["factors"]) == 100
    assert out["classification"] in ("Excellent", "Good", "Fair", "Needs Improvement", "Critical")
    assert out["savings_rate_pct"] == pytest.approx(64.0, abs=0.5)


def test_health_score_tight_profile_scores_lower():
    good = compute_health_score(**_good_profile())["score"]
    tight = compute_health_score(**_tight_profile())["score"]
    assert tight < good
    assert tight < 50


def test_health_score_missing_income():
    out = compute_health_score(0, 0, 0, 0, [])
    assert out["score"] <= 15


# ── Risk engine ──────────────────────────────────────────────────────────────

def test_risk_negative_surplus_is_critical():
    out = build_risk_assessment(20000, 22000, 3000, 50000, 10000, [])
    assert out["classification"] == "very_high"
    assert any(i["code"] == "cashflow_deficit" and i["status"] == "detected" for i in out["indicators"])


def test_risk_healthy_profile_low():
    out = build_risk_assessment(50000, 15000, 3000, 120000, 20000, GOALS, 85)
    assert out["classification"] == "low"
    assert all(i["status"] == "ok" for i in out["indicators"])
    assert out["health_score"] == 85


def test_risk_emis_over_ceiling():
    out = build_risk_assessment(50000, 15000, 18000, 100000, 20000, [], emi_total=17000)
    assert any(i["code"] == "emi_burden" and i["status"] == "detected" for i in out["indicators"])


def test_risk_buffer_breach_detected():
    out = build_risk_assessment(50000, 15000, 3000, 8000, 20000, [])
    assert any(i["code"] == "buffer_breach" for i in out["indicators"])


# ── Digital twin ──────────────────────────────────────────────────────────────

BASE = {
    "monthly_income": 50000, "fixed_expenses": 15000, "commitments_total": 3000,
    "emi_total": 0, "current_savings": 100000, "minimum_buffer": 20000,
    "savings_goals": GOALS,
}


def test_twin_baseline_runs():
    out = run_twin_simulation(BASE, {"months": 6})
    assert out["months"] == 6
    assert len(out["baseline"]["rows"]) == 6
    assert len(out["scenario"]["rows"]) == 6
    assert out["baseline"]["end_savings"] == pytest.approx(100000 + 32000 * 6, abs=1)


def test_twin_income_shock_lowers_savings():
    baseline_out = run_twin_simulation(BASE, {"months": 6})
    shock = run_twin_simulation(BASE, {"months": 6, "income_change_pct": -30})
    assert shock["scenario"]["end_savings"] < baseline_out["scenario"]["end_savings"]
    assert shock["scenario"]["monthly_surplus"] < baseline_out["scenario"]["monthly_surplus"]


def test_twin_emi_adds_interest_and_reduces_surplus():
    out = run_twin_simulation(BASE, {
        "months": 12, "additional_emi_amount": 60000, "additional_emi_tenure": 12,
        "additional_emi_rate": 12.0,
    })
    assert out["scenario"]["total_new_interest"] > 0
    assert out["scenario"]["new_emi_total"] > 0
    assert out["scenario"]["monthly_surplus"] < out["baseline"]["monthly_surplus"]


def test_twin_emergency_and_purchase_hits():
    out = run_twin_simulation(BASE, {
        "months": 3, "emergency_expense": 40000, "purchase_amount": 30000, "purchase_mode": "upfront",
    })
    assert out["scenario"]["end_savings"] < out["baseline"]["end_savings"]
    # Savings dropped but the scenario never goes below zero months tracked
    assert all(r["savings"] is not None for r in out["scenario"]["rows"])


def test_twin_health_score_degrades_with_shock():
    calm = run_twin_simulation(BASE, {"months": 6})
    shock = run_twin_simulation(BASE, {"months": 6, "expense_override": 46000})
    assert shock["scenario"]["health_score"] < calm["scenario"]["health_score"]


# ── Recommendations ───────────────────────────────────────────────────────────

def test_recommendations_prioritised_and_data_driven():
    recs = generate_recommendations(50000, 15000, 3000, 20000, GOALS,
                                   {"dining": 9000}, ["emergency_coverage"])
    assert recs, "expected at least one recommendation"
    priorities = [r["priority"] for r in recs]
    assert priorities == sorted(priorities, key=lambda p: ["critical", "high", "medium", "low"].index(p))
    top = recs[0]
    for field in ("title", "reason", "supporting_data", "estimated_impact", "expected_benefit", "assumptions", "next_action"):
        assert field in top and top[field] != ""


def test_recommendations_negative_surplus_first():
    recs = generate_recommendations(20000, 22000, 3000, 5000, [], {}, ["cashflow_deficit"])
    assert recs[0]["priority"] == "critical"


# ── Forecasting ───────────────────────────────────────────────────────────────

class Txn:
    def __init__(self, d, amount, ttype, category="other"):
        self.txn_date = d
        self.amount = amount
        self.txn_type = ttype
        self.category = category


def _txns():
    import datetime
    rows = []
    for back, expense in [(6, 20000), (5, 21000), (4, 19500), (3, 20500), (2, 22000), (1, 21500), (0, 23000)]:
        d = datetime.date.today().replace(day=1)
        month = d.month - back
        year = d.year
        while month <= 0:
            month += 12
            year -= 1
        rows.append(Txn(datetime.date(year, month, 5), expense, "expense"))
        rows.append(Txn(datetime.date(year, month, 1), 52000, "income", "salary"))
    return rows


def test_monthly_aggregates_shape():
    agg = monthly_aggregates(_txns())
    assert len(agg) == 7
    assert agg[0]["month"] < agg[-1]["month"]
    assert agg[0]["income"] == pytest.approx(52000)


def test_analytics_forecast_and_emergency_fund():
    out = build_analytics(_txns(), 52000, 15000, 3000, 100000,
                          [{"name": "Trip", "target_amount": 120000, "current_amount": 20000,
                            "monthly_contribution": 5000}])
    assert out["data_sufficiency"]["sufficient"] is True
    assert len(out["cashflow_forecast"]) == 6
    assert out["emergency_fund"]["target_amount"] == pytest.approx((15000 + 3000) * 6)
    assert out["emergency_fund"]["funding_gap"] >= 0
    assert out["goal_prediction"]["goal"] == "Trip"


def test_analytics_insufficient_data_flag():
    out = build_analytics(_txns()[:2], 52000, 15000, 3000, 100000, [])
    assert out["data_sufficiency"]["sufficient"] is False
    assert out["expense_forecast"] is None
    assert len(out["cashflow_forecast"]) == 6  # profile-based fallback still present
