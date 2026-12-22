"""
FinWise AI — Explainable Financial Risk Engine.

Rule-based detection with explicit thresholds, reasons and corrective actions.
Every indicator reports the measured value, the threshold breached and the
priority of fixing it. Nothing here is a trained model.
"""
from decimal import Decimal
from typing import Dict, Any, List

from app.services.calculator import calculate_base_surplus, months_to_goal

SEVERITY_ORDER = {"none": 0, "info": 1, "warning": 2, "high": 3, "critical": 4}


def _d(v) -> Decimal:
    try:
        return Decimal(str(v or 0))
    except Exception:
        return Decimal("0")


def build_risk_assessment(
    monthly_income: float,
    fixed_expenses: float,
    commitments_total: float,
    current_savings: float,
    minimum_buffer: float,
    savings_goals: List[Dict[str, Any]] = None,
    health_score: int = None,
    emi_total: float = None,
) -> Dict[str, Any]:

    income = _d(monthly_income)
    fixed = _d(fixed_expenses)
    commitments = _d(commitments_total)
    savings = _d(current_savings)
    min_buffer = _d(minimum_buffer)
    essentials = fixed + commitments
    surplus = _d(calculate_base_surplus(monthly_income, fixed_expenses, commitments_total))

    indicators: List[Dict[str, Any]] = []

    def add(code, title, severity, status, reason, action="", impact=""):
        indicators.append({
            "code": code,
            "title": title,
            "severity": severity,
            "status": status,
            "reason": reason,
            "recommended_action": action,
            "estimated_impact": impact,
        })

    pct = lambda v: f"{float(v / income) * 100:.0f}%" if income > 0 else "n/a"

    # 1 — Cash-flow deficit
    if surplus < 0:
        add(
            "cashflow_deficit", "Negative Monthly Cash Flow", "critical", "detected",
            f"Essential outflow (₹{float(essentials):,.0f}) exceeds income (₹{float(income):,.0f}); "
            f"the deficit is ₹{float(-surplus):,.0f} per month.",
            "Reduce fixed expenses or commitments, or increase income before taking on any new purchase.",
            impact=f"₹{float(-surplus) * 6:,.0f} of additional debt/erosion over 6 months if unchanged.",
        )
    else:
        add("cashflow_deficit", "Monthly Cash Flow", "none", "ok",
            f"Surplus of ₹{float(surplus):,.0f} per month ({pct(surplus)} of income) remains after essentials.",
            "Keep recurring costs flat so the surplus can fund goals.")

    # 2 — Expense-to-income ratio
    expense_ratio = (essentials / income) if income > 0 else Decimal("1")
    if expense_ratio > Decimal("0.70"):
        add("expense_ratio", "High Expense-to-Income Ratio", "high", "detected",
            f"Fixed expenses and commitments consume {float(expense_ratio) * 100:.0f}% of income "
            f"(threshold: 70%).",
            "Audit the largest recurring lines (rent, subscriptions, EMIs) and cut or renegotiate at least one.",
        )
    elif expense_ratio > Decimal("0.50"):
        add("expense_ratio", "Elevated Expense-to-Income Ratio", "warning", "watch",
            f"Essentials consume {float(expense_ratio) * 100:.0f}% of income; above the 50% comfort zone.",
            "Target bringing essentials below 50% of income to widen your surplus.")
    else:
        add("expense_ratio", "Expense-to-Income Ratio", "none", "ok",
            f"Essentials consume {float(expense_ratio) * 100:.0f}% of income — within the healthy band.")

    # 3 — EMI burden
    emi_total = _d(commitments_total) if emi_total is None else _d(emi_total)
    emi_ratio = (emi_total / income) if income > 0 else Decimal("1")
    if emi_ratio > Decimal("0.30"):
        add("emi_burden", "High EMI Burden", "critical" if emi_ratio > Decimal("0.50") else "high", "detected",
            f"EMI-class commitments of ₹{float(emi_total):,.0f} absorb {float(emi_ratio) * 100:.0f}% of income "
            f"(safe ceiling: 30%).",
            "Avoid new financed purchases and prioritise closing the smallest EMI early.",
            impact=f"Freeing this burden would restore ₹{float(emi_total):,.0f}/mo of surplus.")
    elif emi_ratio > Decimal("0"):
        add("emi_burden", "EMI Burden", "none", "ok",
            f"EMI commitments of ₹{float(emi_total):,.0f} absorb {float(emi_ratio) * 100:.0f}% of income — "
            f"below the 30% ceiling.")
    else:
        add("emi_burden", "EMI Burden", "none", "ok",
            "No EMI-class commitments are recorded against income (0%).",
            "Keep total EMI obligations below 30% of income when adding new financed purchases.")

    # 4 — Emergency fund coverage
    coverage = (savings / essentials) if essentials > 0 else Decimal("0")
    if coverage < 3:
        add("emergency_coverage", "Thin Emergency Fund", "critical" if coverage < 1 else "high", "detected",
            f"Savings cover only {float(coverage):.1f} months of essential expenses (target: 6 months).",
            f"Direct surplus towards the emergency fund first; "
            f"₹{float(max(essentials * Decimal('6') - savings, Decimal('0'))):,.0f} more reaches a 6-month cushion.",
        )
    elif coverage < 6:
        add("emergency_coverage", "Emergency Fund Below Target", "warning", "watch",
            f"Savings cover {float(coverage):.1f} months of essentials; the recommended target is 6 months.",
            "Continue regular contributions until six months of runway is banked.")
    else:
        add("emergency_coverage", "Emergency Fund Coverage", "none", "ok",
            f"Savings cover {float(coverage):.1f} months of essential expenses — at or above target.")

    # 5 — Minimum buffer breach
    if savings < min_buffer:
        add("buffer_breach", "Below Minimum Safety Buffer", "critical", "detected",
            f"Current savings (₹{float(savings):,.0f}) are below your own stated minimum buffer "
            f"(₹{float(min_buffer):,.0f}).",
            "Restore the buffer before discretionary purchases; treat this as a hard personal rule.",
        )

    # 6 — Savings rate
    savings_rate = (surplus / income) if income > 0 else Decimal("0")
    if savings_rate < Decimal("0.10"):
        add("savings_rate", "Low Savings Rate", "high" if savings_rate > 0 else "critical", "detected",
            f"Only {float(savings_rate) * 100:.0f}% of income is left over each month (healthy: 20%).",
            "Automate a standing transfer on payday so saving happens before spending.")
    else:
        add("savings_rate", "Savings Rate", "none", "ok",
            f"{float(savings_rate) * 100:.0f}% of income remains as monthly surplus.")

    # 7 — Goal affordability (can the surplus fund the planned contributions?)
    required = sum(_d(g.get("monthly_contribution")) for g in (savings_goals or []))
    if savings_goals and required > surplus:
        add("goal_affordability", "Savings Goals Exceed Surplus", "high", "detected",
            f"Planned monthly goal contributions total ₹{float(required):,.0f} but the surplus is only "
            f"₹{float(surplus):,.0f} — the plan is not fundable as written.",
            "Lower contributions or extend target dates so total contributions fit inside the surplus.",
        )
    elif savings_goals:
        add("goal_affordability", "Goal Funding Feasibility", "none", "ok",
            f"Planned goal contributions (₹{float(required):,.0f}/mo) fit within the ₹{float(surplus):,.0f} surplus.")

    # 8 — Goal timeline realism for the first goal with a contribution
    for g in (savings_goals or []):
        m = months_to_goal(g.get("target_amount"), g.get("current_amount"), g.get("monthly_contribution"))
        if m is None and _d(g.get("target_amount")) > _d(g.get("current_amount")):
            add("goal_timeline", f"Goal “{g.get('name')}” Has No Funding Path", "warning", "detected",
                f"The goal targets ₹{float(_d(g.get('target_amount'))):,.0f} but no monthly contribution is set, "
                f"so it will never complete.",
                "Assign a monthly contribution; even a small amount starts a measurable timeline.")
        break  # analyse the primary goal only

    detected = [i for i in indicators if i["status"] != "ok"]
    worst = max((SEVERITY_ORDER[i["severity"]] for i in detected), default=0)
    classification = {0: "low", 1: "low", 2: "moderate", 3: "high", 4: "very_high"}[worst]

    priority_map = sorted(detected, key=lambda i: -SEVERITY_ORDER[i["severity"]])

    return {
        "classification": classification,
        "indicator_count": len(detected),
        "indicators": indicators,
        "priority_order": [i["code"] for i in priority_map],
        "health_score": health_score,
        "methodology": (
            "Threshold-based rules evaluated against your stored profile: cash-flow surplus sign, "
            "expense ratio (>50%/70%), EMI burden (>30% of income), emergency coverage (<3/<6 months), "
            "minimum buffer breach, savings rate (<10%) and goal affordability. Each rule states its "
            "threshold, so results are fully explainable and reproducible."
        ),
    }
