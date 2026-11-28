from __future__ import annotations

import time
from typing import NotRequired, TypedDict

from models import FeatureSlice, QAReport


class AgentState(TypedDict):
    """Stateful LangGraph schema for vertical-slice orchestrator execution."""

    backlog: list[FeatureSlice]
    current_slice_id: str | None
    test_fix_attempts: int
    qa_cycle: int
    last_test_output: str | None
    tests_passed: bool
    qa_history: list[QAReport]
    qa_feedback: str | None
    slice_report: str | None
    human_intervention_score: int
    plan_feedback: str | None
    qa_handoff_context: NotRequired[str | None]
    latest_qa_report: NotRequired[QAReport | None]
    total_input_tokens: NotRequired[int]
    total_output_tokens: NotRequired[int]
    total_llm_calls: NotRequired[int]
    run_started_at: NotRequired[float]


def create_initial_state() -> AgentState:
    """Return a clean initial AgentState for a new graph thread."""
    return {
        "backlog": [],
        "current_slice_id": None,
        "test_fix_attempts": 0,
        "qa_cycle": 0,
        "last_test_output": None,
        "tests_passed": False,
        "qa_history": [],
        "qa_feedback": None,
        "slice_report": None,
        "human_intervention_score": 0,
        "plan_feedback": None,
        "qa_handoff_context": None,
        "latest_qa_report": None,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "total_llm_calls": 0,
        "run_started_at": time.time(),
    }
