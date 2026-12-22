"""
Seed a fully-populated demo account so the platform can be demonstrated
end-to-end without manual data entry.

Usage (from the backend folder):
    py seed_demo.py            # create demo user if missing
    py seed_demo.py --reset    # delete and recreate the demo account

Demo credentials: demo@finwise.ai / Demo@1234
"""
import sys
from datetime import date

from app.database.database import SessionLocal, init_db
from app.models.user import User
from app.models.financial import (
    FinancialProfile, RecurringCommitment, SavingsGoal, DecisionLog, Transaction,
)
from app.core.security import hash_password
from app.services.transactions_service import generate_sample_transactions, detect_anomalies, detect_recurring
from app.services.alerts_service import refresh_alerts
from app.services.automation import (
    sync_subscription_reviews, generate_period_report, evaluate_user,
)
from app.models.financial import AutomationRule

DEMO_EMAIL = "demo@finwise.ai"
DEMO_PASSWORD = "Demo@1234"


def seed(reset: bool = False) -> str:
    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == DEMO_EMAIL).first()
        if user and not reset:
            return "Demo account already exists — nothing to do."
        if user:
            db.delete(user)
            db.commit()

        user = User(email=DEMO_EMAIL, name="Demo User", hashed_password=hash_password(DEMO_PASSWORD))
        db.add(user)
        db.commit()
        db.refresh(user)

        db.add(FinancialProfile(
            user_id=user.id,
            monthly_income=52000,
            fixed_expenses=16500,
            current_savings=84000,
            minimum_buffer=25000,
        ))
        for name, amount, category in [
            ("Phone EMI", 2100, "emi"),
            ("Laptop EMI", 1850, "emi"),
            ("Netflix", 199, "subscription"),
            ("Spotify", 119, "subscription"),
            ("Gym", 1200, "other"),
        ]:
            db.add(RecurringCommitment(user_id=user.id, name=name, amount=amount, category=category))
        db.add(SavingsGoal(user_id=user.id, name="Emergency Fund Top-up",
                           target_amount=150000, current_amount=84000, monthly_contribution=6000,
                           target_date=date(date.today().year + 1, 3, 31)))
        db.add(SavingsGoal(user_id=user.id, name="Japan Trip",
                           target_amount=120000, current_amount=18000, monthly_contribution=4000))
        db.add(DecisionLog(
            user_id=user.id, item_name="Noise Smartwatch", purchase_amount=4500,
            purchase_type="upfront", final_decision="proceed",
            ai_explanation="Affordable: savings remain far above the minimum buffer after an upfront payment.",
        ))
        db.add(DecisionLog(
            user_id=user.id, item_name="iPhone 15", purchase_amount=79900,
            purchase_type="emi", emi_tenure=12, interest_rate=14.0, final_decision="delay",
            ai_explanation="EMI would absorb most of the monthly surplus; delaying was recommended.",
        ))
        db.commit()

        db.add_all(generate_sample_transactions(user.id))
        db.commit()
        db.refresh(user)
        detect_anomalies(db, user.id)
        detect_recurring(db, user.id)
        refresh_alerts(db, user)

        # Real automation demo data: two active rules, subscription predictions,
        # stored automated reports and a first scheduler-style evaluation.
        existing_rules = db.query(AutomationRule).filter(AutomationRule.user_id == user.id).count()
        if existing_rules == 0:
            db.add(AutomationRule(
                user_id=user.id,
                name="Spending cap guard",
                description="Alert me when tracked monthly spending crosses ₹20,000.",
                trigger_type="scheduled", schedule="weekly",
                condition_type="monthly_spending_over", threshold=20000.0,
                action_type="generate_alert", status="active",
            ))
            db.add(AutomationRule(
                user_id=user.id,
                name="Savings rate floor",
                description="Recommend a safe saving level whenever the savings rate drops below 20%.",
                trigger_type="event", event_type="profile_updated",
                condition_type="savings_rate_below", threshold=20.0,
                action_type="generate_recommendation", status="active",
            ))
            db.commit()
        sync_subscription_reviews(db, user)
        generate_period_report(db, user, "weekly")
        generate_period_report(db, user, "monthly")
        evaluate_user(db, user)

        return (f"Demo account ready: {DEMO_EMAIL} / {DEMO_PASSWORD} "
                f"(sample transactions, goals, commitments, alerts, automation rules, "
                f"subscription predictions and automated reports included).")
    finally:
        db.close()


if __name__ == "__main__":
    print(seed(reset="--reset" in sys.argv))
