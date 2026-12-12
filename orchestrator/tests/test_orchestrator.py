from __future__ import annotations

import csv
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from langgraph.types import Command

from config import Settings, build_gemini_llm, is_retryable_llm_error
from graph import build_graph, create_sqlite_saver
from models import BacklogPlan, FeatureSlice, GeneratedBacklogPlan, HumanDecision, QAReport, TaskItem
from nodes.fullstack import fullstack_worker
from nodes.qa import qa_reviewer
from nodes.team_lead import load_backlog, save_backlog, team_lead_plan
from run import INTERVENTION_CSV_HEADER, _invoke_timed, run_step_or_resume, save_run_metrics
from state import create_initial_state
from tools import (
    extract_openapi_excerpt,
    is_path_allowed,
    load_slice_files,
    make_worker_tools,
    sanitize_allowed_paths,
    write_slice_file,
)


def _make_slice(
    slice_id: str,
    name: str,
    priority: int,
    allowed_paths: list[str],
    api_endpoints: list[str],
    status: str = "pending",
) -> FeatureSlice:
    return FeatureSlice(
        slice_id=slice_id,
        name=name,
        priority=priority,
        status=status,  # type: ignore[arg-type]
        tasks=[
            TaskItem(
                id=f"{slice_id}-T1",
                title=f"Implement {name}",
                description=f"End-to-end backend, frontend, and tests for {name}",
                priority=1,
                acceptance_criteria=["API matches OpenAPI", "Tests pass"],
            )
        ],
        allowed_paths=allowed_paths,
        api_endpoints=api_endpoints,
    )


def _sample_three_slices() -> list[FeatureSlice]:
    return [
        _make_slice(
            "slice-1",
            "Mock skautIS Auth",
            1,
            ["backend/app/auth/", "backend/tests/test_auth.py", "frontend/src/auth/"],
            ["/auth/skautis-mock/persons", "/auth/skautis-mock/login"],
        ),
        _make_slice(
            "slice-2",
            "Events List",
            2,
            ["backend/app/events/", "backend/tests/test_events.py", "frontend/src/events/"],
            ["/events"],
        ),
        _make_slice(
            "slice-3",
            "Registrations",
            3,
            [
                "backend/app/registrations/",
                "backend/tests/test_registrations.py",
                "frontend/src/registrations/",
            ],
            ["/events/{eventId}/registrations"],
        ),
    ]


class MockStructuredLLM:
    """Mock LLM supporting with_structured_output() without network calls."""

    def __init__(self, handler, *, input_tokens: int = 120, output_tokens: int = 45):
        self._handler = handler
        self._input_tokens = input_tokens
        self._output_tokens = output_tokens
        self.calls: list[Any] = []

    def with_structured_output(self, schema: Any, *, include_raw: bool = False, **kwargs: Any):
        def _invoke(prompt: Any):
            self.calls.append(prompt)
            parsed = self._handler(prompt, len(self.calls), schema)
            if include_raw:
                raw = AIMessage(
                    content="",
                    usage_metadata={
                        "input_tokens": self._input_tokens,
                        "output_tokens": self._output_tokens,
                        "total_tokens": self._input_tokens + self._output_tokens,
                    },
                )
                return {"raw": raw, "parsed": parsed, "parsing_error": None}
            return parsed

        return RunnableLambda(_invoke)


class MockToolCallingChatModel(BaseChatModel):
    """Minimal BaseChatModel compatible with create_agent() and bind_tools()."""

    responder: Any
    prompts: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "mock-tool-calling"

    def bind_tools(self, tools: Any, **kwargs: Any):
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.prompts.append(messages)
        reply = self.responder(messages, len(self.prompts))
        if isinstance(reply, str):
            msg = AIMessage(
                content=reply,
                usage_metadata={"input_tokens": 200, "output_tokens": 80, "total_tokens": 280},
            )
        else:
            msg = reply
        return ChatResult(generations=[ChatGeneration(message=msg)])


