"""Integration tests for FastAPI endpoints."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.main import app
from app.database.database import Base, get_db

# In-memory SQLite for tests
TEST_DATABASE_URL = "sqlite:///./test_finwise.db"
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
Base.metadata.create_all(bind=engine)
client = TestClient(app)


@pytest.fixture  # suite-wide reset now lives in tests/conftest.py
def clean_db_unused():
    yield


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_register():
    r = client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "name": "Test User",
        "password": "password123",
    })
    assert r.status_code == 201
    data = r.json()
    assert "access_token" in data
    assert data["user"]["email"] == "test@example.com"


def test_register_duplicate():
    client.post("/api/v1/auth/register", json={
        "email": "dup@example.com", "name": "Dup", "password": "pass123"
    })
    r = client.post("/api/v1/auth/register", json={
        "email": "dup@example.com", "name": "Dup2", "password": "pass456"
    })
    assert r.status_code == 400


def test_login():
    client.post("/api/v1/auth/register", json={
        "email": "login@example.com", "name": "Login User", "password": "pass123"
    })
    r = client.post("/api/v1/auth/login", json={
        "email": "login@example.com", "password": "pass123"
    })
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_login_wrong_password():
    client.post("/api/v1/auth/register", json={
        "email": "bad@example.com", "name": "Bad", "password": "right"
    })
    r = client.post("/api/v1/auth/login", json={
        "email": "bad@example.com", "password": "wrong"
    })
    assert r.status_code == 401


def _get_token():
    r = client.post("/api/v1/auth/register", json={
        "email": "user@example.com", "name": "User", "password": "pass123"
    })
    return r.json()["access_token"]


def test_baseline_roundtrip():
    token = _get_token()
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "monthly_income": 50000,
        "fixed_expenses": 15000,
        "current_savings": 100000,
        "minimum_buffer": 20000,
        "commitments": [{"name": "Netflix", "amount": 500, "category": "subscription"}],
        "savings_goals": [{"name": "Laptop", "target_amount": 60000, "current_amount": 10000, "monthly_contribution": 5000}],
    }
    r = client.post("/api/v1/baseline", json=payload, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["monthly_surplus"] == pytest.approx(34500.0)
    assert len(data["commitments"]) == 1
    assert len(data["savings_goals"]) == 1

    # GET should return same data
    r2 = client.get("/api/v1/baseline", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["monthly_income"] == 50000


def test_simulate_requires_profile():
    token = _get_token()
    headers = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/v1/decisions/simulate", json={
        "item_name": "Phone", "purchase_amount": 20000,
        "purchase_type": "upfront",
    }, headers=headers)
    assert r.status_code == 400


def test_simulate_full():
    token = _get_token()
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/v1/baseline", json={
        "monthly_income": 50000, "fixed_expenses": 15000,
        "current_savings": 100000, "minimum_buffer": 20000,
        "commitments": [], "savings_goals": [],
    }, headers=headers)
    r = client.post("/api/v1/decisions/simulate", json={
        "item_name": "Laptop",
        "purchase_amount": 50000,
        "purchase_type": "emi",
        "emi_tenure": 12,
        "interest_rate": 12.0,
    }, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert len(data["scenarios"]) >= 5
    assert data["recommended_scenario"] in ["Upfront Purchase", "EMI Plan", "Delayed Purchase", "Status Quo"]
    assert data["ai_explanation"]


def test_decision_log():
    token = _get_token()
    headers = {"Authorization": f"Bearer {token}"}
    r = client.post("/api/v1/decisions/log", json={
        "item_name": "Phone",
        "purchase_amount": 15000,
        "purchase_type": "upfront",
        "final_decision": "proceed",
    }, headers=headers)
    assert r.status_code == 201
    log_id = r.json()["id"]

    r2 = client.get("/api/v1/decisions/log", headers=headers)
    assert r2.status_code == 200
    ids = [d["id"] for d in r2.json()]
    assert log_id in ids
