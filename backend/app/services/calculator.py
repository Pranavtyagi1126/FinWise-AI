"""
FinWise AI — Financial Calculation Engine
All monetary math is done here using Python Decimal for precision.
The AI model NEVER performs calculations; it only explains these results.
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Optional, List, Dict, Any
import math


def _d(value) -> Decimal:
    """Convert to Decimal safely."""
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("0")


def calculate_emi(principal: float, annual_rate: float, tenure_months: int) -> Dict[str, float]:
    """
    Reducing-balance EMI formula:
    EMI = P × r × (1+r)^n / ((1+r)^n − 1)

    Returns monthly EMI, total repayment, total interest.
    Handles zero-interest EMI separately.
    """
    P = _d(principal)
    n = int(tenure_months)

    if n <= 0:
        raise ValueError("EMI tenure must be at least 1 month")
    if P <= 0:
        raise ValueError("Principal must be positive")

    if annual_rate <= 0:
        # Zero-interest: simple equal split
        emi = (P / _d(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total_repayment = emi * _d(n)
        total_interest = Decimal("0")
    else:
        r = (_d(annual_rate) / _d(100)) / _d(12)  # monthly rate
        factor = (1 + r) ** n
        emi = (P * r * factor / (factor - 1)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total_repayment = (emi * _d(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total_interest = (total_repayment - P).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "monthly_emi": float(emi),
        "total_repayment": float(total_repayment),
        "total_interest": float(total_interest),
    }


def calculate_base_surplus(
    monthly_income: float,
    fixed_expenses: float,
    commitments_total: float,
) -> float:
    """Monthly surplus = Income − Fixed Expenses − Existing Commitments."""
    surplus = _d(monthly_income) - _d(fixed_expenses) - _d(commitments_total)
    return float(surplus.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def months_to_goal(
    target_amount: float,
    current_amount: float,
    monthly_contribution: Optional[float] = None,
) -> Optional[float]:
    """How many months to reach a savings goal given a monthly contribution.

    A missing/zero contribution returns None: the goal has no funding path."""
    remaining = _d(target_amount) - _d(current_amount)
    if remaining <= 0:
        return 0.0
    if monthly_contribution is None or _d(monthly_contribution) <= 0:
        return None  # never reached
    months = remaining / _d(monthly_contribution)
    return float(months.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def assess_risk(
    monthly_surplus_after: float,
    cash_buffer_after: float,
    minimum_buffer: float,
    monthly_income: float,
) -> str:
    """
    Affordability risk assessment:
    - low: surplus > 20% income and buffer > min_buffer
    - medium: surplus > 10% income or buffer >= min_buffer
    - high: surplus > 0 but tight
    - very_high: surplus <= 0 or buffer < min_buffer
    """
    income = _d(monthly_income)
    surplus = _d(monthly_surplus_after)
    buffer = _d(cash_buffer_after)
    min_buf = _d(minimum_buffer)

    if income <= 0:
        return "very_high"

    surplus_pct = surplus / income

    if buffer < min_buf:
        return "very_high"
    if surplus <= 0:
        return "very_high"
    if surplus_pct >= Decimal("0.20") and buffer >= min_buf:
        return "low"
    if surplus_pct >= Decimal("0.10"):
        return "medium"
    return "high"


def build_projection(
    monthly_income: float,
    monthly_outflow: float,
    current_savings: float,
    months: int = 12,
) -> List[Dict[str, Any]]:
    """Build a month-by-month cash projection."""
    projection = []
    savings = _d(current_savings)
    income = _d(monthly_income)
    outflow = _d(monthly_outflow)
    surplus = income - outflow

    for m in range(1, months + 1):
        savings += surplus
        projection.append({
            "month": m,
            "cumulative_savings": float(savings.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "monthly_surplus": float(surplus.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        })

    return projection


def simulate_scenarios(
    monthly_income: float,
    fixed_expenses: float,
    commitments_total: float,
    current_savings: float,
    minimum_buffer: float,
    purchase_amount: float,
    purchase_type: str,
    emi_tenure: Optional[int],
    interest_rate: Optional[float],
    savings_goals: List[Dict],
) -> List[Dict[str, Any]]:
    """
    Compute all four purchase scenarios independently.
    Returns a list of ScenarioResult-compatible dicts.
    """

    base_surplus = calculate_base_surplus(monthly_income, fixed_expenses, commitments_total)
    ir = interest_rate or 0.0
    tenure = emi_tenure or 12

    # ── Helper: primary goal metrics ─────────────────────────────────────────
    def goal_metrics(surplus_per_month: float) -> Dict:
        if not savings_goals:
            return {"months_to_goal": None, "goal_delay_days": 0}

        # Use first active goal as reference
        goal = savings_goals[0]
        target = goal.get("target_amount", 0)
        current_g = goal.get("current_amount", 0)
        base_contrib = goal.get("monthly_contribution", max(surplus_per_month * 0.5, 0))

        # Base months without purchase pressure
        base_months = months_to_goal(target, current_g, base_contrib)

        # Adjusted contribution after new outflow
        adj_contrib = max(surplus_per_month * 0.5, 0)
        adj_months = months_to_goal(target, current_g, adj_contrib) if adj_contrib > 0 else None

        if base_months is None or adj_months is None:
            delay = 0 if base_months is None else 180
        else:
            delay = max(0, (adj_months - base_months) * 30)

        return {
            "months_to_goal": adj_months,
            "goal_delay_days": round(delay, 1),
        }

    # ── Scenario 1: Status Quo ────────────────────────────────────────────────
    sq_surplus = base_surplus
    sq_buffer = current_savings
    sq_gm = goal_metrics(sq_surplus)
    scenario_status_quo = {
        "name": "Status Quo",
        "monthly_surplus": round(sq_surplus, 2),
        "monthly_emi": 0.0,
        "cash_buffer_after": round(sq_buffer, 2),
        "total_interest": 0.0,
        "months_to_goal": sq_gm["months_to_goal"],
        "goal_delay_days": sq_gm["goal_delay_days"],
        "affordability_risk": assess_risk(sq_surplus, sq_buffer, minimum_buffer, monthly_income),
        "can_afford": True,
        "notes": "No purchase. Your finances remain unchanged.",
    }

    # ── Scenario 2: Upfront Purchase ─────────────────────────────────────────
    up_buffer = current_savings - purchase_amount
    up_surplus = base_surplus  # monthly outflow unchanged
    up_gm = goal_metrics(up_surplus)
    up_risk = assess_risk(up_surplus, up_buffer, minimum_buffer, monthly_income)
    scenario_upfront = {
        "name": "Upfront Purchase",
        "monthly_surplus": round(up_surplus, 2),
        "monthly_emi": 0.0,
        "cash_buffer_after": round(up_buffer, 2),
        "total_interest": 0.0,
        "months_to_goal": up_gm["months_to_goal"],
        "goal_delay_days": up_gm["goal_delay_days"],
        "affordability_risk": up_risk,
        "can_afford": up_buffer >= minimum_buffer,
        "notes": (
            f"Pay ₹{purchase_amount:,.0f} upfront. "
            f"Savings drop to ₹{up_buffer:,.0f}."
        ),
    }

    # ── Scenario 3: EMI Plan ─────────────────────────────────────────────────
    if purchase_type == "emi" or True:  # Always compute EMI scenario
        emi_data = calculate_emi(purchase_amount, ir, tenure)
        emi_monthly = emi_data["monthly_emi"]
        emi_surplus = base_surplus - emi_monthly
        emi_buffer = current_savings  # savings intact for EMI
        emi_total_interest = emi_data["total_interest"]
        emi_gm = goal_metrics(emi_surplus)
        emi_risk = assess_risk(emi_surplus, emi_buffer, minimum_buffer, monthly_income)
        scenario_emi = {
            "name": "EMI Plan",
            "monthly_surplus": round(emi_surplus, 2),
            "monthly_emi": round(emi_monthly, 2),
            "cash_buffer_after": round(emi_buffer, 2),
            "total_interest": round(emi_total_interest, 2),
            "months_to_goal": emi_gm["months_to_goal"],
            "goal_delay_days": emi_gm["goal_delay_days"],
            "affordability_risk": emi_risk,
            "can_afford": emi_surplus >= 0,
            "notes": (
                f"Pay ₹{emi_monthly:,.0f}/month for {tenure} months. "
                f"Total interest: ₹{emi_total_interest:,.0f}."
            ),
        }
    else:
        scenario_emi = {**scenario_status_quo, "name": "EMI Plan", "notes": "EMI not applicable."}

    # ── Scenario 4: Delayed Purchase (wait 2 months) ──────────────────────────
    savings_in_2_months = current_savings + (base_surplus * 2)
    delay_buffer = savings_in_2_months - purchase_amount
    delay_surplus = base_surplus
    delay_gm = goal_metrics(delay_surplus)
    delay_risk = assess_risk(delay_surplus, delay_buffer, minimum_buffer, monthly_income)
    scenario_delayed = {
        "name": "Delayed Purchase",
        "monthly_surplus": round(delay_surplus, 2),
        "monthly_emi": 0.0,
        "cash_buffer_after": round(delay_buffer, 2),
        "total_interest": 0.0,
        "months_to_goal": delay_gm["months_to_goal"],
        "goal_delay_days": delay_gm["goal_delay_days"],
        "affordability_risk": delay_risk,
        "can_afford": delay_buffer >= minimum_buffer,
        "notes": (
            f"Wait 2 months; save ₹{savings_in_2_months:,.0f} first. "
            f"Then pay upfront."
        ),
    }

    # ── Scenario 5: Lower-Cost Alternative (assume a 25% cheaper option) ─────
    alt_amount = round(purchase_amount * 0.75, 2)
    alt_buffer = current_savings - alt_amount
    alt_surplus = base_surplus
    alt_gm = goal_metrics(alt_surplus)
    alt_risk = assess_risk(alt_surplus, alt_buffer, minimum_buffer, monthly_income)
    scenario_alternative = {
        "name": "Lower-Cost Alternative",
        "monthly_surplus": round(alt_surplus, 2),
        "monthly_emi": 0.0,
        "cash_buffer_after": round(alt_buffer, 2),
        "total_interest": 0.0,
        "months_to_goal": alt_gm["months_to_goal"],
        "goal_delay_days": alt_gm["goal_delay_days"],
        "affordability_risk": alt_risk,
        "can_afford": alt_buffer >= minimum_buffer,
        "notes": (
            f"Buy a 25% cheaper alternative for ₹{alt_amount:,.0f} upfront. "
            f"Savings drop to ₹{alt_buffer:,.0f} instead of ₹{up_buffer:,.0f}."
        ),
    }

    return [scenario_status_quo, scenario_upfront, scenario_emi, scenario_delayed, scenario_alternative]



def choose_recommended(scenarios: List[Dict]) -> str:
    """Pick the most suitable scenario based on risk and affordability."""
    # Prefer can_afford scenarios with lowest risk
    risk_order = {"low": 0, "medium": 1, "high": 2, "very_high": 3}
    affordable = [s for s in scenarios if s.get("can_afford") and s["name"] != "Status Quo"]
    if not affordable:
        return "Status Quo"
    affordable.sort(key=lambda s: (risk_order.get(s["affordability_risk"], 99), s["total_interest"]))
    return affordable[0]["name"]