@pytest.fixture
def temp_workspace(tmp_path: Path) -> Settings:
    """Create an isolated temporary repo workspace with minimal specs and scaffold."""
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir(parents=True)
    (specs_dir / "initial-prompt.md").write_text(
        "# Tech Stack\nFastAPI + PostgreSQL + React Tailwind (Czech UI)\n",
        encoding="utf-8",
    )
    (specs_dir / "user-stories.md").write_text(
        "# User Stories\nUS-F1.1 SkautIS mock login\nUS-F2.1 Registration\n",
        encoding="utf-8",
    )
    (specs_dir / "openAPI.yaml").write_text(
        """openapi: 3.1.0
info:
  title: Test API
  version: 1.0.0
servers:
  - url: http://localhost:8080/api/v1
paths:
  /auth/skautis-mock/persons:
    get:
      summary: List mock persons
      responses:
        '200':
          description: OK
  /auth/skautis-mock/login:
    post:
      summary: Mock login
      responses:
        '200':
          description: OK
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/AuthResponse'
  /events:
    get:
      summary: List events
      responses:
        '200':
          description: OK
components:
  schemas:
    AuthResponse:
      type: object
      required: [token]
      properties:
        token:
          type: string
""",
        encoding="utf-8",
    )
    (tmp_path / "backend").mkdir()
    (tmp_path / "backend" / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend" / "package.json").write_text('{"name": "fe"}\n', encoding="utf-8")

    return Settings(
        repo_root=tmp_path,
        specs_dir=specs_dir,
        backlog_path=tmp_path / "backlog.json",
        checkpoint_db_path=tmp_path / "checkpoints.db",
        runs_dir=tmp_path / "runs",
        team_lead_model="gemini-3.8-flash",
        qa_model="gemini-3.8-flash",
        worker_model="gemini-3.5-flash-lite",
        max_test_fix_attempts=3,
        max_qa_cycles=3,
        requests_per_second=0.2,
        test_command=None,
        temperature=0.2,
    )


def test_backlog_loading_vs_fresh_generation(temp_workspace: Settings):
    generated_slices = _sample_three_slices()
    planner_llm = MockStructuredLLM(
        lambda prompt, call_idx, schema: GeneratedBacklogPlan(slices=generated_slices)
    )

    # 1. Fresh generation when backlog.json does not exist
    state = create_initial_state()
    result = team_lead_plan(state, settings=temp_workspace, llm=planner_llm)
    assert len(planner_llm.calls) == 1
    assert temp_workspace.backlog_path.exists()
    assert [s.slice_id for s in result["backlog"]] == ["slice-1", "slice-2", "slice-3"]

    # 2. Loading existing backlog.json invokes 0 LLM calls
    custom_slices = [
        _make_slice("existing-1", "Loaded Slice", 1, ["backend/app/loaded/"], ["/events"])
    ]
    save_backlog(temp_workspace.backlog_path, BacklogPlan(slices=custom_slices))

    planner_llm_2 = MockStructuredLLM(
        lambda prompt, call_idx, schema: (_ for _ in ()).throw(AssertionError("Should not call LLM"))
    )
    loaded_result = team_lead_plan(create_initial_state(), settings=temp_workspace, llm=planner_llm_2)
    assert len(planner_llm_2.calls) == 0
    assert [s.slice_id for s in loaded_result["backlog"]] == ["existing-1"]


def test_allowed_paths_write_guardrail(temp_workspace: Settings):
    allowed_paths = ["backend/app/auth/", "backend/tests/test_auth.py"]

    # Valid writes inside directory prefix and exact file path
    ok1 = write_slice_file(
        "backend/app/auth/router.py",
        "def login(): pass\n",
        allowed_paths,
        repo_root=temp_workspace.repo_root,
    )
    ok2 = write_slice_file(
        "backend/tests/test_auth.py",
        "def test_ok(): assert True\n",
        allowed_paths,
        repo_root=temp_workspace.repo_root,
    )
    assert ok1.startswith("OK:")
    assert ok2.startswith("OK:")
    assert (temp_workspace.repo_root / "backend/app/auth/router.py").exists()

    # Unauthorized writes outside allowed_paths (including shared scaffold files)
    for bad_path in (
        "backend/app/events/router.py",
        "backend/tests/test_other.py",
        "frontend/package.json",
        "backend/.gitignore",
        "backend/app/auth/../../secret.py",
        "../escape.py",
        "/tmp/absolute.py",
        "backend/app/auth/.env",
    ):
        res = write_slice_file(
            bad_path,
            "malicious",
            allowed_paths,
            repo_root=temp_workspace.repo_root,
        )
        assert not res.startswith("OK:"), f"Expected rejection for {bad_path}, got: {res}"

    # Shared scaffold file remains untouched
    assert (temp_workspace.repo_root / "frontend/package.json").read_text(encoding="utf-8") == '{"name": "fe"}\n'

    # Even if allowed_paths is misconfigured/injected with broad or sensitive entries,
    # the worker write ceiling and internal read blocks still hold.
    broad_allowed = [".", "orchestrator/", "specs/", "semester-project-copy/", ".github/", "backlog.json"]
    assert sanitize_allowed_paths(broad_allowed, repo_root=temp_workspace.repo_root) == []
    for protected in (
        "orchestrator/run.py",
        "specs/openAPI.yaml",
        "semester-project-copy/intervention-log.csv",
        ".github/workflows/ci.yml",
        "backlog.json",
        "checkpoints.db",
        "README.md",
    ):
        res = write_slice_file(
            protected,
            "hacked",
            broad_allowed,
            repo_root=temp_workspace.repo_root,
        )
        assert not res.startswith("OK:"), f"Expected protected block for {protected}, got: {res}"

    # Symlink escape and wildcard rejection
    symlink_target = temp_workspace.repo_root / "backend/app/auth/link_out.py"
    symlink_target.symlink_to("/etc/passwd")
    assert not write_slice_file(
        "backend/app/auth/link_out.py",
        "x",
        allowed_paths,
        repo_root=temp_workspace.repo_root,
    ).startswith("OK:")
    assert not write_slice_file(
        "backend/app/auth/*.py",
        "x",
        allowed_paths,
        repo_root=temp_workspace.repo_root,
    ).startswith("OK:")

    # Worker tool wrapper enforces read-only on shared files, blocks internal orchestrator reads, and enforces write guardrail
    (temp_workspace.repo_root / "orchestrator").mkdir(exist_ok=True)
    (temp_workspace.repo_root / "orchestrator/.env").write_text("GOOGLE_API_KEY=secret\n")
    (temp_workspace.repo_root / "orchestrator/run.py").write_text("# internal\n")
    tools = {t.name: t for t in make_worker_tools(allowed_paths, repo_root=temp_workspace.repo_root)}
    assert '"name": "fe"' in tools["read_file"].invoke({"file_path": "frontend/package.json"})
    assert "blocked" in tools["read_file"].invoke({"file_path": "orchestrator/.env"}).lower()
    assert "blocked" in tools["read_file"].invoke({"file_path": "orchestrator/run.py"}).lower()
    write_err = tools["write_file"].invoke(
        {"file_path": "frontend/package.json", "content": "{}"}
    )
    assert "Permission denied" in write_err
    allowed, _ = is_path_allowed("backend/app/auth/service.py", allowed_paths, temp_workspace.repo_root)
    assert allowed


def test_fullstack_context_isolation_and_openapi_excerpt(temp_workspace: Settings):
    excerpt = extract_openapi_excerpt(
        temp_workspace.specs_dir / "openAPI.yaml",
        ["/auth/skautis-mock/login"],
    )
    assert "/auth/skautis-mock/login" in excerpt
    assert "AuthResponse" in excerpt
    assert "/events:" not in excerpt

    slices = _sample_three_slices()
    (temp_workspace.repo_root / "backend/app/auth").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/app/auth/existing.py").write_text("X = 1\n", encoding="utf-8")
    (temp_workspace.repo_root / "backend/app/events").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/app/events/secret_other_slice.py").write_text(
        "OTHER_SLICE_SECRET = 999\n", encoding="utf-8"
    )

    worker_llm = MockToolCallingChatModel(responder=lambda msgs, n: "Implemented slice.")
    state = create_initial_state()
    state["backlog"] = slices
    state["current_slice_id"] = "slice-1"
    state["qa_history"] = [
        QAReport(cycle=1, passed=False, summary="OLD_QA_HISTORY_LEAK", issues=[], security_findings=[], fix_instructions=[])
    ]

    fullstack_worker(state, settings=temp_workspace, llm=worker_llm)
    prompt_text = "\n".join(str(m.content) for m in worker_llm.prompts[0])
    assert "slice-1" in prompt_text
    assert "FastAPI + PostgreSQL + React Tailwind" in prompt_text
    assert "X = 1" in prompt_text
    assert "OTHER_SLICE_SECRET" not in prompt_text
    assert "OLD_QA_HISTORY_LEAK" not in prompt_text
    assert "slice-2" not in prompt_text


