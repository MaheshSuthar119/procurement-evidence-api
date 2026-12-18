from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: StrictStr = Field(min_length=1)
    document_id: StrictStr = Field(min_length=1)
    revision: StrictInt = Field(gt=0)
    operation: Literal["upsert", "withdraw"]
    supplier: StrictStr | None = None
    visibility: Literal["operations", "finance"] | None = None
    excerpt: StrictStr | None = None

    @model_validator(mode="after")
    def validate_operation_fields(self):
        fields = (self.supplier, self.visibility, self.excerpt)
        if self.operation == "upsert":
            if any(value is None for value in fields):
                raise ValueError("upsert requires supplier, visibility and excerpt")
            if not self.supplier.strip():
                raise ValueError("supplier must not be empty")
        elif any(name in self.model_fields_set for name in ("supplier", "visibility", "excerpt")):
            raise ValueError("withdraw must omit supplier, visibility and excerpt")
        return self

class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    supplier: StrictStr = Field(min_length=1)
    question: StrictStr
