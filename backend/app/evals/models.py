import uuid
from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

JudgeInputType = Literal["output", "input_output"]
Trigger = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]

class CreateTriggerRequest(BaseModel):
    judge_input: JudgeInputType = "input_output"
    triggers: list[Trigger] = Field(min_length=1, max_length=15)

class TriggerSetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    version: int
    judge_input: JudgeInputType
    triggers: list[str]
    created_at: datetime

class TriggerSetResponse(BaseModel):
    trigger_set: TriggerSetOut | None

class RuleStat(BaseModel):
    trigger: str
    fired: int


class EvalStats(BaseModel):
    graded: int  # every graded trace, any rules version
    good: int
    bad: int
    waiting: int  # gradable traces the scheduler hasn't graded yet
    rules_version: int | None
    rules_graded: int  # traces graded with the current rules; `rules` counts are out of this
    rules: list[RuleStat]
    grade_requested: bool = False  # "grade now" clicked; the scheduler picks it up within a minute


class ProjectEvalSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    rules_version: int | None
    rules_count: int
    graded: int
    bad: int


class EvalOverview(BaseModel):
    projects: list[ProjectEvalSummary]