def test_test_fix_loop_caps_at_3_attempts_before_qa(temp_workspace: Settings, monkeypatch):
    slices = _sample_three_slices()
    save_backlog(temp_workspace.backlog_path, BacklogPlan(slices=slices[:1]))

    worker_calls = 0

    def worker_responder(messages, call_num):
        nonlocal worker_calls
        worker_calls += 1
        return f"Attempt {worker_calls}"

    worker_llm = MockToolCallingChatModel(responder=worker_responder)
    qa_llm = MockStructuredLLM(
        lambda prompt, idx, schema: QAReport(
            cycle=1,
            passed=True,
            summary="Reviewed after max test attempts",
            issues=[],
            security_findings=[],
            fix_instructions=[],
        )
    )
    planner_llm = MockStructuredLLM(lambda p, i, s: GeneratedBacklogPlan(slices=slices))

    test_runs = 0

    def fake_subprocess_run(cmd, **kwargs):
        nonlocal test_runs
        # Ignore git diff calls from team_lead_handoff_to_qa
        if cmd and cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        test_runs += 1
        return subprocess.CompletedProcess(
            cmd,
            1,
            stdout="",
            stderr=f"AssertionError: failing test run #{test_runs}",
        )

    # Create a dummy test file so auto-detection finds tests
    (temp_workspace.repo_root / "backend/tests").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/tests/test_auth.py").write_text("def test_fail(): assert False\n")
    monkeypatch.setattr("nodes.fullstack.subprocess.run", fake_subprocess_run)

    saver = create_sqlite_saver(temp_workspace.checkpoint_db_path)
    graph = build_graph(
        checkpointer=saver,
        settings=temp_workspace,
        team_lead_llm=planner_llm,
        worker_llm=worker_llm,
        qa_llm=qa_llm,
    )
    config = {"configurable": {"thread_id": "test-fix-cap"}, "max_concurrency": 1}

    # Hit plan review interrupt
    graph.invoke(create_initial_state(), config)
    # Approve plan -> runs worker + failing tests (1 initial + 3 retries = 4 runs) -> hands off to QA -> hits browser review
    graph.invoke(Command(resume={"action": "approve"}), config)

    snap = graph.get_state(config)
    assert snap.interrupts[0].value["gate"] == "browser_review"
    assert snap.values["test_fix_attempts"] == 3
    assert snap.values["tests_passed"] is False
    assert worker_calls == 4  # 1 initial + 3 fix attempts
    assert test_runs == 4
    assert len(qa_llm.calls) == 1
    # Verify exact traceback was passed on retries
    assert "failing test run #1" in str(worker_llm.prompts[1][-1].content)


def test_qa_rejection_cycles_and_caps_at_max_qa_cycles(temp_workspace: Settings, monkeypatch):
    slices = _sample_three_slices()[:1]
    save_backlog(temp_workspace.backlog_path, BacklogPlan(slices=slices))

    worker_llm = MockToolCallingChatModel(responder=lambda msgs, n: "Updated slice")
    qa_llm = MockStructuredLLM(
        lambda prompt, idx, schema: QAReport(
            cycle=idx,
            passed=False,
            summary=f"QA failure cycle {idx}",
            issues=[f"Issue {idx}"],
            security_findings=[],
            fix_instructions=[f"Fix instruction {idx}"],
        )
    )
    planner_llm = MockStructuredLLM(lambda p, i, s: GeneratedBacklogPlan(slices=_sample_three_slices()))

    (temp_workspace.repo_root / "backend/tests").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/tests/test_auth.py").write_text("def test_ok(): assert True\n")

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr="")

    monkeypatch.setattr("nodes.fullstack.subprocess.run", fake_run)

    saver = create_sqlite_saver(temp_workspace.checkpoint_db_path)
    graph = build_graph(
        checkpointer=saver,
        settings=temp_workspace,
        team_lead_llm=planner_llm,
        worker_llm=worker_llm,
        qa_llm=qa_llm,
    )
    config = {"configurable": {"thread_id": "qa-cap"}, "max_concurrency": 1}

    graph.invoke(create_initial_state(), config)
    graph.invoke(Command(resume={"action": "approve"}), config)

    snap = graph.get_state(config)
    assert snap.interrupts[0].value["gate"] == "browser_review"
    assert snap.values["qa_cycle"] == 3
    # Initial review (cycle=0) + 3 retries (cycles=1,2,3) = 4 QA reviews
    assert len(snap.values["qa_history"]) == 4
    assert [r.cycle for r in snap.values["qa_history"]] == [1, 2, 3, 4]
    assert len(worker_llm.prompts) == 4
    assert "Fix instruction 1" in str(worker_llm.prompts[1][-1].content)
    assert "QA Cycle History" in snap.values["slice_report"]


