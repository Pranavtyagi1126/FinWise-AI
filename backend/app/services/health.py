"""
FinWise AI — Explainable Financial Health Score Engine (0–100).

This is a deterministic, documented scoring model — NOT machine learning.
Every factor states its weight, the measured input, the points earned and why.
All monetary maths uses Decimal.
"""
from decimal import Decimal
from typing import Dict, Any, List, Optional

from app.services.calculator import calculate_base_surplus, calculate_emi


def _d(v) -> Decimal:
    try:
        return Decimal(str(v or 0))
    except Exception:
        return Decimal("0")


def _clamp01(x: Decimal) -> Decimal:
    return max(Decimal("0"), min(Decimal("1"), x))


def compute_health_score(
    monthly_income: float,
    fixed_expenses: float,
    commitments_total: float,
    current_savings: float,
    savings_goals: Optional[List[Dict[str, Any]]] = None,
    monthly_emi_total: Optional[float] = None,
    minimum_buffer: float = 0.0,
) -> Dict[str, Any]:
    """
    Weighted additive model (total 100 points):

      Factor                          Weight   Full points when
      savings_rate >= 20%             30       surplus / income >= 0.20
      emergency coverage >= 6 months  25       savings / monthly essentials >= 6
      EMI burden <= 10% of income     20       emi+commitments / income <= 0.10
      expense ratio <= 50%            15       (fixed + commitments) / income <= 0.50
      average goal progress           10       avg completion across active goals

    Classification bands: 80+ Excellent, 65+ Good, 50+ Fair, 35+ Needs Improvement,
    below that Critical.
    """
    income = _d(monthly_income)
    fixed = _d(fixed_expenses)
    commitments = _d(commitments_total)
    emi_like = _d(monthly_emi_total if monthly_emi_total is not None else commitments)
    savings = _d(current_savings)
    surplus = _d(calculate_base_surplus(monthly_income, fixed_expenses, commitments_total))
    essentials = fixed + commitments

    factors: List[Dict[str, Any]] = []

    # 1 — Savings rate
    rate = (surplus / income) if income > 0 else Decimal("0")
    pts1 = _clamp01(rate / Decimal("0.20")) * 30
    factors.append({
        "code": "savings_rate",
        "name": "Savings Rate",
        "weight": 30,
        "measured": f"{float(rate) * 100:.1f}% of income saved each month",
        "points": round(float(pts1), 1),
        "status": "good" if rate >= Decimal("0.20") else ("fair" if rate >= Decimal("0.10") else "poor"),
        "explanation": (
            "Monthly surplus divided by monthly income. Personal-finance guidance treats 20% as healthy; "
            "points scale linearly from 0% to 20%."
        ),
    })

    # 2 — Emergency fund coverage (months of essential spending covered)
    coverage_months = (savings / essentials) if essentials > 0 else Decimal("0")
    pts2 = _clamp01(coverage_months / Decimal("6")) * 25
    factors.append({
        "code": "emergency_coverage",
        "name": "Emergency Fund Coverage",
        "weight": 25,
        "measured": f"{float(coverage_months):.1f} months of essential expenses",
        "points": round(float(pts2), 1),
        "status": "good" if coverage_months >= 6 else ("fair" if coverage_months >= 3 else "poor"),
        "explanation": (
            "Current savings divided by essential monthly outflow (fixed expenses + commitments). "
            "Full points at 6 months of runway, which is the standard emergency-fund target."
        ),
    })

    # 3 — EMI / recurring debt burden
    emi_ratio = (emi_like / income) if income > 0 else Decimal("1")
    pts3 = _clamp01((Decimal("0.50") - emi_ratio) / Decimal("0.40")) * 20
    factors.append({
        "code": "emi_burden",
        "name": "EMI & Recurring Burden",
        "weight": 20,
        "measured": f"{float(emi_ratio) * 100:.1f}% of income locked into EMIs/recurring payments",
        "points": round(float(pts3), 1),
        "status": "good" if emi_ratio <= Decimal("0.10") else ("fair" if emi_ratio <= Decimal("0.30") else "poor"),
        "explanation": (
            "EMI-class commitments divided by income. Full points at or below 10%; zero points at 50% "
            "or above — the classic debt-safety threshold."
        ),
    })

    # 4 — Expense-to-income ratio
    expense_ratio = ((fixed + commitments) / income) if income > 0 else Decimal("1")
    pts4 = _clamp01((Decimal("0.90") - expense_ratio) / Decimal("0.40")) * 15
    factors.append({
        "code": "expense_ratio",
        "name": "Expense-to-Income Ratio",
        "weight": 15,
        "measured": f"{float(expense_ratio) * 100:.1f}% of income consumed by fixed costs",
        "points": round(float(pts4), 1),
        "status": "good" if expense_ratio <= Decimal("0.50") else ("fair" if expense_ratio <= Decimal("0.70") else "poor"),
        "explanation": (
            "Fixed expenses plus recurring commitments divided by income. Full points at 50% or lower; "
            "zero at 90% or above."
        ),
    })

    # 5 — Goal progress (average completion of active goals)
    goals = savings_goals or []
    if goals:
        pcts = []
        for g in goals:
            target = _d(g.get("target_amount"))
            current = _d(g.get("current_amount"))
            pcts.append(_clamp01(current / target) if target > 0 else Decimal("0"))
        avg = sum(pcts) / Decimal(len(pcts))
        pts5 = avg * 10
        measured = f"average goal completion {float(avg) * 100:.0f}% across {len(goals)} active goal(s)"
        status = "good" if avg >= Decimal("0.5") else ("fair" if avg > 0 else "poor")
    else:
        pts5 = Decimal("5")
        measured = "no active savings goals recorded"
        status = "fair"
    factors.append({
        "code": "goal_progress",
        "name": "Goal Progress",
        "weight": 10,
        "measured": measured,
        "points": round(float(pts5), 1),
        "status": status,
        "explanation": (
            "Average percentage completed across active savings goals. Without goals a neutral 5 of 10 "
            "points is awarded so the factor neither rewards nor penalises goal-less profiles."
        ),
    })

    score = int(round(sum(Decimal(str(f["points"])) for f in factors)))
    score = max(0, min(100, score))

    if score >= 80:
        classification = "Excellent"
    elif score >= 65:
        classification = "Good"
    elif score >= 50:
        classification = "Fair"
    elif score >= 35:
        classification = "Needs Improvement"
    else:
        classification = "Critical"

    return {
        "score": score,
        "classification": classification,
        "factors": factors,
        "methodology": (
            "Deterministic weighted additive model over five measured factors (savings rate 30, "
            "emergency coverage 25, EMI burden 20, expense ratio 15, goal progress 10). "
            "No machine learning is involved; every factor is reproducible from your stored profile data."
        ),
        "monthly_surplus": float(surplus),
        "savings_rate_pct": round(float(rate) * 100, 1),
        "emergency_coverage_months": round(float(coverage_months), 1),
        "emi_burden_pct": round(float(emi_ratio) * 100, 1),
        "expense_ratio_pct": round(float(expense_ratio) * 100, 1),
    }


def health_score_from_user(user) -> Dict[str, Any]:
    """Convenience wrapper computing the score directly from a loaded ORM user."""
    profile = user.financial_profile
    if not profile:
        return {"score": None, "classification": "Incomplete", "factors": [],
                "methodology": "Set up your financial profile to compute a health score.",
                "monthly_surplus": 0.0}
    commitments_total = sum(c.amount for c in user.commitments)
    emi_total = sum(c.amount for c in user.commitments if c.category == "emi")
    goals = [
        {"name": g.name, "target_amount": g.target_amount, "current_amount": g.current_amount}
        for g in user.savings_goals if g.is_active
    ]
    return compute_health_score(
        monthly_income=profile.monthly_income,
        fixed_expenses=profile.fixed_expenses,
        commitments_total=commitments_total,
        current_savings=profile.current_savings,
        savings_goals=goals,
        monthly_emi_total=emi_total,
    )
