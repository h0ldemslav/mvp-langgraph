from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from langgraph.types import Command

from config import Settings, get_settings, get_worker_llm, summarize_agent_messages_usage
from models import FeatureSlice
from state import AgentState
from tools import extract_openapi_excerpt, load_slice_files, make_worker_tools
from trace_log import TraceCallbackHandler, get_active_trace_handler, trace


def _get_current_slice(state: AgentState) -> FeatureSlice:
    slice_id = state.get("current_slice_id")
    for s in state.get("backlog", []):
        if s.slice_id == slice_id:
            return s
    raise ValueError(f"Active slice '{slice_id}' not found in backlog.")


def _build_worker_prompts(
    current_slice: FeatureSlice,
    openapi_excerpt: str,
    existing_files: dict[str, str],
    *,
    initial_prompt: str = "",
    test_error: str | None,
    qa_feedback: str | None,
) -> tuple[str, str]:
    system_prompt = (
        "You are a Full-Stack Developer implementing ONLY the single Active Feature Slice below.\n"
        "Use initial-prompt.md strictly as global tech-stack and quality standards—do NOT implement\n"
        "other slices or files outside the active slice's allowed_paths.\n"
        "You MUST implement backend code, frontend code, and automated tests strictly inside the\n"
        "slice's allowed_paths using the provided write_file tool. Never write outside allowed_paths.\n"
        "Place ALL backend pytest tests under `backend/tests/` (never `backend/app/tests/`, because "
        "`backend/pyproject.toml` sets `testpaths = ['tests']` and tests elsewhere are not executed).\n"
        "Dependency manifests (`frontend/package.json`, `frontend/package-lock.json`, `backend/requirements.txt`) "
        "are read-only and you CANNOT install new packages.\n"
        "Use ONLY already-installed packages (Frontend: react, react-dom, react-router-dom, axios, native fetch, "
        "tailwindcss, vite, vitest; Backend: fastapi, uvicorn, sqlalchemy, alembic, psycopg, pyjwt, pydantic, "
        "pydantic-settings, pytest, httpx, ruff). Never import un-installed packages.\n"
        "Make targeted edits to fix issues; preserve existing working endpoints, schemas, and components unless "
        "feedback specifically asks to change them.\n"
        "You may read shared or omitted files via read_file/list_directory.\n"
        "Never rewrite a file with identical content; once all required files are written, stop calling tools and return a concise summary.\n"
        "Follow the project brief, OpenAPI excerpt, and slice acceptance criteria exactly."
    )

    slice_spec_json = json.dumps(current_slice.model_dump(mode="json"), indent=2, ensure_ascii=False)
    files_block = "\n\n".join(
        f"### {path_str}\n```\n{content}\n```" for path_str, content in sorted(existing_files.items())
    ) or "(no existing files inside allowed_paths yet)"

    feedback_sections: list[str] = []
    if test_error:
        feedback_sections.append(f"## Latest Test Failure / Traceback\n```\n{test_error}\n```")
    if qa_feedback:
        feedback_sections.append(f"## QA / Human Feedback To Address\n{qa_feedback}")
    feedback_block = "\n\n".join(feedback_sections)

    initial_section = f"# Project Stack & Requirements (initial-prompt.md)\n{initial_prompt}\n\n" if initial_prompt else ""

    user_prompt = (
        f"{initial_section}"
        f"# Active Feature Slice\n{slice_spec_json}\n\n"
        f"# Relevant OpenAPI Contract Excerpt\n```yaml\n{openapi_excerpt}\n```\n\n"
        f"# Current Files Inside allowed_paths\n{files_block}\n"
    )
    if feedback_block:
        user_prompt += f"\n{feedback_block}\n"

    return system_prompt, user_prompt


def fullstack_worker(
    state: AgentState,
    *,
    settings: Settings | None = None,
    llm: Any | None = None,
) -> dict[str, Any]:
    """Isolated worker implementing backend, frontend, and tests only within active allowed_paths."""
    cfg = settings or get_settings()
    current_slice = _get_current_slice(state)
    trace(
        f"[NODE] fullstack_worker | slice={current_slice.slice_id} | "
        f"test_fix_attempt={state.get('test_fix_attempts', 0)} | qa_cycle={state.get('qa_cycle', 0)}"
    )
    initial_prompt_path = cfg.specs_dir / "initial-prompt.md"
    initial_prompt = (
        initial_prompt_path.read_text(encoding="utf-8").strip()
        if initial_prompt_path.exists()
        else ""
    )
    openapi_excerpt = extract_openapi_excerpt(
        cfg.specs_dir / "openAPI.yaml",
        current_slice.api_endpoints,
    )
    existing_files = load_slice_files(current_slice.allowed_paths, repo_root=cfg.repo_root)

    test_error = (
        state.get("last_test_output")
        if state.get("test_fix_attempts", 0) > 0 and not state.get("tests_passed", False)
        else None
    )
    qa_feedback = state.get("qa_feedback")

    sys_prompt, user_prompt = _build_worker_prompts(
        current_slice,
        openapi_excerpt,
        existing_files,
        initial_prompt=initial_prompt,
        test_error=test_error,
        qa_feedback=qa_feedback,
    )

    worker_llm = llm or get_worker_llm(cfg)
    tools = make_worker_tools(current_slice.allowed_paths, repo_root=cfg.repo_root)
    agent = create_agent(worker_llm, tools=tools, system_prompt=sys_prompt)
    handler = get_active_trace_handler() or TraceCallbackHandler()
    result = agent.invoke(
        {"messages": [HumanMessage(content=user_prompt)]},
        config={"recursion_limit": 80, "callbacks": [handler]},
    )
    in_tok, out_tok, calls = summarize_agent_messages_usage(result.get("messages", []))
    return {
        "total_input_tokens": state.get("total_input_tokens", 0) + in_tok,
        "total_output_tokens": state.get("total_output_tokens", 0) + out_tok,
        "total_llm_calls": state.get("total_llm_calls", 0) + calls,
    }


