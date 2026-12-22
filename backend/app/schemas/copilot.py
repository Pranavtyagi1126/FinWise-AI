"""Schemas for the AI Copilot module."""
from pydantic import BaseModel, field_validator
from typing import List, Optional
from datetime import datetime


class CopilotMessageIn(BaseModel):
    message: str

    @field_validator("message")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Message cannot be empty")
        return v.strip()[:2000]


class CopilotMessageOut(BaseModel):
    id: int
    role: str
    content: str
    is_ai_generated: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class CopilotReplyOut(BaseModel):
    reply: str
    is_ai_generated: bool