def test_sqlite_hitl_approve_feedback_and_manual_override(temp_workspace: Settings, monkeypatch):
    two_slices = _sample_three_slices()[:2]
    save_backlog(temp_workspace.backlog_path, BacklogPlan(slices=two_slices))

    (temp_workspace.repo_root / "backend/tests").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/tests/test_auth.py").write_text("def test_ok(): assert True\n")
    monkeypatch.setattr(
        "nodes.fullstack.subprocess.run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr=""),
    )

    worker_llm = MockToolCallingChatModel(responder=lambda msgs, n: "Implemented")
    qa_llm = MockStructuredLLM(
        lambda prompt, idx, schema: QAReport(
            cycle=1,
            passed=True,
            summary="All checks passed",
            issues=[],
            security_findings=[],
            fix_instructions=[],
        )
    )
    planner_llm = MockStructuredLLM(lambda p, i, s: GeneratedBacklogPlan(slices=_sample_three_slices()))

    def open_graph():
        saver = create_sqlite_saver(temp_workspace.checkpoint_db_path)
        return build_graph(
            checkpointer=saver,
            settings=temp_workspace,
            team_lead_llm=planner_llm,
            worker_llm=worker_llm,
            qa_llm=qa_llm,
        )

    config = {"configurable": {"thread_id": "hitl-persist"}, "max_concurrency": 1}

    # Start -> pauses at hitl_plan_review
    g1 = open_graph()
    g1.invoke(create_initial_state(), config)
    assert g1.get_state(config).interrupts[0].value["gate"] == "plan_review"

    # Approve plan -> runs slice-1 -> pauses at hitl_browser_review
    g2 = open_graph()
    g2.invoke(Command(resume={"action": "approve"}), config)
    snap2 = g2.get_state(config)
    assert snap2.interrupts[0].value["gate"] == "browser_review"
    assert snap2.interrupts[0].value["slice_id"] == "slice-1"

    # Feedback on slice-1 -> routes through team_lead_dispatch -> fullstack -> test -> QA -> hitl_browser_review
    g3 = open_graph()
    assert ("hitl_browser_review", "fullstack_worker") not in {
        (e.source, e.target) for e in g3.get_graph().edges
    }
    g3.invoke(Command(resume={"action": "feedback", "notes": "Add Czech label"}), config)
    snap3 = g3.get_state(config)
    assert snap3.interrupts[0].value["gate"] == "browser_review"
    assert snap3.interrupts[0].value["slice_id"] == "slice-1"
    assert snap3.values["human_intervention_score"] == 0
    assert "Add Czech label" in str(worker_llm.prompts[-1][-1].content)

    # Manual override on slice-1 -> increments score to 1, marks slice-1 done, dispatches slice-2
    g4 = open_graph()
    g4.invoke(
        Command(resume={"action": "manual_override", "notes": "Tweaked button style manually"}),
        config,
    )
    snap4 = g4.get_state(config)
    assert snap4.interrupts[0].value["gate"] == "browser_review"
    assert snap4.interrupts[0].value["slice_id"] == "slice-2"
    assert snap4.values["human_intervention_score"] == 1

    persisted_mid = load_backlog(temp_workspace.backlog_path)
    assert persisted_mid is not None
    assert persisted_mid.slices[0].status == "done"
    assert persisted_mid.slices[0].human_notes == "Tweaked button style manually"
    assert persisted_mid.manual_override_notes[-1]["slice_id"] == "slice-1"

    # Approve slice-2 -> finishes graph at END
    g5 = open_graph()
    g5.invoke(Command(resume={"action": "approve"}), config)
    final_snap = g5.get_state(config)
    assert not final_snap.next
    assert not final_snap.interrupts
    assert final_snap.values["human_intervention_score"] == 1
    assert all(s.status == "done" for s in final_snap.values["backlog"])

    persisted_end = load_backlog(temp_workspace.backlog_path)
    assert persisted_end is not None
    assert all(s.status == "done" for s in persisted_end.slices)


