"""
FinWise AI — Predictive Financial Analytics (baseline statistical methods).

Techniques used, honestly labelled:
  * 3-month moving average
  * least-squares linear trend on monthly history
  * blended forecast, with trend growth clamped to ±20% of the latest actual

No trained ML model is claimed. When fewer than three months of transaction
history exist the module reports insufficient data instead of guessing.
"""
from decimal import Decimal
from typing import Dict, Any, List, Optional
from datetime import date
from collections import defaultdict

from app.services.calculator import calculate_base_surplus, months_to_goal


def _d(v) -> Decimal:
    try:
        return Decimal(str(v or 0))
    except Exception:
        return Decimal("0")


def monthly_aggregates(transactions: List) -> List[Dict[str, Any]]:
    """Group transactions into (month, income, expense, net) rows, oldest first."""
    buckets: Dict[str, Dict[str, float]] = defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    for t in transactions:
        key = t.txn_date.strftime("%Y-%m") if hasattr(t.txn_date, "strftime") else str(t.txn_date)[:7]
        buckets[key]["income" if t.txn_type == "income" else "expense"] += float(t.amount or 0)
    rows = []
    for month in sorted(buckets.keys()):
        b = buckets[month]
        rows.append({
            "month": month,
            "income": round(b["income"], 2),
            "expense": round(b["expense"], 2),
            "net": round(b["income"] - b["expense"], 2),
        })
    return rows


def _moving_average(values: List[float], window: int = 3) -> Optional[float]:
    if len(values) < window:
        return None
    return sum(values[-window:]) / window


def _linear_trend(values: List[float]) -> Optional[float]:
    """Least-squares slope/intercept; forecast the next point."""
    n = len(values)
    if n < 2:
        return None
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(values) / n
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values))
    den = sum((x - mean_x) ** 2 for x in xs)
    if den == 0:
        return None
    slope = num / den
    intercept = mean_y - slope * mean_x
    return intercept + slope * n


def _forecast_series(values: List[float], horizon: int) -> Optional[List[float]]:
    """Blend moving average and clamped linear trend; None when data is thin."""
    if len(values) < 3:
        return None
    ma = _moving_average(values)
    trend = _linear_trend(values)
    if trend is None:
        return None
    latest = values[-1]
    max_step = abs(latest) * 0.20
    trend = max(min(trend, latest + float(max_step)), latest - float(max_step))
    base = (ma + trend) / 2
    if base < 0:
        base = 0.0
    out = []
    for _ in range(horizon):
        out.append(round(base, 2))
    return out


def build_analytics(
    transactions: List,
    monthly_income: float,
    fixed_expenses: float,
    commitments_total: float,
    current_savings: float,
    savings_goals: List[Dict[str, Any]] = None,
    horizon: int = 6,
) -> Dict[str, Any]:
    history = monthly_aggregates(transactions)
    expenses_hist = [r["expense"] for r in history]
    income_hist = [r["income"] for r in history]

    expense_fc = _forecast_series(expenses_hist, horizon)
    income_fc = _forecast_series(income_hist, horizon)

    # Cash-flow forecast: prefer transaction-derived series; fall back to the
    # stored profile (clearly labelled as an assumption, not a prediction).
    if expense_fc is not None or income_fc is not None:
        exp_series = expense_fc or [float(fixed_expenses + commitments_total)] * horizon
        inc_series = income_fc or [float(monthly_income)] * horizon
        basis = "transaction history (3-month moving average blended with a clamped linear trend)"
    else:
        inc_series = [float(monthly_income)] * horizon
        exp_series = [float(fixed_expenses + commitments_total)] * horizon
        basis = "stored profile figures — repeated as a flat assumption (no statistical forecast possible yet)"

    cashflow_fc = []
    savings = _d(current_savings)
    savings_path = []
    for i in range(horizon):
        net = inc_series[i] - exp_series[i]
        savings += _d(net)
        cashflow_fc.append({
            "month_offset": i + 1,
            "forecast_income": round(inc_series[i], 2),
            "forecast_expense": round(exp_series[i], 2),
            "forecast_net": round(net, 2),
            "projected_savings": round(float(savings), 2),
        })
        savings_path.append(round(float(savings), 2))

    # Goal completion prediction — primary goal funded by forecast net cash flow
    goal_pred = None
    goals = savings_goals or []
    if goals:
        g = goals[0]
        avg_net = sum(c["forecast_net"] for c in cashflow_fc) / max(len(cashflow_fc), 1)
        m = months_to_goal(g.get("target_amount"), g.get("current_amount"), max(avg_net, 0.0) or None)
        goal_pred = {
            "goal": g.get("name"),
            "target_amount": g.get("target_amount"),
            "current_amount": g.get("current_amount"),
            "forecast_monthly_capacity": round(avg_net, 2),
            "predicted_months_to_complete": m,
            "note": (
                "Prediction assumes the average forecast net cash flow is applied to this goal each month. "
                "It is a projection, not a guarantee."
            ),
        }

    # Emergency fund planning
    essentials = _d(fixed_expenses) + _d(commitments_total)
    target_fund = essentials * Decimal("6")
    gap = max(target_fund - _d(current_savings), Decimal("0"))
    surplus = _d(calculate_base_surplus(monthly_income, fixed_expenses, commitments_total))
    months_to_fund = (gap / surplus) if surplus > 0 and gap > 0 else (0 if gap == 0 else None)

    sufficiency = len(history) >= 3
    return {
        "history": history,
        "expense_forecast": expense_fc,
        "income_forecast": income_fc,
        "cashflow_forecast": cashflow_fc,
        "savings_forecast": savings_path,
        "goal_prediction": goal_pred,
        "emergency_fund": {
            "target_amount": float(target_fund.quantize(Decimal("0.01"))),
            "current_amount": float(_d(current_savings)),
            "funding_gap": float(gap.quantize(Decimal("0.01"))),
            "required_monthly_contribution": float((gap / Decimal("12")).quantize(Decimal("0.01"))) if gap > 0 else 0.0,
            "estimated_months_to_target": float(months_to_fund) if months_to_fund is not None else None,
            "explanation": (
                "Target = 6 × essential monthly outflow (fixed expenses + commitments). The funding gap is "
                "the remaining amount; months-to-target divides the gap by your monthly surplus."
            ),
        },
        "data_sufficiency": {
            "sufficient": sufficiency,
            "months_of_history": len(history),
            "message": (
                f"{len(history)} month(s) of transaction history available. "
                + ("Baseline statistical forecasting (moving average + clamped trend) is active."
                   if sufficiency else
                   "At least 3 months are required for forecasting; import more statement CSVs or load sample data.")
            ),
        },
        "methodology": (
            "Forecasts blend a 3-month moving average with a least-squares linear trend whose growth is "
            "clamped to ±20% of the latest actual value. These are baseline statistical methods, "
            "not trained machine-learning models; accuracy is not claimed."
        ),
        "forecast_basis": basis,
        "assumptions": [
            "Income and expense behaviour continues as observed in history.",
            "Trend growth is capped at ±20% of the latest actual month.",
            "No one-off windfalls or emergencies are modelled.",
        ],
    }
