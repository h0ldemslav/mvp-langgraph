# mvp-langgraph

Hierarchical Orchestrator-Workers multi-agent system built with [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) for end-to-end vertical-slice prototyping under Gemini API free-tier limits.

## Architecture

The orchestration graph (`orchestrator/graph.py`) runs a single stateful `StateGraph` backed by `SqliteSaver` (`orchestrator/checkpoints.db`) and `InMemoryRateLimiter` + `RetryPolicy`:

```
START
  |
  v
team_lead_plan <-----(feedback)----- hitl_plan_review
                                           |
                                       (approve)
                                           v
                                   team_lead_dispatch ----> END (all slices done)
                                           |
                                    (next pending slice)
                                           v
  +-------(test fail, attempts < 3)--------+
  |                                        |
  |                                        v
  |                                fullstack_worker <---(QA fail / human feedback)---+
  |                                        |                                         |
  |                                        v                                         |
  +-------------------------------- local_test_runner                                |
                                           |                                         |
                              (pass OR attempts >= 3)                                |
                                           v                                         |
                                team_lead_handoff_to_qa                              |
                                           |                                         |
                                           v                                         |
                                      qa_reviewer                                    |
                                           |                                         |
                                           v                                         |
                                   team_lead_route_qa -------------------------------+
                                           |
                           (passed OR qa_cycle >= MAX_QA_CYCLES)
                                           v
                                    team_lead_report
                                           |
                                           v
                                  hitl_browser_review
                                           |
                       (approve / manual_override / feedback)
                                           v
                                  team_lead_dispatch
```

### Modules (`orchestrator/`)

- `config.py` — Environment settings, Gemini model routing (`TEAM_LEAD_MODEL`, `QA_MODEL`, `WORKER_MODEL`), shared `InMemoryRateLimiter`, and `LLM_RETRY_POLICY`
- `models.py` — Pydantic v2 schemas (`TaskItem`, `FeatureSlice`, `BacklogPlan`, `GeneratedBacklogPlan`, `QAReport`, `HumanDecision`)
- `state.py` — LangGraph `AgentState` `TypedDict` and `create_initial_state()`
- `tools.py` — Safe read/list/write tools with strict `allowed_paths` & path-traversal guardrails, plus OpenAPI excerpt extraction
- `nodes/` — `team_lead.py`, `fullstack.py`, `qa.py`, `hitl.py`
- `graph.py` — `StateGraph` wiring and `SqliteSaver` persistence
- `run.py` — Interactive CLI runner with `--thread-id`, interrupt handling, and crash/quota recovery

## Setup

1. Create and activate the virtual environment (or use the existing `orchestrator/.venv`):

```bash
cd orchestrator
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Configure environment variables in `orchestrator/.env` (starting from `orchestrator/.env.example`):

```env
GOOGLE_API_KEY=your_google_api_key_here
TEAM_LEAD_MODEL=gemini-3.8-flash
QA_MODEL=gemini-3.8-flash
WORKER_MODEL=gemini-3.1-flash-lite
MAX_TEST_FIX_ATTEMPTS=3
MAX_QA_CYCLES=3
REQUESTS_PER_SECOND=0.2
```

Optional:

- `TEST_COMMAND` — Override the auto-detected test command run by `local_test_runner` (default auto-detects `backend/` `pytest` and `frontend/` `npm test --if-present`).
- `LLM_TEMPERATURE` — Override model sampling temperature (default `0.2`).

3. Set up the starter app environments (used automatically by `local_test_runner`):

```bash
python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install)
```

## Running, Pausing, and Resuming

Start a new run (or resume an existing persistent thread in `orchestrator/checkpoints.db`):

```bash
orchestrator/.venv/bin/python orchestrator/run.py --thread-id mvp-project
```

### Pausing at HITL Gates or Interrupting

- At `hitl_plan_review`, inspect `backlog.json` and choose `approve` or `feedback`.
- At `hitl_browser_review`, review the compiled slice report, test the app in your browser, and choose:
    - `approve` — marks the slice `done` in state and `backlog.json`, then dispatches the next slice.
    - `feedback` — returns feedback to `team_lead_dispatch`, which re-dispatches `fullstack_worker` through the worker → test → QA → report cycle.
    - `manual_override` — increments `human_intervention_score`, optionally records notes in `backlog.json`, marks the slice `done`, and advances.
- Press `Ctrl+C` at any prompt or during execution to pause safely; progress is persisted in `orchestrator/checkpoints.db`.
- Telemetry (cumulative totals and per-step `step_delta` since the last HITL gate: `llm_calls`, `input_tokens`, `output_tokens`, active `duration_minutes` / `active_seconds` excluding HITL and overnight quota pauses, plus `wall_clock_minutes` and `human_intervention_score`) is printed at every HITL gate and saved to `orchestrator/runs/<thread_id>_metrics.json`.

### Feedback input

A long feedback text with special characters (e.g. Czech diacritics) may not fit into the terminal buffer when pasting.

To prevent this, when the orchestrator asks for feedback, the script opens a paste window, which needs Tkinter.

- Homebrew Python: install the Tk package that matches your Python version, for example `brew install python-tk@3.11` for Python 3.11. Check the version with `python3 --version`.
- python.org installer: Tkinter is included.
- Without Tkinter: save the notes in `feedback.txt` next to `run.py`. The script will read that file directly. Or paste the text directly (only very short feedback)

### Resuming After Free-Tier Quota Limits or Crashes

If a run stops mid-execution (for example, after exhausting daily Gemini RPD quota), simply re-run with the **exact same `--thread-id`**:

```bash
orchestrator/.venv/bin/python orchestrator/run.py --thread-id mvp-project
```

`run.py` inspects `graph.get_state(config)`:

- If paused at an `interrupt()`, it displays the payload and resumes with `Command(resume=...)`.
- If pending next nodes remain from an interrupted/crashed run, it invokes `graph.invoke(None, config)` to resume directly from the exact failed node without regenerating `backlog.json`.

## Verification (Mocked Unit Tests)

Run the automated pytest suite (uses mocked LLMs and 0 real Gemini API calls):

```bash
orchestrator/.venv/bin/python -m pytest orchestrator/tests -v
```

App-level CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs automatically on `main` and `dev` pushes/PRs (`ruff check .` + `pytest --cov=app --cov-branch` in `backend/`, and `npm test` in `frontend/`).
