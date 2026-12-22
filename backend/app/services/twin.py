"""
FinWise AI — Financial Digital Twin Engine.

Simulates a user's financial trajectory under a set of scenario overrides,
WITHOUT touching the stored profile. All money math runs in Decimal here.
Baseline and scenario trajectories are produced side by side so the frontend
can chart the divergence directly.
"""
from decimal import Decimal
from typing import Dict, Any, List, Optional

from app.services.calculator import calculate_emi, calculate_base_surplus, months_to_goal
from app.services.health import compute_health_score
from app.services.risk import build_risk_assessment


def _d(v) -> Decimal:
    try:
        return Decimal(str(v)) if v is not None else Decimal("0")
    except Exception:
        return Decimal("0")


def _months_projection(
    income: Decimal,
    outflow: Decimal,
    starting_savings: Decimal,
    months: int,
    upfront_hit: Decimal = Decimal("0"),
    emi: Decimal = Decimal("0"),
    emi_months: int = 0,
    emergency_hit: Decimal = Decimal("0"),
) -> List[Dict[str, Any]]:
    """Month-by-month trajectory. One-off hits occur in month 1."""
    rows = []
    savings = starting_savings
    for m in range(1, months + 1):
        month_emi = emi if m <= emi_months else Decimal("0")
        month_outflow = outflow + month_emi
        net = income - month_outflow
        if m == 1:
            savings -= upfront_hit + emergency_hit
        savings += net
        rows.append({
            "month": m,
            "income": float(income.quantize(Decimal("0.01"))),
            "outflow": float(month_outflow.quantize(Decimal("0.01"))),
            "net_cash_flow": float(net.quantize(Decimal("0.01"))),
            "emi": float(month_emi.quantize(Decimal("0.01"))),
            "savings": float(savings.quantize(Decimal("0.01"))),
        })
    return rows