def test_cli_crash_recovery_resumes_from_pending_node(temp_workspace: Settings, monkeypatch):
    slices = _sample_three_slices()[:1]
    save_backlog(temp_workspace.backlog_path, BacklogPlan(slices=slices))
    (temp_workspace.repo_root / "backend/tests").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/tests/test_auth.py").write_text("def test_ok(): assert True\n")
    monkeypatch.setattr(
        "nodes.fullstack.subprocess.run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr=""),
    )

    fail_first = True

    def worker_responder(messages, call_num):
        nonlocal fail_first
        if fail_first:
            fail_first = False
            # Non-retryable ValueError simulates unrecovered process abort after retries
            raise ValueError("Simulated RPD daily quota stop")
        return "Recovered worker run"

    worker_llm = MockToolCallingChatModel(responder=worker_responder)
    qa_llm = MockStructuredLLM(
        lambda prompt, idx, schema: QAReport(
            cycle=1, passed=True, summary="OK", issues=[], security_findings=[], fix_instructions=[]
        )
    )
    planner_llm = MockStructuredLLM(lambda p, i, s: GeneratedBacklogPlan(slices=_sample_three_slices()))

    saver = create_sqlite_saver(temp_workspace.checkpoint_db_path)
    graph = build_graph(
        checkpointer=saver,
        settings=temp_workspace,
        team_lead_llm=planner_llm,
        worker_llm=worker_llm,
        qa_llm=qa_llm,
    )
    config = {"configurable": {"thread_id": "crash-recover"}, "max_concurrency": 1}

    # Initial run -> interrupt at plan_review
    status, _ = run_step_or_resume(graph, config, runs_dir=temp_workspace.runs_dir)
    assert status == "continued"

    # Approve plan -> crashes inside fullstack_worker
    with pytest.raises(ValueError, match="Simulated RPD"):
        run_step_or_resume(
            graph,
            config,
            prompt_fn=lambda gate: {"action": "approve"},  # type: ignore[return-value]
            runs_dir=temp_workspace.runs_dir,
        )

    crashed_snap = graph.get_state(config)
    assert crashed_snap.next == ("fullstack_worker",)
    assert not crashed_snap.interrupts
    crashed_metrics = json.loads(
        (temp_workspace.runs_dir / "crash-recover_metrics.json").read_text(encoding="utf-8")
    )
    pre_resume_active = crashed_metrics["active_seconds"]
    assert pre_resume_active >= 0.0

    # Re-running run_step_or_resume sees snapshot.next and invokes(None, config) cleanly!
    status, recovered_snap = run_step_or_resume(graph, config, runs_dir=temp_workspace.runs_dir)
    assert status == "continued"
    assert recovered_snap.interrupts[0].value["gate"] == "browser_review"
    recovered_metrics = json.loads(
        (temp_workspace.runs_dir / "crash-recover_metrics.json").read_text(encoding="utf-8")
    )
    assert recovered_metrics["active_seconds"] >= pre_resume_active
    assert recovered_metrics["duration_minutes"] == round(recovered_metrics["active_seconds"] / 60, 2)


