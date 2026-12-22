"""Schemas for the transaction intelligence module."""
from pydantic import BaseModel, field_validator
from typing import Optional, List, Dict, Any
from datetime import date, datetime


class TransactionOut(BaseModel):
    id: int
    txn_date: date
    description: str
    amount: float
    txn_type: str
    category: str
    source: str
    is_recurring: bool
    is_anomaly: bool
    anomaly_reason: Optional[str] = None

    model_config = {"from_attributes": True}


class TransactionListOut(BaseModel):
    items: List[TransactionOut]
    total: int
    page: int
    page_size: int


class CategoryTotal(BaseModel):
    category: str
    total: float
    count: int


class MonthlySummaryRow(BaseModel):
    month: str
    income: float
    expense: float
    net: float


class TransactionsSummaryOut(BaseModel):
    totals: Dict[str, float]
    categories: List[CategoryTotal]
    monthly: List[MonthlySummaryRow]
    anomalies: List[TransactionOut]
    recurring_suggestions: List[Dict[str, Any]]
    count: int


class UploadReport(BaseModel):
    ok: bool
    imported: int = 0
    duplicates_skipped: int = 0
    error_count: int = 0
    errors: List[str] = []
    error: Optional[str] = None
    message: str = ""


class SampleDataReport(BaseModel):
    ok: bool
    created: int
    message: str
