from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from langgraph.types import Command

from config import Settings, get_settings, is_retryable_llm_error
from graph import build_graph, create_sqlite_saver
from models import FeatureSlice, HumanDecision
from state import create_initial_state
from trace_log import (
    TraceCallbackHandler,
    reset_active_trace_log,
    set_active_trace_log,
    trace_log_path,
)

INTERVENTION_CSV_HEADER = [
    "timestamp",
    "varianta",
    "milnik",
    "typ_udalosti",
    "pocita_se_m20",
    "pocita_se_m21",
    "popis_udalosti",
    "pouzity_prompt_nebo_akce",
    "cas_behu_min",
    "volani_llm",
    "tokeny_in",
    "tokeny_out",
    "git_commit_hash",
]


def _now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _safe_thread_id(thread_id: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in thread_id)


def _metrics_file_path(runs_dir: Path, thread_id: str) -> Path:
    return runs_dir / f"{_safe_thread_id(thread_id)}_metrics.json"


def _intervention_log_path(runs_dir: Path, thread_id: str) -> Path:
    return runs_dir / f"{_safe_thread_id(thread_id)}_intervention_log.csv"


def _current_git_hash(repo_root: Path | None = None) -> str:
    cwd = str(repo_root) if repo_root else str(Path(__file__).resolve().parent.parent)
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return ""


def _has_uncommitted_changes(repo_root: Path | None = None) -> bool | None:
    cwd = str(repo_root) if repo_root else str(Path(__file__).resolve().parent.parent)
    try:
        res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            return bool(res.stdout.strip())
    except Exception:
        pass
    return None


