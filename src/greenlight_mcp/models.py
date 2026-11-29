from __future__ import annotations

import datetime
import math
import os
import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_MAX_CHORE_AMOUNT = 100.0
SAFE_ID_REGEX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def get_max_chore_amount() -> float:
    """Return configured per-chore dollar cap (defaults to $100.00)."""
    raw = os.getenv("GREENLIGHT_MAX_CHORE_AMOUNT", "").strip()
    if not raw:
        return DEFAULT_MAX_CHORE_AMOUNT
    try:
        val = float(raw)
        if math.isfinite(val) and val > 0:
            return val
    except ValueError:
        pass
    return DEFAULT_MAX_CHORE_AMOUNT


def validate_safe_identifier(value: str, field_name: str = "id") -> str:
    """Ensure resource IDs cannot perform URL path traversal or query injection."""
    cleaned = value.strip()
    if not SAFE_ID_REGEX.fullmatch(cleaned):
        raise ValueError(
            f"Invalid {field_name} format: must be 1-64 alphanumeric, underscore, or hyphen characters."
        )
    return cleaned


class ChoreFrequency(StrEnum):
    ONCE = "once"
    DAILY = "daily"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"


class ChoreType(StrEnum):
    ALLOWANCE = "allowance"
    PAY_PER_CHORE = "pay_per_chore"
    ROUTINE = "routine"
    UP_FOR_GRABS = "up_for_grabs"


