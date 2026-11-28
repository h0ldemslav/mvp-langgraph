from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import AIMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.types import RetryPolicy

ORCHESTRATOR_DIR = Path(__file__).resolve().parent
REPO_ROOT = ORCHESTRATOR_DIR.parent


def _load_env_files() -> None:
    """Load .env from orchestrator/ and repository root without overriding process env."""
    load_dotenv(ORCHESTRATOR_DIR / ".env", override=False)
    load_dotenv(REPO_ROOT / ".env", override=False)


_load_env_files()


def resolve_specs_dir(repo_root: Path = REPO_ROOT) -> Path:
    """Return the specs directory, preferring specs/ and falling back to semester-project-copy/."""
    specs = repo_root / "specs"
    if (specs / "user-stories.md").exists() and (specs / "openAPI.yaml").exists():
        return specs
    fallback = repo_root / "semester-project-copy"
    if fallback.exists():
        return fallback
    return specs


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the hierarchical orchestrator."""

    repo_root: Path
    specs_dir: Path
    backlog_path: Path
    checkpoint_db_path: Path
    runs_dir: Path
    team_lead_model: str
    qa_model: str
    worker_model: str
    max_test_fix_attempts: int
    max_qa_cycles: int
    requests_per_second: float
    test_command: str | None
    temperature: float


def get_settings(
    *,
    repo_root: Path | None = None,
    backlog_path: Path | None = None,
    checkpoint_db_path: Path | None = None,
    runs_dir: Path | None = None,
) -> Settings:
    """Build Settings from environment variables and optional path overrides."""
    root = (repo_root or REPO_ROOT).resolve()
    specs = resolve_specs_dir(root)
    return Settings(
        repo_root=root,
        specs_dir=specs,
        backlog_path=(backlog_path or root / "backlog.json").resolve(),
        checkpoint_db_path=(checkpoint_db_path or ORCHESTRATOR_DIR / "checkpoints.db").resolve(),
        runs_dir=(runs_dir or ORCHESTRATOR_DIR / "runs").resolve(),
        team_lead_model=os.getenv("TEAM_LEAD_MODEL", "gemini-3.8-flash"),
        qa_model=os.getenv("QA_MODEL", "gemini-3.8-flash"),
        worker_model=os.getenv("WORKER_MODEL", "gemini-3.5-flash-lite"),
        max_test_fix_attempts=int(os.getenv("MAX_TEST_FIX_ATTEMPTS", "3")),
        max_qa_cycles=int(os.getenv("MAX_QA_CYCLES", "3")),
        requests_per_second=float(os.getenv("REQUESTS_PER_SECOND", "0.2")),
        test_command=os.getenv("TEST_COMMAND") or None,
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
    )


def extract_token_usage(usage_metadata: Any) -> tuple[int, int]:
    """Safely extract (input_tokens, output_tokens) from LangChain usage_metadata."""
    if not usage_metadata:
        return 0, 0
    if isinstance(usage_metadata, dict):
        return (
            int(usage_metadata.get("input_tokens", 0) or 0),
            int(usage_metadata.get("output_tokens", 0) or 0),
        )
    return (
        int(getattr(usage_metadata, "input_tokens", 0) or 0),
        int(getattr(usage_metadata, "output_tokens", 0) or 0),
    )


def summarize_agent_messages_usage(messages: list[Any]) -> tuple[int, int, int]:
    """Sum (input_tokens, output_tokens, llm_calls) across AIMessage objects."""
    in_tokens = 0
    out_tokens = 0
    calls = 0
    for msg in messages:
        if isinstance(msg, AIMessage):
            calls += 1
            msg_in, msg_out = extract_token_usage(getattr(msg, "usage_metadata", None))
            in_tokens += msg_in
            out_tokens += msg_out
    return in_tokens, out_tokens, calls


def invoke_structured_with_usage(llm: Any, schema: Any, prompt: Any) -> tuple[Any, int, int, int]:
    """Invoke structured LLM output and return (parsed, input_tokens, output_tokens, llm_calls)."""
    try:
        structured_llm = llm.with_structured_output(schema, include_raw=True)
    except TypeError:
        structured_llm = llm.with_structured_output(schema)

    result = structured_llm.invoke(prompt)
    if isinstance(result, dict) and "parsed" in result:
        parsed = result["parsed"]
        raw = result.get("raw")
        in_tok, out_tok = extract_token_usage(getattr(raw, "usage_metadata", None))
        return parsed, in_tok, out_tok, 1

    in_tok, out_tok = extract_token_usage(getattr(result, "usage_metadata", None))
    return result, in_tok, out_tok, 1


@lru_cache(maxsize=8)
def get_rate_limiter(requests_per_second: float) -> InMemoryRateLimiter:
    """Return a shared InMemoryRateLimiter to prevent RPM bursts under Gemini free tier."""
    return InMemoryRateLimiter(
        requests_per_second=requests_per_second,
        check_every_n_seconds=0.5,
        max_bucket_size=1,
    )


def build_gemini_llm(
    model: str,
    *,
    settings: Settings | None = None,
    temperature: float | None = None,
) -> ChatGoogleGenerativeAI:
    """Instantiate a rate-limited ChatGoogleGenerativeAI client."""
    cfg = settings or get_settings()
    rate_limiter = get_rate_limiter(cfg.requests_per_second)
    return ChatGoogleGenerativeAI(
        model=model,
        temperature=cfg.temperature if temperature is None else temperature,
        rate_limiter=rate_limiter,
    )


def get_team_lead_llm(settings: Settings | None = None) -> ChatGoogleGenerativeAI:
    cfg = settings or get_settings()
    return build_gemini_llm(cfg.team_lead_model, settings=cfg)


def get_qa_llm(settings: Settings | None = None) -> ChatGoogleGenerativeAI:
    cfg = settings or get_settings()
    return build_gemini_llm(cfg.qa_model, settings=cfg)


def get_worker_llm(settings: Settings | None = None) -> ChatGoogleGenerativeAI:
    cfg = settings or get_settings()
    return build_gemini_llm(cfg.worker_model, settings=cfg)


def is_retryable_llm_error(exc: Exception) -> bool:
    """Retry transient 429 RESOURCE_EXHAUSTED, 5xx, and network errors; never retry logic bugs."""
    if isinstance(
        exc,
        (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            ImportError,
            SyntaxError,
            AssertionError,
        ),
    ):
        return False

    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if isinstance(status_code, int) and (status_code == 429 or 500 <= status_code < 600):
        return True

    response = getattr(exc, "response", None)
    resp_status = getattr(response, "status_code", None)
    if isinstance(resp_status, int) and (resp_status == 429 or 500 <= resp_status < 600):
        return True

    if isinstance(exc, (ConnectionError, TimeoutError)):
        return True

    message = str(exc).upper()
    transient_markers = (
        "429",
        "RESOURCE_EXHAUSTED",
        "RATE LIMIT",
        "QUOTA",
        "503",
        "502",
        "500",
        "504",
        "UNAVAILABLE",
        "DEADLINE_EXCEEDED",
        "TIMEOUT",
        "CONNECTION",
    )
    return any(marker in message for marker in transient_markers)


LLM_RETRY_POLICY = RetryPolicy(
    initial_interval=2.0,
    backoff_factor=2.0,
    max_interval=60.0,
    max_attempts=4,
    jitter=True,
    retry_on=is_retryable_llm_error,
)