def _has_backend_tests(backend_dir: Path) -> bool:
    if not backend_dir.is_dir():
        return False
    return any(
        any(backend_dir.rglob(pattern))
        for pattern in ("test_*.py", "*_test.py")
    )


def _format_cmd_output(label: str, returncode: int, stdout: str, stderr: str) -> str:
    combined = f"[{label}] Exit code: {returncode}\n"
    if stdout:
        combined += f"STDOUT:\n{stdout}\n"
    if stderr:
        combined += f"STDERR:\n{stderr}\n"
    return combined


def _truncate_tail(text: str, max_chars: int = 6000) -> str:
    if len(text) <= max_chars:
        return text
    return "... [truncated]\n" + text[-max_chars:]


def local_test_runner(
    state: AgentState,
    *,
    settings: Settings | None = None,
) -> Command:
    """Deterministic node (0 LLM calls): execute local test suite and route based on attempts."""
    cfg = settings or get_settings()
    trace(f"[NODE] local_test_runner | slice={state.get('current_slice_id')} | attempt={state.get('test_fix_attempts', 0)}")
    outputs: list[str] = []
    overall_passed = True
    ran_any = False

    if cfg.test_command:
        cmd_args = shlex.split(cfg.test_command)
        res = subprocess.run(
            cmd_args,
            cwd=str(cfg.repo_root),
            capture_output=True,
            text=True,
            timeout=120,
        )
        ran_any = True
        outputs.append(_format_cmd_output(cfg.test_command, res.returncode, res.stdout, res.stderr))
        if res.returncode != 0:
            overall_passed = False
    else:
        backend_dir = cfg.repo_root / "backend"
        if _has_backend_tests(backend_dir):
            venv_python = backend_dir / ".venv" / "bin" / "python"
            py_exec = str(venv_python) if venv_python.is_file() else sys.executable
            res = subprocess.run(
                [py_exec, "-m", "pytest"],
                cwd=str(backend_dir),
                capture_output=True,
                text=True,
                timeout=120,
            )
            ran_any = True
            outputs.append(_format_cmd_output("backend pytest", res.returncode, res.stdout, res.stderr))
            if res.returncode != 0:
                overall_passed = False

        frontend_dir = cfg.repo_root / "frontend"
        if (frontend_dir / "package.json").is_file() and (frontend_dir / "node_modules").is_dir():
            res = subprocess.run(
                ["npm", "test", "--if-present"],
                cwd=str(frontend_dir),
                capture_output=True,
                text=True,
                timeout=120,
            )
            ran_any = True
            outputs.append(_format_cmd_output("frontend npm test", res.returncode, res.stdout, res.stderr))
            if res.returncode != 0:
                overall_passed = False

        if not ran_any:
            overall_passed = False
            outputs.append(
                "[test_runner] Exit code: 1\n"
                "STDERR:\nNo automated tests found in backend/ or frontend/. "
                "Add automated tests inside the active slice's allowed_paths."
            )

    combined_output = _truncate_tail("\n".join(outputs))
    attempts = state.get("test_fix_attempts", 0)

    if overall_passed:
        trace(f"[TEST RESULT] PASSED -> handoff to QA (fix_attempts={attempts})")
        return Command(
            goto="team_lead_handoff_to_qa",
            update={
                "tests_passed": True,
                "last_test_output": combined_output,
            },
        )

    tail_summary = " | ".join(line.strip() for line in combined_output.splitlines()[-6:] if line.strip())
    if attempts < cfg.max_test_fix_attempts:
        trace(f"[TEST RESULT] FAILED -> retry fullstack_worker ({attempts + 1}/{cfg.max_test_fix_attempts}) | {tail_summary[:220]}")
        return Command(
            goto="fullstack_worker",
            update={
                "tests_passed": False,
                "test_fix_attempts": attempts + 1,
                "last_test_output": combined_output,
            },
        )

    trace(f"[TEST RESULT] FAILED (max retries reached) -> handoff to QA | {tail_summary[:220]}")
    return Command(
        goto="team_lead_handoff_to_qa",
        update={
            "tests_passed": False,
            "last_test_output": combined_output,
        },
    )
