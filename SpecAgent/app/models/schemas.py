from datetime import datetime
from pydantic import BaseModel, Field


class StoryRequest(BaseModel):
    us_id: str = Field(..., description="Azure DevOps User Story ID")
    project_name: str | None = Field(default=None, description="Azure DevOps project name")
    acceptance_criteria: str | list[str] | None = Field(
        default=None,
        description="Optional acceptance criteria text or list for direct spec generation without ADO fetch",
    )
    title: str | None = Field(default=None, description="Optional title when using direct acceptance criteria input")
    description: str | None = Field(
        default=None,
        description="Optional description when using direct acceptance criteria input",
    )


class SpecFromOutputRequest(BaseModel):
    output_text: str = Field(..., description="Full text from UI output panel")
    requirement_prompt: str = Field(..., description="Prompt that drives which markdown files to generate")
    us_id: str | None = Field(default=None, description="Optional work item id override")
    title: str | None = Field(default=None, description="Optional title override")
    description: str | None = Field(default=None, description="Optional description override")


class AcceptanceCriterion(BaseModel):
    number: int
    text: str


class ParsedStory(BaseModel):
    us_id: str
    title: str
    description: str
    acceptance_criteria: list[AcceptanceCriterion]


class ProjectScan(BaseModel):
    project_root: str
    file_paths: list[str]
    components: list[str]
    css_tokens: list[str]
    routes: list[str]
    tech_stack: dict
    coding_conventions: dict


class ImplementationTarget(BaseModel):
    file: str
    action: str
    reason: str


class BuildError(BaseModel):
    file: str
    line: int
    error_code: str
    message: str


class TimestampedUpdate(BaseModel):
    timestamp: datetime
    message: str
