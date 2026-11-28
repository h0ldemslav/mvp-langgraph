from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TaskItem(BaseModel):
    """Low-level backlog task derived from specifications."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    priority: int = Field(ge=1, description="Integer priority where 1 is highest.")
    acceptance_criteria: list[str] = Field(default_factory=list)


class FeatureSlice(BaseModel):
    """End-to-end vertical feature slice owning backend, frontend, and tests."""

    slice_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    priority: int = Field(ge=1, description="Integer priority where 1 is highest.")
    status: Literal["pending", "in_progress", "done"] = "pending"
    tasks: list[TaskItem] = Field(default_factory=list)
    allowed_paths: list[str] = Field(default_factory=list)
    api_endpoints: list[str] = Field(default_factory=list)
    human_notes: str | None = None


class BacklogPlan(BaseModel):
    """Persisted backlog container stored in backlog.json."""

    slices: list[FeatureSlice] = Field(min_length=1)
    manual_override_notes: list[dict[str, str]] = Field(default_factory=list)


class GeneratedBacklogPlan(BaseModel):
    """Structured output schema enforced when Team Lead plans 3 to 5 vertical slices."""

    slices: list[FeatureSlice] = Field(
        min_length=3,
        max_length=5,
        description="3 to 5 end-to-end vertical feature slices covering backend, frontend, and tests.",
    )


class QAReport(BaseModel):
    """Structured QA verification report returned by qa_reviewer."""

    cycle: int = Field(ge=1)
    passed: bool
    summary: str
    issues: list[str] = Field(default_factory=list)
    security_findings: list[str] = Field(default_factory=list)
    fix_instructions: list[str] = Field(default_factory=list)


class HumanDecision(BaseModel):
    """Structured HITL decision for plan or browser review interrupts."""

    action: Literal["approve", "feedback", "manual_override"]
    notes: str | None = None