def run_twin_simulation(
    baseline: Dict[str, Any],
    scenario: Dict[str, Any],
) -> Dict[str, Any]:
    """
    baseline: {
      monthly_income, fixed_expenses, commitments_total, emi_total,
      current_savings, minimum_buffer, savings_goals:[{name,target,current,monthly_contribution}]
    }
    scenario: overrides — income_override, income_change_pct, additional_income,
      expense_override, additional_expense, extra_recurring, additional_emi_amount,
      additional_emi_tenure, additional_emi_rate, emergency_expense, purchase_amount,
      purchase_mode (upfront|emi), purchase_emi_tenure, purchase_emi_rate, months
    """
    months = int(scenario.get("months") or 12)
    months = max(1, min(months, 36))

    b_income = _d(baseline.get("monthly_income"))
    b_fixed = _d(baseline.get("fixed_expenses"))
    b_commit = _d(baseline.get("commitments_total"))
    b_savings = _d(baseline.get("current_savings"))
    min_buffer = _d(baseline.get("minimum_buffer"))
    goals = baseline.get("savings_goals") or []

    # ── Resolve scenario income ──────────────────────────────────────────────
    if scenario.get("income_override") is not None:
        s_income = _d(scenario["income_override"])
    else:
        s_income = b_income
    if scenario.get("income_change_pct"):
        s_income = s_income * (Decimal("1") + _d(scenario["income_change_pct"]) / Decimal("100"))
    s_income += _d(scenario.get("additional_income"))

    # ── Resolve scenario expenses ─────────────────────────────────────────────
    if scenario.get("expense_override") is not None:
        s_fixed = _d(scenario["expense_override"])
    else:
        s_fixed = b_fixed
    s_fixed += _d(scenario.get("additional_expense"))
    s_commit = b_commit + _d(scenario.get("extra_recurring"))

    # ── New EMIs ─────────────────────────────────────────────────────────────
    emi_amount = Decimal("0")
    emi_months = 0
    total_new_interest = Decimal("0")
    if _d(scenario.get("additional_emi_amount")) > 0:
        r = calculate_emi(
            float(_d(scenario["additional_emi_amount"])),
            float(_d(scenario.get("additional_emi_rate"))),
            int(scenario.get("additional_emi_tenure") or 12),
        )
        emi_amount = _d(r["monthly_emi"])
        emi_months = int(scenario.get("additional_emi_tenure") or 12)
        total_new_interest += _d(r["total_interest"])

    # ── Purchase modelling ────────────────────────────────────────────────────
    upfront_hit = Decimal("0")
    purchase_emi = Decimal("0")
    if _d(scenario.get("purchase_amount")) > 0:
        if (scenario.get("purchase_mode") or "upfront") == "emi":
            pr = calculate_emi(
                float(_d(scenario["purchase_amount"])),
                float(_d(scenario.get("purchase_emi_rate"))),
                int(scenario.get("purchase_emi_tenure") or 12),
            )
            purchase_emi = _d(pr["monthly_emi"])
            emi_months = max(emi_months, int(scenario.get("purchase_emi_tenure") or 12))
            total_new_interest += _d(pr["total_interest"])
        else:
            upfront_hit = _d(scenario["purchase_amount"])

    total_emi = emi_amount + purchase_emi

    # ── Trajectories ──────────────────────────────────────────────────────────
    baseline_rows = _months_projection(b_income, b_fixed + b_commit, b_savings, months)
    scenario_rows = _months_projection(
        s_income, s_fixed + s_commit, b_savings, months,
        upfront_hit=upfront_hit,
        emi=total_emi,
        emi_months=emi_months,
        emergency_hit=_d(scenario.get("emergency_expense")),
    )

    b_end = _d(baseline_rows[-1]["savings"])
    s_end = _d(scenario_rows[-1]["savings"])
    essentials_base = b_fixed + b_commit
    essentials_scn = s_fixed + s_commit + total_emi

    def coverage(sav: Decimal, ess: Decimal) -> float:
        return float((sav / ess).quantize(Decimal("0.1"))) if ess > 0 else 0.0

    def deficit_month(rows: List[Dict[str, Any]]) -> Optional[int]:
        for r in rows:
            if _d(r["savings"]) < min_buffer:
                return r["month"]
        return None

    b_health = compute_health_score(
        float(b_income), float(b_fixed), float(b_commit), float(b_savings), goals,
        monthly_emi_total=float(_d(baseline.get("emi_total"))),
    )
    s_health = compute_health_score(
        float(s_income), float(s_fixed), float(s_commit), float(b_savings), goals,
        monthly_emi_total=float(_d(baseline.get("emi_total")) + total_emi),
    )

    b_risk = build_risk_assessment(
        float(b_income), float(b_fixed), float(b_commit), float(b_savings),
        float(min_buffer), goals, b_health["score"], emi_total=float(_d(baseline.get("emi_total"))),
    )
    s_risk = build_risk_assessment(
        float(s_income), float(s_fixed), float(s_commit + 0), float(b_savings),
        float(min_buffer), goals, s_health["score"], emi_total=float(_d(baseline.get("emi_total")) + total_emi),
    )

    # ── Goal delay under the scenario ──────────────────────────────────────────
    goal_impacts = []
    s_surplus = s_income - essentials_scn
    b_surplus = b_income - essentials_base
    for g in goals:
        contrib = _d(g.get("monthly_contribution"))
        eff_scn = min(contrib, max(s_surplus, Decimal("0"))) if contrib > 0 else max(s_surplus, Decimal("0"))
        eff_base = contrib if contrib > 0 else max(b_surplus, Decimal("0"))
        m_base = months_to_goal(g.get("target_amount"), g.get("current_amount"), float(eff_base) or None)
        m_scn = months_to_goal(g.get("target_amount"), g.get("current_amount"), float(eff_scn) or None)
        if m_scn is None:
            delay_days = 999 if m_base is not None else 0
        else:
            delay_days = max(0.0, (m_scn - (m_base or 0)) * 30)
        goal_impacts.append({
            "goal": g.get("name"),
            "baseline_months": m_base,
            "scenario_months": m_scn,
            "delay_days": round(delay_days, 1),
        })

    return {
        "months": months,
        "baseline": {
            "rows": baseline_rows,
            "end_savings": float(b_end.quantize(Decimal("0.01"))),
            "monthly_surplus": float(b_surplus.quantize(Decimal("0.01"))),
            "emergency_coverage_months": coverage(b_savings, essentials_base),
            "health_score": b_health["score"],
            "health_classification": b_health["classification"],
            "risk_classification": b_risk["classification"],
        },
        "scenario": {
            "rows": scenario_rows,
            "end_savings": float(s_end.quantize(Decimal("0.01"))),
            "monthly_surplus": float(s_surplus.quantize(Decimal("0.01"))),
            "emergency_coverage_months": coverage(b_savings, essentials_scn),
            "health_score": s_health["score"],
            "health_classification": s_health["classification"],
            "risk_classification": s_risk["classification"],
            "savings_delta_vs_baseline": float((s_end - b_end).quantize(Decimal("0.01"))),
            "buffer_breach_month": deficit_month(scenario_rows),
            "new_emi_total": float(total_emi.quantize(Decimal("0.01"))),
            "total_new_interest": float(total_new_interest.quantize(Decimal("0.01"))),
        },
        "goal_impacts": goal_impacts,
        "health_factor_deltas": [
            {
                "code": f_s["code"], "name": f_s["name"],
                "baseline_points": f_b["points"], "scenario_points": f_s["points"],
                "delta": round(f_s["points"] - f_b["points"], 1),
            }
            for f_s, f_b in zip(s_health["factors"], b_health["factors"])
        ],
        "notes": (
            "Simulated figures are estimates derived from your stored profile plus the assumptions you "
            "entered. They do not change your actual profile and are not guarantees of future performance."
        ),
    }


def baseline_from_user(user) -> Dict[str, Any]:
    """Build the twin baseline payload from the authenticated user's real data."""
    profile = user.financial_profile
    commitments_total = sum(c.amount for c in user.commitments)
    emi_total = sum(c.amount for c in user.commitments if c.category == "emi")
    return {
        "monthly_income": profile.monthly_income if profile else 0.0,
        "fixed_expenses": profile.fixed_expenses if profile else 0.0,
        "commitments_total": commitments_total,
        "emi_total": emi_total,
        "current_savings": profile.current_savings if profile else 0.0,
        "minimum_buffer": profile.minimum_buffer if profile else 0.0,
        "savings_goals": [
            {
                "name": g.name,
                "target_amount": g.target_amount,
                "current_amount": g.current_amount,
                "monthly_contribution": g.monthly_contribution,
            }
            for g in user.savings_goals if g.is_active
        ],
    }