class DayOfWeek(StrEnum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"


DAY_ALIASES: dict[str, DayOfWeek] = {
    "mon": DayOfWeek.MONDAY,
    "monday": DayOfWeek.MONDAY,
    "tue": DayOfWeek.TUESDAY,
    "tues": DayOfWeek.TUESDAY,
    "tuesday": DayOfWeek.TUESDAY,
    "wed": DayOfWeek.WEDNESDAY,
    "weds": DayOfWeek.WEDNESDAY,
    "wednesday": DayOfWeek.WEDNESDAY,
    "thu": DayOfWeek.THURSDAY,
    "thur": DayOfWeek.THURSDAY,
    "thurs": DayOfWeek.THURSDAY,
    "thursday": DayOfWeek.THURSDAY,
    "fri": DayOfWeek.FRIDAY,
    "friday": DayOfWeek.FRIDAY,
    "sat": DayOfWeek.SATURDAY,
    "saturday": DayOfWeek.SATURDAY,
    "sun": DayOfWeek.SUNDAY,
    "sunday": DayOfWeek.SUNDAY,
}


class ChildProfile(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    first_name: str
    last_name: str | None = ""
    full_name: str | None = None
    role: str = "child"
    balance: float | None = None

    def model_post_init(self, __context: Any) -> None:
        if not self.full_name:
            self.full_name = f"{self.first_name} {self.last_name or ''}".strip()


class ChoreItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(..., min_length=1, max_length=200, description="Title of the chore")
    description: str = Field(default="", max_length=1000, description="Optional chore details/instructions")
    amount: float = Field(default=0.0, ge=0.0, description="Reward/payment amount in dollars (e.g. 1.50)")
    frequency: ChoreFrequency = Field(
        default=ChoreFrequency.ONCE,
        description="Frequency: once, daily, weekly, biweekly, monthly",
    )
    chore_type: ChoreType = Field(
        default=ChoreType.ALLOWANCE,
        description="Category: allowance, pay_per_chore, routine, or up_for_grabs",
    )
    days: list[str] = Field(
        default_factory=list,
        description="Days of the week if recurring weekly (e.g. ['monday', 'friday'])",
    )
    due_date: str | None = Field(
        default=None,
        description="Due date in YYYY-MM-DD format for one-time chores",
    )
    child_id: str | None = Field(default=None, description="Greenlight child ID")
    child_name: str | None = Field(
        default=None, max_length=100, description="Child's name for ID resolution"
    )
    requires_photo: bool = Field(default=False, description="Whether child must submit photo proof")

    @field_validator("title", mode="before")
    @classmethod
    def validate_title(cls, v: Any) -> str:
        if v is None:
            raise ValueError("Chore title is required.")
        cleaned = str(v).replace("\x00", "").strip()
        if not cleaned:
            raise ValueError("Chore title cannot be empty.")
        return cleaned

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v).replace("\x00", "").strip()

    @field_validator("frequency", mode="before")
    @classmethod
    def parse_frequency(cls, v: Any) -> ChoreFrequency:
        if isinstance(v, ChoreFrequency):
            return v
        if v is None or str(v).strip() == "":
            return ChoreFrequency.ONCE
        s = str(v).strip().lower()
        mapping = {
            "once": ChoreFrequency.ONCE,
            "one_time": ChoreFrequency.ONCE,
            "one-time": ChoreFrequency.ONCE,
            "single": ChoreFrequency.ONCE,
            "daily": ChoreFrequency.DAILY,
            "everyday": ChoreFrequency.DAILY,
            "every_day": ChoreFrequency.DAILY,
            "day": ChoreFrequency.DAILY,
            "weekly": ChoreFrequency.WEEKLY,
            "week": ChoreFrequency.WEEKLY,
            "biweekly": ChoreFrequency.BIWEEKLY,
            "bi-weekly": ChoreFrequency.BIWEEKLY,
            "monthly": ChoreFrequency.MONTHLY,
            "month": ChoreFrequency.MONTHLY,
        }
        if s in mapping:
            return mapping[s]
        valid = ", ".join(f.value for f in ChoreFrequency)
        raise ValueError(f"Invalid frequency '{v}'. Must be one of: {valid}.")

    @field_validator("chore_type", mode="before")
    @classmethod
    def parse_chore_type(cls, v: Any) -> ChoreType:
        if isinstance(v, ChoreType):
            return v
        if v is None or str(v).strip() == "":
            return ChoreType.ALLOWANCE
        s = str(v).strip().lower().replace("-", "_").replace(" ", "_")
        mapping = {
            "allowance": ChoreType.ALLOWANCE,
            "pay_per_chore": ChoreType.PAY_PER_CHORE,
            "paid": ChoreType.PAY_PER_CHORE,
            "bonus": ChoreType.PAY_PER_CHORE,
            "routine": ChoreType.ROUTINE,
            "morning_routine": ChoreType.ROUTINE,
            "evening_routine": ChoreType.ROUTINE,
            "bedtime_routine": ChoreType.ROUTINE,
            "weekly_routine": ChoreType.ROUTINE,
            "up_for_grabs": ChoreType.UP_FOR_GRABS,
        }
        if s in mapping:
            return mapping[s]
        valid = ", ".join(t.value for t in ChoreType)
        raise ValueError(f"Invalid chore type '{v}'. Must be one of: {valid}.")

    @field_validator("amount", mode="before")
    @classmethod
    def parse_amount(cls, v: Any) -> float:
        if v is None or v == "":
            return 0.0
        if isinstance(v, bool):
            raise ValueError("Invalid amount: boolean is not a monetary value.")
        if isinstance(v, (int, float)):
            val = float(v)
        else:
            s = str(v).replace("$", "").replace(",", "").strip()
            try:
                val = float(s)
            except ValueError as exc:
                raise ValueError(f"Invalid monetary amount '{v}'.") from exc

        if not math.isfinite(val):
            raise ValueError("Amount must be a finite number.")
        if val < 0.0:
            raise ValueError("Amount cannot be negative.")
        max_cap = get_max_chore_amount()
        if val > max_cap:
            raise ValueError(
                f"Amount ${val:.2f} exceeds safety cap (${max_cap:.2f}). "
                "Adjust GREENLIGHT_MAX_CHORE_AMOUNT if intentional."
            )
        return round(val, 2)

    @field_validator("days", mode="before")
    @classmethod
    def parse_days(cls, v: Any) -> list[str]:
        if not v:
            return []
        raw_items: list[str]
        if isinstance(v, list):
            raw_items = [str(item).strip().lower() for item in v if str(item).strip()]
        elif isinstance(v, str):
            raw_str = v.strip()
            if not raw_str:
                return []
            delims = [",", "|", ";", "/"]
            split_items = [raw_str.lower()]
            for d in delims:
                if d in raw_str:
                    split_items = [part.strip().lower() for part in raw_str.split(d) if part.strip()]
                    break
            raw_items = split_items
        else:
            raise ValueError(f"Invalid days value: {v}")

        normalized: list[str] = []
        for day_token in raw_items:
            if day_token not in DAY_ALIASES:
                raise ValueError(f"Unrecognized day of week '{day_token}'.")
            canonical = DAY_ALIASES[day_token].value
            if canonical not in normalized:
                normalized.append(canonical)
        return normalized

    @field_validator("due_date", mode="before")
    @classmethod
    def validate_due_date(cls, v: Any) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        if not s:
            return None
        try:
            parsed = datetime.date.fromisoformat(s)
            return parsed.isoformat()
        except ValueError as exc:
            raise ValueError(f"Invalid due_date '{v}'. Expected YYYY-MM-DD.") from exc

    @field_validator("child_id", mode="before")
    @classmethod
    def validate_child_id_field(cls, v: Any) -> str | None:
        if v is None or str(v).strip() == "":
            return None
        return validate_safe_identifier(str(v), field_name="child_id")


class ChoreRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    title: str
    description: str | None = ""
    amount: float = 0.0
    frequency: str
    chore_type: str = ChoreType.ALLOWANCE.value
    status: str = "pending"
    child_id: str
    child_name: str | None = None
    due_date: str | None = None
    days: list[str] = Field(default_factory=list)


class BatchImportResult(BaseModel):
    total: int
    succeeded: int
    failed: int
    created_chores: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    dry_run: bool = False