def test_gemini_rate_limiter_and_retry_policy(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy-key")
    llm = build_gemini_llm("gemini-3.8-flash")
    assert llm.rate_limiter is not None
    assert llm.rate_limiter.requests_per_second == pytest.approx(0.2)
    assert llm.rate_limiter.max_bucket_size == 1

    assert is_retryable_llm_error(RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert is_retryable_llm_error(ConnectionError("reset"))
    assert not is_retryable_llm_error(ValueError("bad schema"))


def test_token_telemetry_and_initial_prompt_in_planner(temp_workspace: Settings, monkeypatch):
    slices = _sample_three_slices()
    planner_llm = MockStructuredLLM(
        lambda prompt, idx, schema: GeneratedBacklogPlan(slices=slices),
        input_tokens=300,
        output_tokens=100,
    )
    worker_llm = MockToolCallingChatModel(responder=lambda msgs, n: "Implemented")
    qa_llm = MockStructuredLLM(
        lambda prompt, idx, schema: QAReport(
            cycle=1, passed=True, summary="OK", issues=[], security_findings=[], fix_instructions=[]
        ),
        input_tokens=150,
        output_tokens=50,
    )

    (temp_workspace.repo_root / "backend/tests").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/tests/test_auth.py").write_text("def test_ok(): assert True\n")
    monkeypatch.setattr(
        "nodes.fullstack.subprocess.run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr=""),
    )

    saver = create_sqlite_saver(temp_workspace.checkpoint_db_path)
    graph = build_graph(
        checkpointer=saver,
        settings=temp_workspace,
        team_lead_llm=planner_llm,
        worker_llm=worker_llm,
        qa_llm=qa_llm,
    )
    config = {"configurable": {"thread_id": "telemetry-run"}, "max_concurrency": 1}

    graph.invoke(create_initial_state(), config)
    assert "FastAPI + PostgreSQL + React Tailwind" in str(planner_llm.calls[0])

    # Run slice-1 through worker (200 in / 80 out) + QA (150 in / 50 out)
    graph.invoke(Command(resume={"action": "approve"}), config)
    snap = graph.get_state(config)
    # Planner (300/100, 1 call) + Worker (200/80, 1 call) + QA (150/50, 1 call)
    assert snap.values["total_llm_calls"] == 3
    assert snap.values["total_input_tokens"] == 650
    assert snap.values["total_output_tokens"] == 230

    # Verify delta tracking across gates in save_run_metrics / run_step_or_resume
    save_run_metrics(
        temp_workspace.runs_dir,
        "telemetry-run",
        {"total_llm_calls": 1, "total_input_tokens": 300, "total_output_tokens": 100},
        advance_baseline=True,
        add_active_seconds=30.0,
    )
    metrics_file = save_run_metrics(
        temp_workspace.runs_dir,
        "telemetry-run",
        {**snap.values, "run_started_at": 1.0},  # huge simulated wall-clock age (overnight pause)
        add_active_seconds=90.0,
    )
    saved = json.loads(metrics_file.read_text(encoding="utf-8"))
    assert saved["total_llm_calls"] == 3
    assert saved["total_input_tokens"] == 650
    assert saved["total_output_tokens"] == 230
    assert saved["active_seconds"] == 120.0
    assert saved["duration_minutes"] == 2.0
    assert saved["wall_clock_minutes"] > 1000.0
    assert saved["step_delta"]["llm_calls"] == 2
    assert saved["step_delta"]["input_tokens"] == 350
    assert saved["step_delta"]["output_tokens"] == 130
    assert saved["step_delta"]["duration_minutes"] == 1.5


def test_plan_review_feedback_and_priority_dispatch_order(temp_workspace: Settings, monkeypatch):
    initial_slices = [
        _make_slice("slice-low", "Low Priority", 2, ["backend/app/low/"], ["/events"]),
        _make_slice("slice-high", "High Priority", 1, ["backend/app/high/"], ["/auth/skautis-mock/login"]),
        _make_slice("slice-mid", "Mid Priority", 3, ["backend/app/mid/"], ["/events"]),
    ]
    revised_slices = [
        _make_slice("slice-high", "High Priority Revised", 1, ["backend/app/high/"], ["/auth/skautis-mock/login"]),
        _make_slice("slice-low", "Low Priority", 2, ["backend/app/low/"], ["/events"]),
        _make_slice("slice-mid", "Mid Priority", 3, ["backend/app/mid/"], ["/events"]),
    ]

    def plan_handler(prompt, idx, schema):
        if idx == 1:
            return GeneratedBacklogPlan(slices=initial_slices)
        assert "Split auth first" in str(prompt)
        return GeneratedBacklogPlan(slices=revised_slices)

    planner_llm = MockStructuredLLM(plan_handler)
    worker_llm = MockToolCallingChatModel(responder=lambda msgs, n: "Done")
    qa_llm = MockStructuredLLM(
        lambda prompt, idx, schema: QAReport(
            cycle=1, passed=True, summary="OK", issues=[], security_findings=[], fix_instructions=[]
        )
    )

    (temp_workspace.repo_root / "backend/tests").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/tests/test_dummy.py").write_text("def test_ok(): assert True\n")
    monkeypatch.setattr(
        "nodes.fullstack.subprocess.run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr=""),
    )

    saver = create_sqlite_saver(temp_workspace.checkpoint_db_path)
    graph = build_graph(
        checkpointer=saver,
        settings=temp_workspace,
        team_lead_llm=planner_llm,
        worker_llm=worker_llm,
        qa_llm=qa_llm,
    )
    config = {"configurable": {"thread_id": "plan-revise"}, "max_concurrency": 1}

    # Initial plan -> plan_review
    graph.invoke(create_initial_state(), config)
    # Feedback -> team_lead_plan revises -> plan_review again
    graph.invoke(Command(resume={"action": "feedback", "notes": "Split auth first"}), config)
    assert len(planner_llm.calls) == 2
    snap_plan = graph.get_state(config)
    assert snap_plan.interrupts[0].value["gate"] == "plan_review"
    assert snap_plan.interrupts[0].value["slices"][0]["name"] == "High Priority Revised"

    # Approve -> dispatches priority=1 slice ('slice-high') first
    graph.invoke(Command(resume={"action": "approve"}), config)
    snap_browser = graph.get_state(config)
    assert snap_browser.interrupts[0].value["slice_id"] == "slice-high"


def test_auto_intervention_log_csv_on_approve_reject_and_rate_limit(
    temp_workspace: Settings, monkeypatch
):
    planner_llm = MockStructuredLLM(
        lambda prompt, idx, schema: GeneratedBacklogPlan(slices=_sample_three_slices()[:3]),
        input_tokens=300,
        output_tokens=100,
    )
    # Keep only 1 slice in backlog after planning by trimming via a custom backlog save?
    # Better: use all 3 slices from planner, test PLAN + slice-1 reject + slice-1 approve!
    worker_llm = MockToolCallingChatModel(responder=lambda msgs, n: "Implemented")
    qa_llm = MockStructuredLLM(
        lambda prompt, idx, schema: QAReport(
            cycle=1, passed=True, summary="OK", issues=[], security_findings=[], fix_instructions=[]
        ),
        input_tokens=150,
        output_tokens=50,
    )

    (temp_workspace.repo_root / "backend/tests").mkdir(parents=True)
    (temp_workspace.repo_root / "backend/tests/test_auth.py").write_text("def test_ok(): assert True\n")
    monkeypatch.setattr(
        "nodes.fullstack.subprocess.run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, 0, stdout="1 passed\n", stderr=""),
    )

    saver = create_sqlite_saver(temp_workspace.checkpoint_db_path)
    graph = build_graph(
        checkpointer=saver,
        settings=temp_workspace,
        team_lead_llm=planner_llm,
        worker_llm=worker_llm,
        qa_llm=qa_llm,
    )
    thread_id = "auto-csv-run"
    config = {"configurable": {"thread_id": thread_id}, "max_concurrency": 1}

    # 1. Start -> PLAN start + hits hitl_plan_review
    status, _ = run_step_or_resume(graph, config, runs_dir=temp_workspace.runs_dir)
    assert status == "continued"

    # 2. Approve PLAN -> logs PLAN MILESTONE_APPROVED + slice-1 MILESTONE_START
    status, _ = run_step_or_resume(
        graph,
        config,
        prompt_fn=lambda gate: HumanDecision(action="approve"),
        runs_dir=temp_workspace.runs_dir,
    )
    assert status == "continued"

    # 3. Reject slice-1 -> logs slice-1 MILESTONE_REJECTED (m20=1, m21=1, delta calls=2)
    status, _ = run_step_or_resume(
        graph,
        config,
        prompt_fn=lambda gate: HumanDecision(action="feedback", notes="Fix validation"),
        runs_dir=temp_workspace.runs_dir,
    )
    assert status == "continued"

    # 4. Approve slice-1 after rework -> logs slice-1 MILESTONE_APPROVED (delta calls=2, non-overlapping)
    status, _ = run_step_or_resume(
        graph,
        config,
        prompt_fn=lambda gate: HumanDecision(action="approve"),
        runs_dir=temp_workspace.runs_dir,
    )
    assert status == "continued"

    csv_path = temp_workspace.runs_dir / f"{thread_id}_intervention_log.csv"
    assert csv_path.exists()
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))

    assert rows[0] == INTERVENTION_CSV_HEADER
    dict_rows = [dict(zip(rows[0], r)) for r in rows[1:]]
    assert [(r["milnik"], r["typ_udalosti"]) for r in dict_rows] == [
        ("PLAN", "MILESTONE_START"),
        ("PLAN", "MILESTONE_APPROVED"),
        ("slice-1", "MILESTONE_START"),
        ("slice-1", "MILESTONE_REJECTED"),
        ("slice-1", "MILESTONE_APPROVED"),
        ("slice-2", "MILESTONE_START"),
    ]
    assert dict_rows[1]["volani_llm"] == "1"
    assert dict_rows[1]["tokeny_in"] == "300"
    assert dict_rows[3]["pocita_se_m20"] == "1"
    assert dict_rows[3]["pocita_se_m21"] == "1"
    assert dict_rows[3]["volani_llm"] == "2"
    assert dict_rows[3]["tokeny_in"] == "350"
    assert dict_rows[4]["pocita_se_m20"] == "0"
    assert dict_rows[4]["pocita_se_m21"] == "0"
    assert dict_rows[4]["volani_llm"] == "2"
    assert dict_rows[4]["tokeny_in"] == "350"

    # 5. Simulate 429 RATE_LIMIT_PAUSE in _invoke_timed
    class _RateLimitGraph:
        def invoke(self, payload, cfg):
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

        def get_state(self, cfg):
            return SimpleNamespace(values={"current_slice_id": "slice-2"})

    with pytest.raises(RuntimeError, match="429"):
        _invoke_timed(
            _RateLimitGraph(),
            None,
            config,
            runs_dir=temp_workspace.runs_dir,
            thread_id=thread_id,
        )

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows_after = list(csv.DictReader(fh))
    assert rows_after[-1]["milnik"] == "slice-2"
    assert rows_after[-1]["typ_udalosti"] == "RATE_LIMIT_PAUSE"
    assert rows_after[-1]["pocita_se_m20"] == "0"
    assert rows_after[-1]["cas_behu_min"] == "0.0"
    assert rows_after[-1]["volani_llm"] == "0"

    trace_path = temp_workspace.runs_dir / f"{thread_id}_trace.log"
    assert trace_path.exists()
    trace_text = trace_path.read_text(encoding="utf-8")
    assert "[NODE] team_lead_dispatch -> slice-1" in trace_text
    assert "[NODE] fullstack_worker | slice=slice-1" in trace_text
    assert "[TEST RESULT] PASSED" in trace_text
    assert "[QA VERDICT] slice=slice-1" in trace_text


