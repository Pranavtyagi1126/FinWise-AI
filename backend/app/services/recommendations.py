"""
FinWise AI — Personalized Financial Strategy Engine.

Rule-based recommendations derived strictly from the user's own stored data
(profile, commitments, goals, transaction categories and the risk indicators).
Each recommendation carries computed impact numbers, assumptions and a next action.
"""
from decimal import Decimal
from typing import Dict, Any, List
from datetime import date

from app.services.calculator import calculate_base_surplus, months_to_goal

PRIORITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _d(v) -> Decimal:
    try:
        return Decimal(str(v or 0))
    except Exception:
        return Decimal("0")


def generate_recommendations(
    monthly_income: float,
    fixed_expenses: float,
    commitments_total: float,
    current_savings: float,
    savings_goals: List[Dict[str, Any]] = None,
    category_totals: Dict[str, float] = None,
    risk_codes: List[str] = None,
) -> List[Dict[str, Any]]:
    recs: List[Dict[str, Any]] = []

    def add(title, priority, reason, data, impact, benefit, assumptions, action):
        recs.append({
            "title": title,
            "priority": priority,
            "reason": reason,
            "supporting_data": data,
            "estimated_impact": impact,
            "expected_benefit": benefit,
            "assumptions": assumptions,
            "next_action": action,
        })

    surplus = _d(calculate_base_surplus(monthly_income, fixed_expenses, commitments_total))
    essentials = _d(fixed_expenses) + _d(commitments_total)
    income = _d(monthly_income)
    savings = _d(current_savings)
    goals = savings_goals or []
    cats = category_totals or {}
    risk_codes = set(risk_codes or [])

    # 1 — Emergency fund first when coverage is thin
    coverage = (savings / essentials) if essentials > 0 else Decimal("0")
    if coverage < 6:
        gap = essentials * Decimal("6") - savings
        months = (gap / surplus) if surplus > 0 and gap > 0 else None
        add(
            "Build your emergency fund to six months of essentials",
            "critical" if coverage < 3 else "high",
            f"Savings currently cover only {float(coverage):.1f} months of essential spending "
            f"(₹{float(essentials):,.0f}/mo).",
            [f"Current savings: ₹{float(savings):,.0f}",
             f"6-month target: ₹{float(essentials * 6):,.0f}",
             f"Funding gap: ₹{float(gap):,.0f}"],
            f"₹{float(gap):,.0f} of protection; at your ₹{float(surplus):,.0f}/mo surplus the gap closes in "
            f"{float(months):.0f} months." if months is not None else
            "Gap cannot be funded from the current surplus — expenses must fall first.",
            "Absorbs income shocks and urgent expenses without new debt.",
            ["Essential outflow stays at its current level.", "Entire surplus is directed to the fund."],
            "Open a separate savings account and automate the surplus transfer on payday.",
        )

    # 2 — Discretionary category reduction when transaction data shows a top category
    if cats:
        top_cat, top_amt = max(cats.items(), key=lambda kv: kv[1])
        if _d(top_amt) > income * Decimal("0.05"):
            cut = _d(top_amt) * Decimal("0.20")
            add(
                f"Trim discretionary spending in “{top_cat.replace('_', ' ').title()}”",
                "high",
                f"Transactions show ₹{float(_d(top_amt)):,.0f} spent in this category — the largest "
                f"tracked block and {float(_d(top_amt) / income * 100):.0f}% of income.",
                [f"Category total: ₹{float(_d(top_amt)):,.0f}",
                 f"Monthly income: ₹{float(income):,.0f}"],
                f"A 20% reduction frees about ₹{float(cut):,.0f} per month "
                f"(₹{float(cut * 12):,.0f} per year).",
                "Widens monthly surplus and accelerates every savings goal.",
                ["Historical category pattern continues.", "A 20% cut is achievable without removing essentials."],
                f"Review recent “{top_cat}” transactions and cancel the lowest-value recurring items first.",
            )

    # 3 — EMI burden
    if "emi_burden" in risk_codes:
        add(
            "Reduce EMI burden before new financed purchases",
            "high",
            "EMI-class commitments absorb more than 30% of income, the standard safety ceiling.",
            ["Risk indicator: emi_burden"],
            "Every ₹1,000 of EMI closed restores ₹1,000 of monthly surplus.",
            "Restores cash-flow flexibility and lowers overall risk classification.",
            ["Smallest EMI is closed first (snowball method)."],
            "List your EMIs by outstanding balance and pre-close the smallest one.",
        )

    # 4 — Negative cash flow
    if surplus < 0:
        add(
            "Bring monthly cash flow back to positive",
            "critical",
            f"Essentials of ₹{float(essentials):,.0f} exceed income of ₹{float(income):,.0f}.",
            [f"Deficit: ₹{float(-surplus):,.0f} per month"],
            f"Closing the deficit stops ₹{float(-surplus) * 6:,.0f} of erosion over six months.",
            "Prevents savings depletion and new borrowing.",
            ["Deficit measured from stored profile figures."],
            "Identify one fixed expense and one commitment to remove this week.",
        )

    # 5 — Goal contribution alignment
    required = sum(_d(g.get("monthly_contribution")) for g in goals)
    if goals and required > surplus:
        over = required - surplus
        add(
            "Re-balance savings goal contributions to match your surplus",
            "high",
            f"Planned contributions total ₹{float(required):,.0f}/mo but surplus is ₹{float(surplus):,.0f}/mo "
            f"— ₹{float(over):,.0f} over-committed.",
            [f"Goals tracked: {len(goals)}", f"Over-commitment: ₹{float(over):,.0f}/mo"],
            f"Re-scaling contributions by {float(Decimal('1') - surplus / required if required else 0) * 100:.0f}% "
            f"makes the plan fundable.",
            "Goals become realistic and progress tracking stays meaningful.",
            ["Surplus remains stable month to month."],
            "Open the Savings Goals page and reduce monthly contributions to fit the surplus.",
        )

    # 6 — Goal acceleration when surplus is healthy and goals exist
    if goals and surplus > essentials * Decimal("0.10"):
        g = goals[0]
        m = months_to_goal(g.get("target_amount"), g.get("current_amount"), g.get("monthly_contribution"))
        extra = surplus * Decimal("0.25")
        if m:
            faster = months_to_goal(g.get("target_amount"), g.get("current_amount"),
                                    float(_d(g.get("monthly_contribution")) + extra))
            delta = (m - (faster or m)) * 30 if faster is not None else 0
            add(
                f"Accelerate your “{g.get('name')}” goal with spare surplus",
                "medium",
                f"The goal is on track for {m:.1f} months at ₹{float(_d(g.get('monthly_contribution'))):,.0f}/mo "
                f"while ₹{float(surplus):,.0f}/mo of surplus is available.",
                [f"Goal target: ₹{float(_d(g.get('target_amount'))):,.0f}",
                 f"Already saved: ₹{float(_d(g.get('current_amount'))):,.0f}"],
                f"Adding ₹{float(extra):,.0f}/mo finishes roughly {max(delta, 0):.0f} days sooner.",
                "Reaches the goal faster without new risk.",
                ["The extra contribution stays affordable each month."],
                "Raise this goal's monthly contribution on the Savings Goals page.",
            )

    # 7 — Savings rate guidance when moderate
    rate = (surplus / income) if income > 0 else Decimal("0")
    if Decimal("0.10") <= rate < Decimal("0.20"):
        add(
            "Push your savings rate from 10% towards 20%",
            "medium",
            f"Surplus is {float(rate) * 100:.0f}% of income; the healthy target is 20%.",
            [f"Surplus: ₹{float(surplus):,.0f}/mo", f"Income: ₹{float(income):,.0f}/mo"],
            f"₹{float(income * Decimal('0.20') - surplus):,.0f}/mo more takes you to the 20% mark.",
            "Improves the Financial Health Score's heaviest factor.",
            ["Income unchanged; reduction comes from discretionary spend."],
            "Set a payday auto-transfer for the additional amount.",
        )

    recs.sort(key=lambda r: PRIORITY_RANK.get(r["priority"], 9))
    return recs
