from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class UserRegister(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    display_name: str = Field(default="Learner", min_length=1, max_length=80)
    native_language: str = Field(default="", max_length=60)
    english_level: str = Field(default="A1", max_length=10)
    learning_goal: str = Field(default="", max_length=500)
    study_frequency: str = Field(default="", max_length=120)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if "@" not in value or value.startswith("@") or value.endswith("@"):
            raise ValueError("Enter a valid email address")
        return value

    @field_validator("display_name", "native_language", "english_level", "learning_goal", "study_frequency")
    @classmethod
    def strip_profile_text(cls, value: str) -> str:
        return value.strip()


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ProfilePatch(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    native_language: str | None = Field(default=None, max_length=60)
    english_level: str | None = Field(default=None, max_length=10)
    learning_goal: str | None = Field(default=None, max_length=500)
    study_frequency: str | None = Field(default=None, max_length=120)

    @field_validator("display_name", "native_language", "english_level", "learning_goal", "study_frequency")
    @classmethod
    def strip_optional_profile_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class InterestInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    priority: int = Field(default=1, ge=1, le=5)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Interest name cannot be empty")
        return value


class InterestsReplace(BaseModel):
    items: list[InterestInput] = Field(default_factory=list, max_length=100)


class ObservationInput(BaseModel):
    item_type: Literal["word", "topic", "grammar", "phrase"]
    key: str = Field(min_length=1, max_length=200)
    display: str = Field(min_length=1, max_length=300)
    is_correct: bool

    @field_validator("key", "display")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty")
        return value


class AttemptCreate(BaseModel):
    activity_type: str = Field(min_length=1, max_length=60)
    score: float | None = Field(default=None, ge=0)
    max_score: float | None = Field(default=None, gt=0)
    duration_seconds: int = Field(default=0, ge=0)
    observations: list[ObservationInput] = Field(default_factory=list, max_length=500)

    @field_validator("activity_type")
    @classmethod
    def strip_activity_type(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Activity type cannot be empty")
        return value
    
    @model_validator(mode="after")
    def score_does_not_exceed_max(self):
        if self.score is not None and self.max_score is not None and self.score > self.max_score:
            raise ValueError("score cannot be greater than max_score")
        return self


class GoalPatch(BaseModel):
    status: Literal["learning", "needs_review", "mastered"] | None = None
    priority: int | None = Field(default=None, ge=1, le=5)
    next_review_at: datetime | None = None
    display: str | None = Field(default=None, min_length=1, max_length=300)
