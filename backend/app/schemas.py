from pydantic import BaseModel, Field, field_validator


class MandateRequest(BaseModel):
    mandate: str = Field(min_length=10, max_length=4_000)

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