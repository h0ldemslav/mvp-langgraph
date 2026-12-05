from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from langgraph.graph import END
from langgraph.types import Command

from config import Settings, get_settings, get_team_lead_llm, invoke_structured_with_usage
from models import BacklogPlan, FeatureSlice, GeneratedBacklogPlan, QAReport
from state import AgentState
from tools import load_slice_files, sanitize_allowed_paths
from trace_log import trace


def load_backlog(backlog_path: Path) -> BacklogPlan | None:
    """Load and validate backlog.json if it exists and is valid; otherwise return None."""
    if not backlog_path.exists() or not backlog_path.is_file():
        return None
    try:
        raw = json.loads(backlog_path.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return BacklogPlan(slices=[FeatureSlice.model_validate(item) for item in raw])
        if isinstance(raw, dict):
            return BacklogPlan.model_validate(raw)
        return None
    except Exception:
        return None


def save_backlog(backlog_path: Path, plan: BacklogPlan) -> None:
    """Persist BacklogPlan deterministically to backlog.json."""
    backlog_path.parent.mkdir(parents=True, exist_ok=True)
    backlog_path.write_text(
        json.dumps(plan.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def sync_slices_to_backlog(
    backlog_path: Path,
    slices: list[FeatureSlice],
    *,
    override_note: dict[str, str] | None = None,
) -> None:
    """Update slices in backlog.json while preserving existing manual_override_notes."""
    existing = load_backlog(backlog_path)
    notes = list(existing.manual_override_notes) if existing else []
    if override_note:
        notes.append(override_note)
    save_backlog(backlog_path, BacklogPlan(slices=slices, manual_override_notes=notes))


def _read_spec_texts(specs_dir: Path) -> tuple[str, str, str]:
    initial_prompt_path = specs_dir / "initial-prompt.md"
    user_stories_path = specs_dir / "user-stories.md"
    openapi_path = specs_dir / "openAPI.yaml"
    initial_prompt = (
        initial_prompt_path.read_text(encoding="utf-8")
        if initial_prompt_path.exists()
        else ""
    )
    user_stories = (
        user_stories_path.read_text(encoding="utf-8")
        if user_stories_path.exists()
        else "user-stories.md not found."
    )
    openapi_text = (
        openapi_path.read_text(encoding="utf-8")
        if openapi_path.exists()
        else "openAPI.yaml not found."
    )
    return initial_prompt, user_stories, openapi_text


def _build_plan_prompt(
    initial_prompt: str,
    user_stories: str,
    openapi_text: str,
    *,
    existing_slices: list[FeatureSlice] | None = None,
    plan_feedback: str | None = None,
) -> str:
    revision_block = ""
    if plan_feedback:
        existing_json = json.dumps(
            [s.model_dump(mode="json") for s in (existing_slices or [])],
            indent=2,
            ensure_ascii=False,
        )
        revision_block = (
            "\n\n# HUMAN REVISION FEEDBACK\n"
            f"{plan_feedback}\n\n"
            "# CURRENT BACKLOG TO REVISE\n"
            f"{existing_json}\n"
        )

    initial_section = f"# initial-prompt.md\n{initial_prompt}\n\n" if initial_prompt else ""

    return (
        "You are the Team Lead orchestrating an end-to-end vertical-slice MVP prototype.\n"
        "Analyze the project brief, user-stories.md, and openAPI.yaml below and decompose them into:\n"
        "1. Low-level prioritized TaskItems (priority 1 = highest) with concrete acceptance_criteria.\n"
        "2. 3 to 5 end-to-end vertical FeatureSlices (priority 1 = highest). Each slice MUST cover\n"
        "   backend, frontend, and automated tests for a cohesive vertical capability.\n"
        "3. Explicit `allowed_paths` per slice matching the project structure so workers can only\n"
        "   write inside their slice.\n"
        "4. Explicit `api_endpoints` per slice matching paths from openAPI.yaml.\n"
        "Set every slice status to 'pending'.\n"
        f"{revision_block}\n"
        f"{initial_section}"
        "# user-stories.md\n"
        f"{user_stories}\n\n"
        "# openAPI.yaml\n"
        f"{openapi_text}\n"
    )


def team_lead_plan(
    state: AgentState,
    *,
    settings: Settings | None = None,
    llm: Any | None = None,
) -> dict[str, Any]:
    """Load existing backlog.json or generate/revise 3-5 vertical slices via Team Lead LLM."""
    cfg = settings or get_settings()
    plan_feedback = state.get("plan_feedback")

    if not plan_feedback:
        existing = load_backlog(cfg.backlog_path)
        if existing is not None:
            return {
                "backlog": existing.slices,
                "current_slice_id": None,
                "plan_feedback": None,
            }

    initial_prompt, user_stories, openapi_text = _read_spec_texts(cfg.specs_dir)
    prompt = _build_plan_prompt(
        initial_prompt,
        user_stories,
        openapi_text,
        existing_slices=state.get("backlog") or None,
        plan_feedback=plan_feedback,
    )

    planner_llm = llm or get_team_lead_llm(cfg)
    generated, in_tok, out_tok, calls = invoke_structured_with_usage(
        planner_llm, GeneratedBacklogPlan, prompt
    )

    slices = [
        s.model_copy(
            update={
                "status": "pending",
                "allowed_paths": sanitize_allowed_paths(s.allowed_paths, repo_root=cfg.repo_root),
            }
        )
        for s in generated.slices
    ]
    sync_slices_to_backlog(cfg.backlog_path, slices)
    return {
        "backlog": slices,
        "current_slice_id": None,
        "plan_feedback": None,
        "total_input_tokens": state.get("total_input_tokens", 0) + in_tok,
        "total_output_tokens": state.get("total_output_tokens", 0) + out_tok,
        "total_llm_calls": state.get("total_llm_calls", 0) + calls,
    }


def team_lead_dispatch(
    state: AgentState,
    *,
    settings: Settings | None = None,
) -> Command:
    """Deterministic router (0 LLM calls): re-dispatch in-progress feedback or next pending slice."""
    cfg = settings or get_settings()
    backlog = list(state.get("backlog", []))

    in_progress = [s for s in backlog if s.status == "in_progress"]
    if in_progress:
        active_slice = in_progress[0]
        trace(f"[NODE] team_lead_dispatch -> {active_slice.slice_id} (resume/feedback)")
        return Command(
            goto="fullstack_worker",
            update={
                "current_slice_id": active_slice.slice_id,
                "test_fix_attempts": 0,
                "qa_cycle": 0,
                "last_test_output": None,
                "tests_passed": False,
                "qa_history": [],
                "qa_feedback": state.get("qa_feedback"),
                "slice_report": None,
                "qa_handoff_context": None,
                "latest_qa_report": None,
            },
        )

    pending = [s for s in backlog if s.status == "pending"]

    if not pending:
        trace("[NODE] team_lead_dispatch -> END (no pending slices left)")
        return Command(
            goto=END,
            update={
                "current_slice_id": None,
                "qa_feedback": None,
                "latest_qa_report": None,
            },
        )

    next_slice = sorted(pending, key=lambda s: s.priority)[0]
    trace(f"[NODE] team_lead_dispatch -> {next_slice.slice_id} (priority={next_slice.priority})")
    updated_backlog = [
        s.model_copy(update={"status": "in_progress"}) if s.slice_id == next_slice.slice_id else s
        for s in backlog
    ]
    sync_slices_to_backlog(cfg.backlog_path, updated_backlog)

    return Command(
        goto="fullstack_worker",
        update={
            "backlog": updated_backlog,
            "current_slice_id": next_slice.slice_id,
            "test_fix_attempts": 0,
            "qa_cycle": 0,
            "last_test_output": None,
            "tests_passed": False,
            "qa_history": [],
            "qa_feedback": None,
            "slice_report": None,
            "qa_handoff_context": None,
            "latest_qa_report": None,
        },
    )


def _get_current_slice(state: AgentState) -> FeatureSlice:
    slice_id = state.get("current_slice_id")
    for s in state.get("backlog", []):
        if s.slice_id == slice_id:
            return s
    raise ValueError(f"Active slice '{slice_id}' not found in backlog.")


def _collect_git_diff(repo_root: Path, allowed_paths: list[str]) -> str:
    safe_paths = sanitize_allowed_paths(allowed_paths, repo_root=repo_root)
    if not (repo_root / ".git").exists() or not safe_paths:
        return ""
    try:
        result = subprocess.run(
            ["git", "diff", "--", *safe_paths],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        return result.stdout.strip()[:8000]
    except Exception:
        return ""


def team_lead_handoff_to_qa(
    state: AgentState,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Deterministic handoff (0 LLM calls): package slice files, diff, and test output for QA."""
    cfg = settings or get_settings()
    current_slice = _get_current_slice(state)
    slice_files = load_slice_files(current_slice.allowed_paths, repo_root=cfg.repo_root)
    trace(
        f"[NODE] team_lead_handoff_to_qa | slice={current_slice.slice_id} | "
        f"files={len(slice_files)} | tests_passed={state.get('tests_passed', False)}"
    )
    git_diff = _collect_git_diff(cfg.repo_root, current_slice.allowed_paths)

    parts = [
        f"## Slice: {current_slice.slice_id} - {current_slice.name}",
        f"Allowed paths: {', '.join(current_slice.allowed_paths)}",
        f"Tests passed: {state.get('tests_passed', False)} (fix attempts: {state.get('test_fix_attempts', 0)})",
        "### Test Runner Output",
        state.get("last_test_output") or "(no test output)",
        "### Files Within allowed_paths",
    ]
    if slice_files:
        for path_str, content in slice_files.items():
            parts.append(f"#### {path_str}\n```\n{content}\n```")
    else:
        parts.append("(no files created inside allowed_paths yet)")

    if git_diff:
        parts.append(f"### Git Diff\n```diff\n{git_diff}\n```")

    return {"qa_handoff_context": "\n\n".join(parts)}


def team_lead_route_qa(
    state: AgentState,
    *,
    settings: Settings | None = None,
) -> Command:
    """Deterministic router (0 LLM calls): append QAReport and route back or to report."""
    cfg = settings or get_settings()
    report = state.get("latest_qa_report")
    if report is None:
        raise ValueError("team_lead_route_qa expected latest_qa_report in state.")

    qa_history: list[QAReport] = [*state.get("qa_history", []), report]
    qa_cycle = state.get("qa_cycle", 0)

    if not report.passed and qa_cycle < cfg.max_qa_cycles:
        trace(f"[NODE] team_lead_route_qa -> fullstack_worker (qa_cycle={qa_cycle + 1}/{cfg.max_qa_cycles})")
        instructions = "\n".join(f"- {item}" for item in report.fix_instructions)
        if not instructions:
            instructions = "\n".join(f"- {item}" for item in report.issues) or report.summary
        return Command(
            goto="fullstack_worker",
            update={
                "qa_history": qa_history,
                "qa_cycle": qa_cycle + 1,
                "qa_feedback": instructions,
                "test_fix_attempts": 0,
                "latest_qa_report": None,
            },
        )

    trace(f"[NODE] team_lead_route_qa -> team_lead_report (passed={report.passed}, qa_cycle={qa_cycle})")
    return Command(
        goto="team_lead_report",
        update={
            "qa_history": qa_history,
            "qa_feedback": None,
            "latest_qa_report": None,
        },
    )


def team_lead_report(
    state: AgentState,
    *,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Compile structured slice report summarizing implementation, test results, and QA history."""
    cfg = settings or get_settings()
    current_slice = _get_current_slice(state)
    slice_files = load_slice_files(current_slice.allowed_paths, repo_root=cfg.repo_root, max_chars=8000)

    lines: list[str] = [
        f"# Slice Report: {current_slice.name} (`{current_slice.slice_id}`)",
        f"- Priority: {current_slice.priority}",
        f"- Allowed Paths: {', '.join(current_slice.allowed_paths) or 'none'}",
        f"- API Endpoints: {', '.join(current_slice.api_endpoints) or 'none'}",
        "",
        "## Tasks & Acceptance Criteria",
    ]
    for task in current_slice.tasks:
        lines.append(f"- **{task.id}: {task.title}** (P{task.priority}): {task.description}")
        for ac in task.acceptance_criteria:
            lines.append(f"  - AK: {ac}")

    lines.extend(["", "## Changed / Present Files"])
    if slice_files:
        for path_str in sorted(slice_files):
            lines.append(f"- `{path_str}`")
    else:
        lines.append("- (no files found in allowed_paths)")

    test_status = "PASSED" if state.get("tests_passed") else "FAILED"
    lines.extend(
        [
            "",
            "## Automated Test Results",
            f"- Status: **{test_status}**",
            f"- Test Fix Attempts: {state.get('test_fix_attempts', 0)}",
            "```",
            (state.get("last_test_output") or "(no output)")[:2000],
            "```",
            "",
            "## QA Cycle History",
        ]
    )

    qa_history = state.get("qa_history", [])
    if not qa_history:
        lines.append("- No QA cycles recorded.")
    else:
        for report in qa_history:
            verdict = "PASSED" if report.passed else "FAILED"
            lines.append(f"### Cycle {report.cycle}: {verdict}")
            lines.append(f"- Summary: {report.summary}")
            if report.issues:
                lines.append("- Issues:")
                lines.extend(f"  - {item}" for item in report.issues)
            if report.security_findings:
                lines.append("- Security Findings:")
                lines.extend(f"  - {item}" for item in report.security_findings)
            if report.fix_instructions:
                lines.append("- Fix Instructions:")
                lines.extend(f"  - {item}" for item in report.fix_instructions)

    return {"slice_report": "\n".join(lines)}
