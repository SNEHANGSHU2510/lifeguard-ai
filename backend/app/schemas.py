from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator


def provider_schema(model: type[BaseModel]) -> dict:
    """Use a small generation grammar; enforce all constraints locally afterward.

    Gemini can reject valid JSON schemas when string/array bounds and date-time
    matchers make its constrained decoder too complex. Keep types, object shape,
    required fields, nullability and enums for generation, then validate the
    complete original Pydantic model before any database write.
    """
    unsupported = {
        "title",
        "default",
        "format",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "pattern",
        "multipleOf",
    }

    def simplify(value):
        if isinstance(value, dict):
            return {
                key: (
                    {name: simplify(schema) for name, schema in child.items()}
                    if key in {"properties", "$defs", "definitions"}
                    else simplify(child)
                )
                for key, child in value.items()
                if key not in unsupported
            }
        if isinstance(value, list):
            return [simplify(child) for child in value]
        return value

    return simplify(model.model_json_schema())


class Extraction(BaseModel):
    key: str = Field(min_length=1, max_length=200)
    kind: Literal["responsibility", "commitment"]
    title: str = Field(min_length=1, max_length=1000)
    owner: str = Field(max_length=320)
    deadline: datetime | None = None
    confidence: float = Field(ge=0, le=1)
    evidence: str = Field(max_length=2000)

    @field_validator("deadline")
    @classmethod
    def aware(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Deadline must contain timezone")
        return value


class Update(BaseModel):
    item_id: str
    change: Literal["completion", "deadline"]
    deadline: datetime | None = None
    confidence: float = Field(ge=0, le=1)
    evidence: str = Field(min_length=1, max_length=2000)

    @field_validator("deadline")
    @classmethod
    def aware(cls, value):
        return Extraction.aware(value)


class Analysis(BaseModel):
    score: int = Field(ge=0, le=100)
    summary: str = Field(max_length=2000)
    reason: str = Field(max_length=2000)
    promotional: bool = False
    actions: list[Extraction] = Field(default_factory=list, max_length=30)
    updates: list[Update] = Field(default_factory=list, max_length=30)


def category(score: int):
    return (
        "Critical"
        if score >= 85
        else "High"
        if score >= 65
        else "Moderate"
        if score >= 40
        else "Low"
        if score >= 20
        else "Negligible"
    )


class Preferences(BaseModel):
    timezone: str = "Asia/Kolkata"
    daily_hour: int = Field(default=8, ge=0, le=23)
    telegram_enabled: bool = False
    whatsapp_enabled: bool = False
    whatsapp_trial_reminders_enabled: bool = False
    whatsapp_number: str = Field(default="", pattern=r"^(\+[1-9]\d{7,14})?$")
    critical_alerts: bool = True
    deadline_reminders: bool = True

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            ZoneInfo(value)
        except (KeyError, ValueError):
            raise ValueError("Use a valid IANA timezone, such as Asia/Kolkata")
        return value


class ItemPatch(BaseModel):
    status: Literal["pending", "completed"]


class Feedback(BaseModel):
    score: int = Field(ge=0, le=100)


class Approval(BaseModel):
    approved: Literal[True]
