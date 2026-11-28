from __future__ import annotations

import json
from typing import Any

from langgraph.types import Command, interrupt

from config import Settings, get_settings
from models import HumanDecision
from nodes.team_lead import sync_slices_to_backlog
from state import AgentState


def _parse_human_decision(raw: Any) -> HumanDecision:
    if isinstance(raw, HumanDecision):
        return raw
    if isinstance(raw, dict):
        return HumanDecision.model_validate(raw)
    if isinstance(raw, bool):
        return HumanDecision(action="approve" if raw else "feedback", notes=None)
    if isinstance(raw, str):
        text = raw.strip()
        if text.startswith("{"):
            try:
                return HumanDecision.model_validate(json.loads(text))
            except Exception:
                pass
        lowered = text.lower()
        if lowered in {"approve", "approved", "ok", "yes", "y", ""}:
            return HumanDecision(action="approve")
        if lowered.startswith("manual_override"):
            notes = text[len("manual_override") :].strip(" :") or None
            return HumanDecision(action="manual_override", notes=notes)
        return HumanDecision(action="feedback", notes=text)
    return HumanDecision(action="feedback", notes=str(raw))


def hitl_plan_review(state: AgentState) -> Command:
    """Pause with interrupt() so the human can review backlog.json slices and approve or revise."""
    payload = {
        "gate": "plan_review",
        "slices": [s.model_dump(mode="json") for s in state.get("backlog", [])],
        "message": "Review the proposed vertical feature slices in backlog.json.",
    }
    raw_decision = interrupt(payload)
    decision = _parse_human_decision(raw_decision)

    if decision.action == "feedback":
        notes = (decision.notes or "").strip() or "Please revise the backlog plan."
        return Command(
            goto="team_lead_plan",
            update={"plan_feedback": notes},
        )

    return Command(
        goto="team_lead_dispatch",
        update={"plan_feedback": None},
    )


def hitl_browser_review(
    state: AgentState,
    *,
    settings: Settings | None = None,
) -> Command:
    """Pause with interrupt() for manual browser review with approve/feedback/manual_override."""
    cfg = settings or get_settings()
    current_slice_id = state.get("current_slice_id")
    payload = {
        "gate": "browser_review",
        "slice_id": current_slice_id,
        "slice_report": state.get("slice_report") or "",
        "human_intervention_score": state.get("human_intervention_score", 0),
        "message": "Test the slice in your browser and choose approve, feedback, or manual_override.",
    }
    raw_decision = interrupt(payload)
    decision = _parse_human_decision(raw_decision)

    backlog = list(state.get("backlog", []))

    if decision.action == "feedback":
        feedback_text = (decision.notes or "").strip() or "Human requested changes after browser review."
        return Command(
            goto="team_lead_dispatch",
            update={
                "qa_feedback": feedback_text,
                "qa_cycle": 0,
                "test_fix_attempts": 0,
            },
        )

    if decision.action == "manual_override":
        new_score = state.get("human_intervention_score", 0) + 1
        updated_backlog = [
            s.model_copy(update={"status": "done", "human_notes": decision.notes})
            if s.slice_id == current_slice_id
            else s
            for s in backlog
        ]
        override_note = {
            "slice_id": current_slice_id or "",
            "notes": decision.notes or "Manual override without notes.",
        }
        sync_slices_to_backlog(cfg.backlog_path, updated_backlog, override_note=override_note)
        return Command(
            goto="team_lead_dispatch",
            update={
                "backlog": updated_backlog,
                "human_intervention_score": new_score,
                "qa_feedback": None,
            },
        )

    # approve
    updated_backlog = [
        s.model_copy(update={"status": "done"}) if s.slice_id == current_slice_id else s
        for s in backlog
    ]
    sync_slices_to_backlog(cfg.backlog_path, updated_backlog)
    return Command(
        goto="team_lead_dispatch",
        update={
            "backlog": updated_backlog,
            "qa_feedback": None,
        },
    )
