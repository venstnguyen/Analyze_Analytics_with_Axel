import uuid

from pydantic import BaseModel, Field, field_validator


class MandateRequest(BaseModel):
    mandate: str = Field(min_length=10, max_length=4_000)
    conversation_id: uuid.UUID | None = None

    @field_validator("mandate")
    @classmethod
    def validate_mandate(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("mandate must contain meaningful text")
        return normalized


class MandateResponse(BaseModel):
    status: str
    message: str
    conversation_id: uuid.UUID | None = None


class AnalysisEvent(BaseModel):
    type: str
    title: str
    content: str
    tool: str | None = None
    source: str | None = None
    rows: list[dict[str, object]] = Field(default_factory=list)