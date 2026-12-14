import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

DatasetName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class DatasetSummary(BaseModel):
    available: int  # conversations that pass the filters and label policy
    bad_excluded: int  # conversations left out because a turn was graded bad
    conversations: int  # picked for this dataset
    train: int
    test: int
    good: int
    ungraded: int
    train_tokens: int  # estimated from the teacher's token counts
    max_seq: int
    p95_seq: int
    avg_turns: float


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    since: datetime | None
    until: datetime | None
    include_ungraded: bool
    size: int
    test_fraction: float
    summary: DatasetSummary
    created_at: datetime


class DatasetListResponse(BaseModel):
    datasets: list[DatasetOut]


class DatasetSpec(BaseModel):
    since: datetime | None = None
    until: datetime | None = None
    include_ungraded: bool = False
    size: int | None = Field(default=None, ge=1)  # None = every matching conversation
    test_fraction: float = Field(default=0.1, ge=0.05, le=0.5)

    @model_validator(mode="after")
    def check_range(self):
        if self.since and self.until and self.since >= self.until:
            raise ValueError("since must be earlier than until")
        return self


class CreateDatasetRequest(DatasetSpec):
    name: DatasetName
