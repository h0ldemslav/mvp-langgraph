from __future__ import annotations

import sqlite3
from functools import partial
from pathlib import Path
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph

from config import LLM_RETRY_POLICY, Settings, get_settings
from nodes.fullstack import fullstack_worker, local_test_runner
from nodes.hitl import hitl_browser_review, hitl_plan_review
from nodes.qa import qa_reviewer
from nodes.team_lead import (
    team_lead_dispatch,
    team_lead_handoff_to_qa,
    team_lead_plan,
    team_lead_report,
    team_lead_route_qa,
)
from state import AgentState

ALLOWED_MSGPACK_MODELS: list[tuple[str, str]] = [
    ("models", "TaskItem"),
    ("models", "FeatureSlice"),
    ("models", "BacklogPlan"),
    ("models", "GeneratedBacklogPlan"),
    ("models", "QAReport"),
    ("models", "HumanDecision"),
]


def create_sqlite_saver(db_path: Path | str) -> SqliteSaver:
    """Create and initialize a SqliteSaver persisted to db_path."""
    path_str = str(db_path)
    if path_str != ":memory:":
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_str, check_same_thread=False)
    serde = JsonPlusSerializer(allowed_msgpack_modules=ALLOWED_MSGPACK_MODELS)
    saver = SqliteSaver(conn, serde=serde)
    saver.setup()
    return saver


def build_graph(
    *,
    checkpointer: Any | None = None,
    settings: Settings | None = None,
    team_lead_llm: Any | None = None,
    worker_llm: Any | None = None,
    qa_llm: Any | None = None,
):
    """Build and compile the hierarchical Orchestrator-Workers StateGraph."""
    cfg = settings or get_settings()
    if checkpointer is None:
        checkpointer = create_sqlite_saver(cfg.checkpoint_db_path)

    builder = StateGraph(AgentState)

    builder.add_node(
        "team_lead_plan",
        partial(team_lead_plan, settings=cfg, llm=team_lead_llm),
        retry_policy=LLM_RETRY_POLICY,
    )
    builder.add_node(
        "hitl_plan_review",
        hitl_plan_review,
        destinations=("team_lead_plan", "team_lead_dispatch"),
    )
    builder.add_node(
        "team_lead_dispatch",
        partial(team_lead_dispatch, settings=cfg),
        destinations=("fullstack_worker", END),
    )
    builder.add_node(
        "fullstack_worker",
        partial(fullstack_worker, settings=cfg, llm=worker_llm),
        retry_policy=LLM_RETRY_POLICY,
    )
    builder.add_node(
        "local_test_runner",
        partial(local_test_runner, settings=cfg),
        destinations=("fullstack_worker", "team_lead_handoff_to_qa"),
    )
    builder.add_node(
        "team_lead_handoff_to_qa",
        partial(team_lead_handoff_to_qa, settings=cfg),
    )
    builder.add_node(
        "qa_reviewer",
        partial(qa_reviewer, settings=cfg, llm=qa_llm),
        retry_policy=LLM_RETRY_POLICY,
    )
    builder.add_node(
        "team_lead_route_qa",
        partial(team_lead_route_qa, settings=cfg),
        destinations=("fullstack_worker", "team_lead_report"),
    )
    builder.add_node(
        "team_lead_report",
        partial(team_lead_report, settings=cfg),
    )
    builder.add_node(
        "hitl_browser_review",
        partial(hitl_browser_review, settings=cfg),
        destinations=("team_lead_dispatch",),
    )

    builder.add_edge(START, "team_lead_plan")
    builder.add_edge("team_lead_plan", "hitl_plan_review")
    builder.add_edge("fullstack_worker", "local_test_runner")
    builder.add_edge("team_lead_handoff_to_qa", "qa_reviewer")
    builder.add_edge("qa_reviewer", "team_lead_route_qa")
    builder.add_edge("team_lead_report", "hitl_browser_review")

    return builder.compile(checkpointer=checkpointer)