def append_intervention_row(
    runs_dir: Path,
    thread_id: str,
    *,
    milnik: str,
    typ_udalosti: str,
    pocita_se_m20: int = 0,
    pocita_se_m21: int = 0,
    popis_udalosti: str = "",
    pouzity_prompt_nebo_akce: str = "",
    cas_behu_min: float = 0.0,
    volani_llm: int = 0,
    tokeny_in: int = 0,
    tokeny_out: int = 0,
    git_commit_hash: str = "",
    timestamp: str | None = None,
) -> Path:
    """Append one methodology-compliant row to orchestrator/runs/<thread_id>_intervention_log.csv."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    csv_path = _intervention_log_path(runs_dir, thread_id)
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0
    ts = timestamp or _now_stamp()
    with csv_path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        if write_header:
            writer.writerow(INTERVENTION_CSV_HEADER)
        writer.writerow(
            [
                ts,
                "B-LangGraph",
                milnik,
                typ_udalosti,
                pocita_se_m20,
                pocita_se_m21,
                popis_udalosti,
                pouzity_prompt_nebo_akce,
                cas_behu_min,
                volani_llm,
                tokeny_in,
                tokeny_out,
                git_commit_hash,
            ]
        )
    return csv_path


def _has_milestone_start(runs_dir: Path, thread_id: str, milnik: str) -> bool:
    csv_path = _intervention_log_path(runs_dir, thread_id)
    if not csv_path.exists():
        return False
    try:
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if row.get("milnik") == milnik and row.get("typ_udalosti") == "MILESTONE_START":
                    return True
    except Exception:
        return False
    return False


def _load_metrics_data(runs_dir: Path, thread_id: str) -> dict[str, Any]:
    path = _metrics_file_path(runs_dir, thread_id)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _load_active_seconds(runs_dir: Path | None, thread_id: str) -> float | None:
    if runs_dir is None:
        return None
    data = _load_metrics_data(runs_dir, thread_id)
    val = data.get("active_seconds")
    return float(val) if isinstance(val, (int, float)) else 0.0


def _load_gate_baseline(runs_dir: Path, thread_id: str) -> dict[str, Any]:
    data = _load_metrics_data(runs_dir, thread_id)
    baseline = data.get("last_gate_baseline")
    if isinstance(baseline, dict):
        return baseline
    return {
        "total_llm_calls": 0,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "duration_minutes": 0.0,
    }


def _resolve_elapsed_minutes(
    state_values: dict[str, Any],
    *,
    active_seconds: float | None = None,
) -> float:
    if active_seconds is not None:
        return round(max(0.0, active_seconds) / 60, 2)
    started_at = state_values.get("run_started_at")
    return round((time.time() - started_at) / 60, 2) if started_at else 0.0


def _compute_step_delta(
    state_values: dict[str, Any],
    baseline: dict[str, Any],
    *,
    active_seconds: float | None = None,
) -> dict[str, Any]:
    elapsed_min = _resolve_elapsed_minutes(state_values, active_seconds=active_seconds)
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
    active_seconds: float | None = None,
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
    elapsed_min = _resolve_elapsed_minutes(state_values, active_seconds=active_seconds)
    active_info = f" | active={in_progress[0]}" if in_progress else ""

    summary = (
        f"Progress: {done}/{total} slices done{active_info} | "
        f"human_intervention_score={score}\n"
        f"M22 Cumulative -> calls={calls}, tokens_in={in_tok}, tokens_out={out_tok}, active_min={elapsed_min}"
    )
    if baseline is not None:
        delta = _compute_step_delta(state_values, baseline, active_seconds=active_seconds)
        summary += (
            f"\nM22 Step Delta -> calls={delta['llm_calls']}, "
            f"tokens_in={delta['input_tokens']}, tokens_out={delta['output_tokens']}, "
            f"active_min={delta['duration_minutes']}"
        )
    return summary


def save_run_metrics(
    runs_dir: Path,
    thread_id: str,
    state_values: dict[str, Any],
    *,
    advance_baseline: bool = False,
    add_active_seconds: float = 0.0,
) -> Path:
    """Persist cumulative and per-step delta M22 active-time telemetry under orchestrator/runs/."""
    runs_dir.mkdir(parents=True, exist_ok=True)
    backlog: list[FeatureSlice] = state_values.get("backlog") or []
    existing_data = _load_metrics_data(runs_dir, thread_id)
    prev_active = existing_data.get("active_seconds")
    base_active = float(prev_active) if isinstance(prev_active, (int, float)) else 0.0
    total_active_seconds = round(base_active + max(0.0, add_active_seconds), 2)
    active_minutes = round(total_active_seconds / 60, 2)

    started_at = state_values.get("run_started_at")
    wall_clock_minutes = round((time.time() - started_at) / 60, 2) if started_at else 0.0

    current_totals = {
        "total_llm_calls": state_values.get("total_llm_calls", 0),
        "total_input_tokens": state_values.get("total_input_tokens", 0),
        "total_output_tokens": state_values.get("total_output_tokens", 0),
        "duration_minutes": active_minutes,
    }
    previous_baseline = _load_gate_baseline(runs_dir, thread_id)
    step_delta = _compute_step_delta(
        state_values,
        previous_baseline,
        active_seconds=total_active_seconds,
    )
    next_baseline = current_totals if advance_baseline else previous_baseline

    payload = {
        "thread_id": thread_id,
        "timestamp": datetime.now().isoformat(),
        "active_seconds": total_active_seconds,
        "duration_seconds": total_active_seconds,
        "duration_minutes": active_minutes,
        "wall_clock_minutes": wall_clock_minutes,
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


def _paste_window(tk) -> str:
    """Open a small window where the user pastes feedback and clicks Submit."""
    result = {"text": ""}
    root = tk.Tk()
    root.title("Paste feedback")
    root.lift()
    box = tk.Text(root, width=100, height=30, wrap="word")
    box.pack(padx=10, pady=10)

    def submit() -> None:
        result["text"] = box.get("1.0", "end-1c").strip()
        root.destroy()

    tk.Button(root, text="Submit", command=submit).pack(pady=(0, 10))
    root.mainloop()
    return result["text"]


def _read_multiline_input(prompt_text: str) -> str:
    """Get feedback from a paste window, then feedback.txt, then the terminal."""
    print(prompt_text)

    # 1. Paste window, if this Python has Tk and a display is available.
    try:
        import tkinter as tk
    except ImportError:
        tk = None
    if tk is not None:
        try:
            text = _paste_window(tk)
            if text:
                return text
        except tk.TclError:
            pass  # no display (e.g. SSH) or Tk is broken; fall through

    # 2. feedback.txt next to cli.py.
    feedback_file = Path(__file__).resolve().parent / "feedback.txt"
    if feedback_file.is_file():
        text = feedback_file.read_text(encoding="utf-8").strip()
        if text:
            print(f"Read {len(text)} characters from {feedback_file.name}")
            return text

    # 3. Terminal paste as a last resort (short text only).
    print("Paste the notes, then type END on its own line:")
    lines: list[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "END":
            break
        lines.append(line)
    return "\n".join(lines).strip()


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
            notes = _read_multiline_input(
                "Enter feedback notes (multiline paste OK; finish with a line containing only 'END' or Ctrl+D):"
            )
            if not notes:
                print("Feedback notes cannot be empty.")
                continue
            return HumanDecision(action="feedback", notes=notes)

        if raw_action == "manual_override":
            notes = _read_multiline_input(
                "Optional manual override notes (multiline OK; type 'END' on a new line or Ctrl+D to finish/skip):"
            )
            return HumanDecision(action="manual_override", notes=notes or None)

        return HumanDecision(action="approve")


def _invoke_timed(
    graph: Any,
    payload: Any,
    config: dict[str, Any],
    *,
    runs_dir: Path | None,
    thread_id: str,
    fallback_state: dict[str, Any] | None = None,
    start_stamp: str | None = None,
    record_next_slice_start: bool = False,
) -> Any:
    """Invoke graph while measuring only active execution time (excluding HITL/quota pauses)."""
    t0 = time.monotonic()
    started_ts = start_stamp or _now_stamp()
    log_path = trace_log_path(runs_dir, thread_id) if runs_dir else None
    handler = TraceCallbackHandler(log_path=log_path)
    trace_tokens = set_active_trace_log(log_path, handler)
    invoke_callbacks = list(config.get("callbacks") or [])
    if not any(isinstance(cb, TraceCallbackHandler) for cb in invoke_callbacks):
        invoke_callbacks.append(handler)
    invoke_config = {**config, "callbacks": invoke_callbacks}
    try:
        graph.invoke(payload, invoke_config)
    except BaseException as exc:
        step_elapsed = max(0.0, time.monotonic() - t0)
        if runs_dir:
            try:
                snap = graph.get_state(config)
                values = snap.values if snap and snap.values else (fallback_state or {})
            except Exception:
                values = fallback_state or {}
            save_run_metrics(
                runs_dir,
                thread_id,
                values,
                advance_baseline=False,
                add_active_seconds=step_elapsed,
            )
            if is_retryable_llm_error(exc):
                milnik = str(values.get("current_slice_id") or "PLAN")
                if record_next_slice_start and not _has_milestone_start(runs_dir, thread_id, milnik):
                    append_intervention_row(
                        runs_dir,
                        thread_id,
                        milnik=milnik,
                        typ_udalosti="MILESTONE_START",
                        popis_udalosti=f"Started {milnik}",
                        timestamp=started_ts,
                    )
                pause_ts = _now_stamp()
                append_intervention_row(
                    runs_dir,
                    thread_id,
                    milnik=milnik,
                    typ_udalosti="RATE_LIMIT_PAUSE",
                    popis_udalosti=f"Paused after {round(step_elapsed / 60, 2)} active min ({type(exc).__name__})",
                    cas_behu_min=0.0,
                    timestamp=pause_ts,
                )
                print(f"[{pause_ts}] RATE_LIMIT_PAUSE logged for {milnik} -> {_intervention_log_path(runs_dir, thread_id)}")
        raise
    finally:
        reset_active_trace_log(trace_tokens)

    step_elapsed = max(0.0, time.monotonic() - t0)
    updated = graph.get_state(config)
    if runs_dir:
        save_run_metrics(
            runs_dir,
            thread_id,
            updated.values,
            advance_baseline=False,
            add_active_seconds=step_elapsed,
        )
        if record_next_slice_start:
            next_milnik = updated.values.get("current_slice_id")
            if next_milnik and not _has_milestone_start(runs_dir, thread_id, str(next_milnik)):
                append_intervention_row(
                    runs_dir,
                    thread_id,
                    milnik=str(next_milnik),
                    typ_udalosti="MILESTONE_START",
                    popis_udalosti=f"Started {next_milnik}",
                    timestamp=started_ts,
                )
    return updated


def _gate_milnik(gate: str, state_values: dict[str, Any]) -> str:
    if gate == "plan_review":
        return "PLAN"
    return str(state_values.get("current_slice_id") or "SLICE")


def _decision_to_log_fields(
    decision: HumanDecision,
    milnik: str,
) -> tuple[str, int, int, str, str]:
    action = decision.action
    notes = (decision.notes or "").strip()
    if action == "feedback":
        return (
            "MILESTONE_REJECTED",
            1,
            1,
            f"Rejected {milnik} for fixes",
            f"feedback: {notes}" if notes else "feedback",
        )
    if action == "manual_override":
        return (
            "MANUAL_FIX",
            1,
            0,
            f"Manual override on {milnik}",
            f"manual_override: {notes}" if notes else "manual_override",
        )
    return ("MILESTONE_APPROVED", 0, 0, f"Approved {milnik}", "approve")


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
        milnik = _gate_milnik(gate, snapshot.values)
        gate_ts = _now_stamp()
        baseline = _load_gate_baseline(runs_dir, thread_id) if runs_dir else {
            "total_llm_calls": 0,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "duration_minutes": 0.0,
        }
        active_sec = _load_active_seconds(runs_dir, thread_id)
        print(f"\n[{gate_ts}] PAUSED AT GATE -> {gate} ({milnik})")
        print(format_slice_progress(snapshot.values, baseline=baseline, active_seconds=active_sec))
        dirty = _has_uncommitted_changes()
        dirty_note = (
            " (uncommitted changes detected in git)"
            if dirty is True
            else (" (working tree is clean)" if dirty is False else "")
        )
        print(
            f"\n[REMINDER: GIT COMMIT]{dirty_note}\n"
            f"  Verify output, then run your manual commit BEFORE entering your decision below\n"
            f"  so the new commit hash is auto-recorded in intervention_log.csv:\n"
            f'    git add -A && git commit -m "[<AGENT|HUMAN-FIX>][{milnik}] <short summary>"'
        )
        if runs_dir:
            save_run_metrics(runs_dir, thread_id, snapshot.values, advance_baseline=False)

        decision = prompt_fn(gate)
        if not isinstance(decision, HumanDecision):
            decision = HumanDecision.model_validate(decision)

        if runs_dir:
            delta = _compute_step_delta(snapshot.values, baseline, active_seconds=active_sec)
            typ_udalosti, m20, m21, popis, akce = _decision_to_log_fields(decision, milnik)
            decision_ts = _now_stamp()
            commit_hash = _current_git_hash()
            csv_path = append_intervention_row(
                runs_dir,
                thread_id,
                milnik=milnik,
                typ_udalosti=typ_udalosti,
                pocita_se_m20=m20,
                pocita_se_m21=m21,
                popis_udalosti=popis,
                pouzity_prompt_nebo_akce=akce,
                cas_behu_min=delta["duration_minutes"],
                volani_llm=delta["llm_calls"],
                tokeny_in=delta["input_tokens"],
                tokeny_out=delta["output_tokens"],
                git_commit_hash=commit_hash,
                timestamp=decision_ts,
            )
            print(
                f"[{decision_ts}] LOGGED {typ_udalosti} | milnik={milnik} | "
                f"cas_behu_min={delta['duration_minutes']} | calls={delta['llm_calls']} | "
                f"in={delta['input_tokens']} | out={delta['output_tokens']} | "
                f"commit={commit_hash or 'none'} -> {csv_path}"
            )
            save_run_metrics(runs_dir, thread_id, snapshot.values, advance_baseline=True)

        resume_payload = decision.model_dump()
        resume_ts = _now_stamp()
        is_advancing = decision.action in ("approve", "manual_override")
        print(f"[{resume_ts}] RESUMING -> {'next slice' if is_advancing else f'rework on {milnik}'}")
        updated = _invoke_timed(
            graph,
            Command(resume=resume_payload),
            config,
            runs_dir=runs_dir,
            thread_id=thread_id,
            fallback_state=snapshot.values,
            start_stamp=resume_ts,
            record_next_slice_start=is_advancing,
        )
        new_baseline = _load_gate_baseline(runs_dir, thread_id) if runs_dir else None
        new_active = _load_active_seconds(runs_dir, thread_id)
        print(
            f"\n[{_now_stamp()}] [HITL Gate Recorded] "
            f"{format_slice_progress(updated.values, baseline=new_baseline, active_seconds=new_active)}"
        )
        return "continued", updated

    if snapshot.next:
        resume_ts = _now_stamp()
        milnik = str(snapshot.values.get("current_slice_id") or "PLAN")
        print(
            f"\n[{resume_ts}] RESUMING FROM CRASH/PAUSE -> {', '.join(snapshot.next)} ({milnik})"
        )
        updated = _invoke_timed(
            graph,
            None,
            config,
            runs_dir=runs_dir,
            thread_id=thread_id,
            fallback_state=snapshot.values,
            start_stamp=resume_ts,
            record_next_slice_start=False,
        )
        return "continued", updated

    has_prior_checkpoint = snapshot.created_at is not None or bool(snapshot.values)
    if not has_prior_checkpoint:
        start_ts = _now_stamp()
        print(f"\n[{start_ts}] MILESTONE_START -> PLAN")
        if runs_dir:
            append_intervention_row(
                runs_dir,
                thread_id,
                milnik="PLAN",
                typ_udalosti="MILESTONE_START",
                popis_udalosti="Started PLAN",
                timestamp=start_ts,
            )
        updated = _invoke_timed(
            graph,
            create_initial_state(),
            config,
            runs_dir=runs_dir,
            thread_id=thread_id,
            start_stamp=start_ts,
            record_next_slice_start=False,
        )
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
            active_sec = _load_active_seconds(cfg.runs_dir, thread_id)
            print("\n=== ALL FEATURE SLICES COMPLETED ===")
            print(format_slice_progress(snapshot.values, baseline=baseline, active_seconds=active_sec))
            print(f"M22 metrics saved to: {metrics_path}")
            print(f"Intervention log saved to: {_intervention_log_path(cfg.runs_dir, thread_id)}")
            print(f"Trace log saved to: {trace_log_path(cfg.runs_dir, thread_id)}")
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
