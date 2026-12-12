from __future__ import annotations

import json
from typing import Any

from config import Settings, get_qa_llm, get_settings, invoke_structured_with_usage
from models import FeatureSlice, QAReport
from state import AgentState
from tools import extract_openapi_excerpt, load_slice_files
from trace_log import trace


def _get_current_slice(state: AgentState) -> FeatureSlice:
    slice_id = state.get("current_slice_id")
    for s in state.get("backlog", []):
        if s.slice_id == slice_id:
            return s
    raise ValueError(f"Active slice '{slice_id}' not found in backlog.")


def qa_reviewer(
    state: AgentState,
    *,
    settings: Settings | None = None,
    llm: Any | None = None,
) -> dict[str, Any]:
    """Review slice implementation against acceptance criteria, OpenAPI, security, and tests."""
    cfg = settings or get_settings()
    current_slice = _get_current_slice(state)
    cycle_num = state.get("qa_cycle", 0) + 1
    trace(f"[NODE] qa_reviewer | slice={current_slice.slice_id} | cycle={cycle_num}")

    openapi_excerpt = extract_openapi_excerpt(
        cfg.specs_dir / "openAPI.yaml",
        current_slice.api_endpoints,
    )
    handoff_context = state.get("qa_handoff_context")
    if not handoff_context:
        slice_files = load_slice_files(current_slice.allowed_paths, repo_root=cfg.repo_root)
        handoff_context = (
            f"Tests passed: {state.get('tests_passed', False)}\n"
            f"Test output:\n{state.get('last_test_output') or '(none)'}\n\n"
            f"Files:\n{json.dumps(slice_files, indent=2, ensure_ascii=False)}"
        )

    qa_feedback = (state.get("qa_feedback") or "").strip()
    feedback_section = (
        f"# Active Human / Previous QA Feedback To Verify\n{qa_feedback}\n\n"
        if qa_feedback
        else ""
    )

    slice_json = json.dumps(current_slice.model_dump(mode="json"), indent=2, ensure_ascii=False)
    prompt = (
        "You are an independent QA & Application Security Reviewer.\n"
        f"Review QA cycle #{cycle_num} for the feature slice below against:\n"
        "1. Slice tasks and acceptance criteria\n"
        "2. Exact openAPI.yaml contract compliance (routes, HTTP status codes, exact JSON property names and types, ErrorCode enum values)\n"
        "3. Security best practices (server-side RBAC, auth checks, input validation, no data leaks, no SQLi/XSS)\n"
        "4. Automated test coverage and test pass status (if tests failed, `passed` MUST be False)\n"
        "5. Every item in Active Human / Previous QA Feedback (if present, verify the actual application/UI code fixes each item—do NOT pass if any feedback point was only tested or skipped)\n\n"
        "IMPORTANT REVIEW & FIX-RECOMMENDATION RULES:\n"
        "- If any automated test failed or any contract/security/feedback check failed, perform a step-by-step root-cause trace across the provided files (check imports, dependency injection, shared global/in-memory state between tests, DB persistence, and exact schema field names).\n"
        "- In `fix_instructions`, write concrete, numbered, actionable step-by-step fix instructions naming the exact file paths, functions/classes, and exact changes required so the developer can fix the root cause immediately without guessing.\n"
        "- Do NOT give vague advice like 'inspect X' or 'check Y'—explain WHY it failed and WHAT exact change fixes it.\n"
        "- Dependency manifests (`frontend/package.json`, `frontend/package-lock.json`, `backend/requirements.txt`) are read-only and the developer CANNOT run `npm install` or `pip install`. NEVER instruct the developer to modify those files or add new third-party dependencies; use only the pre-installed stack (react, react-router-dom, axios, fetch, tailwindcss, vitest, fastapi, sqlalchemy, pyjwt, pydantic, pytest, httpx).\n\n"
        f"{feedback_section}"
        f"# Active Feature Slice\n{slice_json}\n\n"
        f"# Relevant OpenAPI Excerpt\n```yaml\n{openapi_excerpt}\n```\n\n"
        f"# Team Lead Handoff Package\n{handoff_context}\n"
    )

    reviewer_llm = llm or get_qa_llm(cfg)
    report, in_tok, out_tok, calls = invoke_structured_with_usage(
        reviewer_llm, QAReport, prompt
    )
    report = report.model_copy(update={"cycle": cycle_num})
    trace(
        f"[QA VERDICT] slice={current_slice.slice_id} | cycle={cycle_num} | "
        f"passed={report.passed} | issues={len(report.issues)} | fixes={len(report.fix_instructions)} | "
        f"summary={report.summary[:160]}"
    )
    for idx, step in enumerate(report.fix_instructions, start=1):
        trace(f"  [QA FIX {idx}] {step[:220]}")

    return {
        "latest_qa_report": report,
        "total_input_tokens": state.get("total_input_tokens", 0) + in_tok,
        "total_output_tokens": state.get("total_output_tokens", 0) + out_tok,
        "total_llm_calls": state.get("total_llm_calls", 0) + calls,
    }