def test_trace_callback_logs_http_status_on_response_and_error(tmp_path: Path):
    from uuid import uuid4
    from langchain_core.outputs import ChatGeneration, LLMResult
    from trace_log import TraceCallbackHandler

    log_file = tmp_path / "api_trace.log"
    handler = TraceCallbackHandler(log_path=log_file)
    run_id = uuid4()
    handler.on_chat_model_start(
        {"id": ["ChatGoogleGenerativeAI"]},
        [],
        run_id=run_id,
        invocation_params={"model": "gemini-3.1-flash-lite"},
    )
    handler.on_llm_end(
        LLMResult(
            generations=[
                [
                    ChatGeneration(
                        message=AIMessage(
                            content="ok",
                            response_metadata={"model_name": "gemini-3.1-flash-lite", "finish_reason": "STOP"},
                            usage_metadata={"input_tokens": 12, "output_tokens": 3, "total_tokens": 15},
                        ),
                        generation_info={"finish_reason": "STOP"},
                    )
                ]
            ]
        ),
        run_id=run_id,
    )
    err_run_id = uuid4()
    handler.on_chat_model_start(
        {"id": ["ChatGoogleGenerativeAI"]},
        [],
        run_id=err_run_id,
        invocation_params={"model": "gemini-3.1-flash-lite"},
    )
    handler.on_llm_error(RuntimeError("429 RESOURCE_EXHAUSTED"), run_id=err_run_id)

    content = log_file.read_text(encoding="utf-8")
    assert "status=HTTP 200 OK | finish=STOP" in content
    assert "in=12 | out=3" in content
    assert "status=HTTP 429" in content


def test_prompt_human_decision_multiline_feedback(monkeypatch):
    import sys
    from run import prompt_human_decision

    monkeypatch.setitem(sys.modules, "tkinter", None)
    entered = iter(["feedback", "Line 1: fix bulk-users", "", "Line 2: fix capacity", "END"])
    monkeypatch.setattr("builtins.input", lambda *args: next(entered))
    decision = prompt_human_decision("browser_review")
    assert decision.action == "feedback"
    assert decision.notes == "Line 1: fix bulk-users\n\nLine 2: fix capacity"


def test_worker_write_file_blocks_identical_rewrite_loop(temp_workspace: Settings):
    allowed = ["backend/app/auth/"]
    tools = {t.name: t for t in make_worker_tools(allowed, repo_root=temp_workspace.repo_root)}
    first = tools["write_file"].invoke({"file_path": "backend/app/auth/x.py", "content": "A = 1\n"})
    second = tools["write_file"].invoke({"file_path": "backend/app/auth/x.py", "content": "A = 1\n"})
    assert first.startswith("OK:")
    assert second.startswith("NO-OP:")
    assert "repeat #1" in second


