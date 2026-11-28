from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from langgraph.types import Command

from config import Settings, get_settings
from graph import build_graph, create_sqlite_saver
from models import FeatureSlice, HumanDecision
from state import create_initial_state


def _metrics_file_path(runs_dir: Path, thread_id: str) -> Path:
    safe_thread = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in thread_id)
    return runs_dir / f"{safe_thread}_metrics.json"


def _load_gate_baseline(runs_dir: Path, thread_id: str) -> dict[str, Any]:
    path = _metrics_file_path(runs_dir, thread_id)
    if not path.exists():
        return {
            "total_llm_calls": 0,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "duration_minutes": 0.0,
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        baseline = data.get("last_gate_baseline")
        if isinstance(baseline, dict):
            return baseline
    except Exception:
        pass
    return {
        "total_llm_calls": 0,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "duration_minutes": 0.0,
    }


def _compute_step_delta(
    state_values: dict[str, Any],
    baseline: dict[str, Any],
) -> dict[str, Any]:
    started_at = state_values.get("run_started_at")
    elapsed_min = round((time.time() - started_at) / 60, 2) if started_at else 0.0
    return {
        "llm_calls": max(0, state_values.get("total_llm_calls", 0) - int(baseline.get("total_llm_calls", 0))),
        "input_tokens": max(0, state_values.get("total_input_tokens", 0) - int(baseline.get("total_input_tokens", 0))),
        "output_tokens": max(0, state_values.get("total_output_tokens", 0) - int(baseline.get("total_output_tokens", 0))),
        "duration_minutes": round(max(0.0, elapsed_min - float(baseline.get("duration_minutes", 0.0))), 2),
    }


def format_slice_progress(
    state_values: dict[str, Any],
    *,
    baseline: dict[str, Any] | None = None,
) -> str:
    """Format slice completion counts, human_intervention_score, and M22 token telemetry."""
    backlog: list[FeatureSlice] = state_values.get("backlog") or []
    total = len(backlog)
    done = sum(1 for s in backlog if getattr(s, "status", None) == "done")
    in_progress = [s.slice_id for s in backlog if getattr(s, "status", None) == "in_progress"]
    score = state_values.get("human_intervention_score", 0)
    calls = state_values.get("total_llm_calls", 0)
    in_tok = state_values.get("total_input_tokens", 0)
    out_tok = state_values.get("total_output_tokens", 0)
    started_at = state_values.get("run_started_at")
    elapsed_min = round((time.time() - started_at) / 60, 2) if started_at else 0.0
    active_info = f" | active={in_progress[0]}" if in_progress else ""

    summary = (
        f"Progress: {done}/{total} slices done{active_info} | "
        f"human_intervention_score={score}\n"
        f"M22 Cumulative -> calls={calls}, tokens_in={in_tok}, tokens_out={out_tok}, elapsed_min={elapsed_min}"
    )
    if baseline is not None:
        delta = _compute_step_delta(state_values, baseline)
        summary += (
            f"\nM22 Step Delta -> calls={delta['llm_calls']}, "
            f"tokens_in={delta['input_tokens']}, tokens_out={delta['output_tokens']}, "
            f"elapsed_min={delta['duration_minutes']}"
        )
    return summary


def save_run_metrics(
    runs_dir: Path,
    thread_id: str,
    state_values: dict[str, Any],
    *,
    advance_baseline: bool = False,
) -> Path:
    """Persist cumulative and per-step delta M22 telemetry under orchestrator/runs/."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    backlog: list[FeatureSlice] = state_values.get("backlog") or []
    started_at = state_values.get("run_started_at")
    elapsed_seconds = round(time.time() - started_at, 2) if started_at else 0.0
    elapsed_minutes = round(elapsed_seconds / 60, 2)

    current_totals = {
        "total_llm_calls": state_values.get("total_llm_calls", 0),
        "total_input_tokens": state_values.get("total_input_tokens", 0),
        "total_output_tokens": state_values.get("total_output_tokens", 0),
        "duration_minutes": elapsed_minutes,
    }
    previous_baseline = _load_gate_baseline(runs_dir, thread_id)
    step_delta = _compute_step_delta(state_values, previous_baseline)
    next_baseline = current_totals if advance_baseline else previous_baseline

    payload = {
        "thread_id": thread_id,
        "timestamp": datetime.now().isoformat(),
        "duration_seconds": elapsed_seconds,
        "duration_minutes": elapsed_minutes,
        "total_llm_calls": current_totals["total_llm_calls"],
        "total_input_tokens": current_totals["total_input_tokens"],
        "total_output_tokens": current_totals["total_output_tokens"],
        "step_delta": step_delta,
        "last_gate_baseline": next_baseline,
        "human_intervention_score": state_values.get("human_intervention_score", 0),
        "slices_done": sum(1 for s in backlog if getattr(s, "status", None) == "done"),
        "slices_total": len(backlog),
        "current_slice_id": state_values.get("current_slice_id"),
    }
    out_file = _metrics_file_path(runs_dir, thread_id)
    out_file.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out_file


def display_interrupt_payload(payload: Any) -> str:
    """Render an interrupt payload cleanly for terminal review."""
    if not isinstance(payload, dict):
        text = str(payload)
        print(f"\n=== HUMAN REVIEW REQUIRED ===\n{text}")
        return "generic"

    gate = payload.get("gate", "review")
    if gate == "plan_review":
        print("\n=== HITL PLAN REVIEW (backlog.json) ===")
        print(payload.get("message", ""))
        for s in payload.get("slices", []):
            print(
                f"\n[{s.get('slice_id')}] P{s.get('priority')} {s.get('name')} "
                f"(status={s.get('status')})"
            )
            print(f"  allowed_paths: {', '.join(s.get('allowed_paths', []))}")
            print(f"  api_endpoints: {', '.join(s.get('api_endpoints', []))}")
            for t in s.get("tasks", []):
                print(f"  - {t.get('id')}: {t.get('title')} (P{t.get('priority')})")
    elif gate == "browser_review":
        print("\n=== HITL BROWSER REVIEW ===")
        print(payload.get("slice_report", ""))
        print(
            f"\nCurrent human_intervention_score: "
            f"{payload.get('human_intervention_score', 0)}"
        )
    else:
        print(f"\n=== HUMAN REVIEW ({gate}) ===")
        print(payload)
    return str(gate)


def prompt_human_decision(gate: str) -> HumanDecision:
    """Prompt the operator on stdin for approve / feedback / manual_override."""
    valid_actions = (
        ("approve", "feedback")
        if gate == "plan_review"
        else ("approve", "feedback", "manual_override")
    )
    prompt_label = "/".join(valid_actions)

    while True:
        raw_action = input(f"\nEnter decision ({prompt_label}): ").strip().lower()
        if raw_action not in valid_actions:
            print(f"Invalid action '{raw_action}'. Choose one of: {', '.join(valid_actions)}.")
            continue

        if raw_action == "feedback":
            notes = input("Enter feedback notes: ").strip()
            if not notes:
                print("Feedback notes cannot be empty.")
                continue
            return HumanDecision(action="feedback", notes=notes)

        if raw_action == "manual_override":
            notes = input("Optional manual override notes (press Enter to skip): ").strip()
            return HumanDecision(action="manual_override", notes=notes or None)

        return HumanDecision(action="approve")


def run_step_or_resume(
    graph: Any,
    config: dict[str, Any],
    *,
    prompt_fn: Callable[[str], HumanDecision] = prompt_human_decision,
    runs_dir: Path | None = None,
) -> tuple[str, Any]:
    """
    Inspect checkpoint state and perform exactly one graph execution or resume step.

    Returns (status, snapshot) where status is one of:
    - 'completed': graph has finished all slices
    - 'continued': invoked from fresh state, crashed node, or resumed interrupt
    """
    snapshot = graph.get_state(config)
    thread_id = str(config.get("configurable", {}).get("thread_id", "mvp-project"))

    if snapshot.interrupts:
        interrupt_val = snapshot.interrupts[0].value
        gate = display_interrupt_payload(interrupt_val)
        baseline = _load_gate_baseline(runs_dir, thread_id) if runs_dir else None
        print(format_slice_progress(snapshot.values, baseline=baseline))
        if runs_dir:
            save_run_metrics(runs_dir, thread_id, snapshot.values, advance_baseline=False)

        decision = prompt_fn(gate)
        if runs_dir:
            save_run_metrics(runs_dir, thread_id, snapshot.values, advance_baseline=True)

        resume_payload = (
            decision.model_dump() if isinstance(decision, HumanDecision) else decision
        )
        graph.invoke(Command(resume=resume_payload), config)
        updated = graph.get_state(config)
        new_baseline = _load_gate_baseline(runs_dir, thread_id) if runs_dir else None
        print(f"\n[HITL Gate Recorded] {format_slice_progress(updated.values, baseline=new_baseline)}")
        if runs_dir:
            save_run_metrics(runs_dir, thread_id, updated.values, advance_baseline=False)
        return "continued", updated

    if snapshot.next:
        print(
            f"\nResuming interrupted run from pending node(s): {', '.join(snapshot.next)}"
        )
        graph.invoke(None, config)
        updated = graph.get_state(config)
        if runs_dir:
            save_run_metrics(runs_dir, thread_id, updated.values, advance_baseline=False)
        return "continued", updated

    has_prior_checkpoint = snapshot.created_at is not None or bool(snapshot.values)
    if not has_prior_checkpoint:
        print("\nStarting new orchestration run from initial state...")
        graph.invoke(create_initial_state(), config)
        updated = graph.get_state(config)
        if runs_dir:
            save_run_metrics(runs_dir, thread_id, updated.values, advance_baseline=False)
        return "continued", updated

    return "completed", snapshot


def run_cli(
    thread_id: str,
    *,
    settings: Settings | None = None,
    prompt_fn: Callable[[str], HumanDecision] = prompt_human_decision,
) -> int:
    """Run or resume the orchestrator CLI loop until completion or interruption."""
    cfg = settings or get_settings()
    saver = create_sqlite_saver(cfg.checkpoint_db_path)
    graph = build_graph(checkpointer=saver, settings=cfg)
    config: dict[str, Any] = {
        "configurable": {"thread_id": thread_id},
        "max_concurrency": 1,
    }

    while True:
        status, snapshot = run_step_or_resume(
            graph,
            config,
            prompt_fn=prompt_fn,
            runs_dir=cfg.runs_dir,
        )
        if status == "completed":
            metrics_path = save_run_metrics(cfg.runs_dir, thread_id, snapshot.values)
            baseline = _load_gate_baseline(cfg.runs_dir, thread_id)
            print("\n=== ALL FEATURE SLICES COMPLETED ===")
            print(format_slice_progress(snapshot.values, baseline=baseline))
            print(f"M22 metrics saved to: {metrics_path}")
            return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run or resume the hierarchical LangGraph vertical-slice orchestrator."
    )
    parser.add_argument(
        "--thread-id",
        default="mvp-project",
        help="Persistent checkpoint thread ID in checkpoints.db (default: mvp-project).",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    try:
        sys.exit(run_cli(args.thread_id))
    except KeyboardInterrupt:
        print("\nPaused by user. Re-run with the same --thread-id to resume.")
        sys.exit(130)
