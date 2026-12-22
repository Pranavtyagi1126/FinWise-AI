"""Tests for the financial calculation engine."""
import pytest
from app.services.calculator import (
    calculate_emi,
    calculate_base_surplus,
    months_to_goal,
    assess_risk,
    simulate_scenarios,
    choose_recommended,
)


def test_emi_standard():
    """Standard reducing-balance EMI calculation."""
    result = calculate_emi(10000, 12.0, 12)
    assert result["monthly_emi"] == pytest.approx(888.49, rel=0.01)
    assert result["total_interest"] > 0


def test_emi_zero_interest():
    """Zero-interest EMI splits principal equally."""
    result = calculate_emi(12000, 0.0, 12)
    assert result["monthly_emi"] == pytest.approx(1000.0)
    assert result["total_interest"] == 0.0


def test_emi_invalid_tenure():
    with pytest.raises(ValueError):
        calculate_emi(10000, 10.0, 0)


def test_base_surplus():
    surplus = calculate_base_surplus(50000, 15000, 5000)
    assert surplus == pytest.approx(30000.0)


def test_base_surplus_negative():
    """Expenses can exceed income — returns negative surplus."""
    surplus = calculate_base_surplus(10000, 8000, 5000)
    assert surplus == pytest.approx(-3000.0)


def test_months_to_goal_normal():
    m = months_to_goal(100000, 20000, 5000)
    assert m == pytest.approx(16.0)


def test_months_to_goal_already_met():
    m = months_to_goal(50000, 60000, 5000)
    assert m == 0.0


def test_months_to_goal_no_contribution():
    m = months_to_goal(100000, 20000, 0)
    assert m is None


def test_assess_risk_low():
    risk = assess_risk(15000, 50000, 10000, 50000)
    assert risk == "low"


def test_assess_risk_very_high_negative_surplus():
    risk = assess_risk(-1000, 50000, 10000, 50000)
    assert risk == "very_high"


def test_assess_risk_very_high_buffer():
    risk = assess_risk(5000, 2000, 10000, 50000)
    assert risk == "very_high"


def test_simulate_scenarios_returns_all():
    scenarios = simulate_scenarios(
        monthly_income=50000,
        fixed_expenses=15000,
        commitments_total=5000,
        current_savings=100000,
        minimum_buffer=20000,
        purchase_amount=20000,
        purchase_type="upfront",
        emi_tenure=12,
        interest_rate=12.0,
        savings_goals=[],
    )
    assert len(scenarios) >= 4
    names = [s["name"] for s in scenarios]
    assert "Status Quo" in names
    assert "Upfront Purchase" in names
    assert "EMI Plan" in names
    assert "Delayed Purchase" in names
    assert "Lower-Cost Alternative" in names


def test_choose_recommended_returns_string():
    scenarios = simulate_scenarios(
        monthly_income=50000,
        fixed_expenses=15000,
        commitments_total=5000,
        current_savings=100000,
        minimum_buffer=20000,
        purchase_amount=20000,
        purchase_type="upfront",
        emi_tenure=12,
        interest_rate=12.0,
        savings_goals=[],
    )
    rec = choose_recommended(scenarios)
    assert isinstance(rec, str)
    assert len(rec) > 0