def test_dependency_manifests_are_read_only_even_under_broad_allowed_paths(temp_workspace: Settings):
    broad_allowed = ["backend/", "frontend/", "docker-compose.yml", "docs/"]
    (temp_workspace.repo_root / "frontend/package-lock.json").write_text('{"lockfileVersion": 3}\n', encoding="utf-8")
    (temp_workspace.repo_root / "backend/requirements.txt").write_text("fastapi>=0.115.0\n", encoding="utf-8")

    tools = {t.name: t for t in make_worker_tools(broad_allowed, repo_root=temp_workspace.repo_root)}
    for protected_manifest in (
        "frontend/package.json",
        "frontend/package-lock.json",
        "backend/requirements.txt",
    ):
        assert tools["read_file"].invoke({"file_path": protected_manifest}).strip()
        res = tools["write_file"].invoke({"file_path": protected_manifest, "content": "{}"})
        assert "Permission denied" in res, f"Expected write block for {protected_manifest}, got: {res}"

    # Regular source files under the same broad allowed_paths remain writable.
    ok = tools["write_file"].invoke({"file_path": "frontend/src/App.tsx", "content": "export default function App() { return null; }\n"})
    assert ok.startswith("OK:")


def test_load_slice_files_fair_budget_prevents_frontend_starvation(temp_workspace: Settings):
    (temp_workspace.repo_root / "backend/app/big").mkdir(parents=True, exist_ok=True)
    (temp_workspace.repo_root / "backend/app/big/huge.py").write_text("X = 'a' * 1000\n" + ("# pad\n" * 1500), encoding="utf-8")
    (temp_workspace.repo_root / "backend/.gitignore").write_text("*.pyc\n", encoding="utf-8")
    (temp_workspace.repo_root / "frontend/package-lock.json").write_text("{" + ("\"a\":1," * 2000) + "}", encoding="utf-8")
    (temp_workspace.repo_root / "frontend/src").mkdir(parents=True, exist_ok=True)
    (temp_workspace.repo_root / "frontend/src/App.tsx").write_text("export const App = () => null;\n", encoding="utf-8")

    loaded = load_slice_files(
        ["backend/", "frontend/"],
        repo_root=temp_workspace.repo_root,
        max_chars=9000,
    )
    assert "frontend/src/App.tsx" in loaded
    assert "backend/.gitignore" not in loaded
    assert "frontend/package-lock.json" not in loaded


def test_prompts_enforce_no_new_dependencies_rule(temp_workspace: Settings):
    slices = _sample_three_slices()
    worker_llm = MockToolCallingChatModel(responder=lambda msgs, n: "Done.")
    state = create_initial_state()
    state["backlog"] = slices
    state["current_slice_id"] = "slice-1"
    fullstack_worker(state, settings=temp_workspace, llm=worker_llm)
    worker_prompt = "\n".join(str(m.content) for m in worker_llm.prompts[0])
    assert "frontend/package.json" in worker_prompt
    assert "react-router-dom" in worker_prompt

    captured_qa_prompts: list[str] = []

    class DummyQALLM:
        def with_structured_output(self, schema, include_raw=False):
            def _invoke(prompt):
                captured_qa_prompts.append(str(prompt))
                report = QAReport(cycle=1, passed=True, summary="ok", issues=[], security_findings=[], fix_instructions=[])
                return {"parsed": report, "raw": AIMessage(content="ok")} if include_raw else report

            return RunnableLambda(_invoke)

    state["qa_handoff_context"] = "Tests passed: True"
    qa_reviewer(state, settings=temp_workspace, llm=DummyQALLM())
    assert "NEVER instruct the developer to modify those files or add new third-party dependencies" in captured_qa_prompts[0]


def test_backend_app_tests_writes_blocked_and_qa_sees_feedback(temp_workspace: Settings):
    broad_allowed = ["backend/", "frontend/"]
    tools = {t.name: t for t in make_worker_tools(broad_allowed, repo_root=temp_workspace.repo_root)}
    blocked = tools["write_file"].invoke(
        {"file_path": "backend/app/tests/test_hidden.py", "content": "def test_x(): pass\n"}
    )
    assert "backend/tests/" in blocked
    assert not (temp_workspace.repo_root / "backend/app/tests/test_hidden.py").exists()

    allowed = tools["write_file"].invoke(
        {"file_path": "backend/tests/test_real.py", "content": "def test_x(): pass\n"}
    )
    assert allowed.startswith("OK:")

    captured_qa_prompts: list[str] = []

    class DummyQALLM:
        def with_structured_output(self, schema, include_raw=False):
            def _invoke(prompt):
                captured_qa_prompts.append(str(prompt))
                report = QAReport(cycle=1, passed=True, summary="ok", issues=[], security_findings=[], fix_instructions=[])
                return {"parsed": report, "raw": AIMessage(content="ok")} if include_raw else report

            return RunnableLambda(_invoke)

    slices = _sample_three_slices()
    state = create_initial_state()
    state["backlog"] = slices
    state["current_slice_id"] = "slice-1"
    state["qa_handoff_context"] = "Tests passed: True"
    state["qa_feedback"] = "HUMAN_FEEDBACK_CHECK_PROGRAMS_UI"
    qa_reviewer(state, settings=temp_workspace, llm=DummyQALLM())
    assert "HUMAN_FEEDBACK_CHECK_PROGRAMS_UI" in captured_qa_prompts[0]
