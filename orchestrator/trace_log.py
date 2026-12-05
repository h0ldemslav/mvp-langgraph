"""Live console and file trace logging for orchestrator nodes, tools, and Gemini API responses."""

from __future__ import annotations

import re
import time
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

from config import extract_token_usage

_TRACE_LOG_PATH: ContextVar[Path | None] = ContextVar("orchestrator_trace_log_path", default=None)
_TRACE_HANDLER: ContextVar[Any] = ContextVar("orchestrator_trace_handler", default=None)
_HTTP_CODE_RE = re.compile(r"\b(400|401|403|404|408|429|500|502|503|504)\b")


def trace_log_path(runs_dir: Path, thread_id: str) -> Path:
    safe_thread = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in thread_id)
    return runs_dir / f"{safe_thread}_trace.log"


def set_active_trace_log(path: Path | None, handler: Any = None) -> tuple[Any, Any]:
    """Bind a trace log file path and callback handler for the current execution context."""
    return _TRACE_LOG_PATH.set(path), _TRACE_HANDLER.set(handler)


def reset_active_trace_log(tokens: tuple[Any, Any]) -> None:
    path_tok, handler_tok = tokens
    _TRACE_LOG_PATH.reset(path_tok)
    _TRACE_HANDLER.reset(handler_tok)


def get_active_trace_handler() -> Any:
    return _TRACE_HANDLER.get()


def trace(message: str, *, log_path: Path | None = None) -> None:
    """Print timestamped trace line to stdout and append to the active trace log file."""
    now = datetime.now()
    console_line = f"[{now.strftime('%H:%M:%S')}] {message}"
    print(console_line, flush=True)

    target = log_path or _TRACE_LOG_PATH.get()
    if target is not None:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            file_line = f"[{now.strftime('%Y-%m-%d %H:%M:%S')}] {message}\n"
            with target.open("a", encoding="utf-8") as fh:
                fh.write(file_line)
        except Exception:
            pass


def _extract_model_name(serialized: dict[str, Any], kwargs: dict[str, Any]) -> str:
    inv_params = kwargs.get("invocation_params") or {}
    model = (
        inv_params.get("model")
        or inv_params.get("model_name")
        or (serialized.get("kwargs") or {}).get("model")
        or (serialized.get("kwargs") or {}).get("model_name")
    )
    if model:
        return str(model)
    id_parts = serialized.get("id") or []
    return str(id_parts[-1]) if id_parts else "llm"


def _extract_error_status(exc: BaseException) -> str:
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if isinstance(status_code, int):
        return f"HTTP {status_code}"
    response = getattr(exc, "response", None)
    resp_status = getattr(response, "status_code", None)
    if isinstance(resp_status, int):
        return f"HTTP {resp_status}"
    match = _HTTP_CODE_RE.search(str(exc))
    if match:
        return f"HTTP {match.group(1)}"
    return "ERR"


def _extract_response_details(response: LLMResult) -> tuple[str, str, str, int, int]:
    """Return (http_status, finish_reason, model_name, input_tokens, output_tokens)."""
    llm_out = response.llm_output or {}
    raw_status = llm_out.get("status_code") or llm_out.get("http_status")
    http_status = f"HTTP {raw_status}" if raw_status else "HTTP 200 OK"
    finish_reason = "-"
    model_name = str(llm_out.get("model_name") or "")
    in_tok = 0
    out_tok = 0

    for gen_list in response.generations:
        for gen in gen_list:
            gen_info = getattr(gen, "generation_info", None) or {}
            if gen_info.get("finish_reason"):
                finish_reason = str(gen_info["finish_reason"])
            msg = getattr(gen, "message", None)
            if msg is not None:
                resp_meta = getattr(msg, "response_metadata", None) or {}
                if not model_name and resp_meta.get("model_name"):
                    model_name = str(resp_meta["model_name"])
                if finish_reason == "-" and resp_meta.get("finish_reason"):
                    finish_reason = str(resp_meta["finish_reason"])
                g_in, g_out = extract_token_usage(getattr(msg, "usage_metadata", None))
                in_tok += g_in
                out_tok += g_out

    return http_status, finish_reason, model_name or "llm", in_tok, out_tok


def _format_tool_input(tool_name: str, input_str: str) -> str:
    compact = " ".join(input_str.split())
    if tool_name == "write_file" and "file_path" in compact:
        match = re.search(r"['\"]file_path['\"]\s*:\s*['\"]([^'\"]+)['\"]", compact)
        if match:
            return f"file_path={match.group(1)!r} (payload_chars={len(input_str)})"
    if len(compact) > 160:
        return compact[:157] + "..."
    return compact


class TraceCallbackHandler(BaseCallbackHandler):
    """Stream LLM API responses/statuses and tool calls to trace log."""

    def __init__(self, log_path: Path | None = None) -> None:
        super().__init__()
        self.log_path = log_path
        self._llm_starts: dict[UUID, tuple[float, str]] = {}
        self._tool_starts: dict[UUID, tuple[float, str]] = {}

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: Any,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        model = _extract_model_name(serialized, kwargs)
        self._llm_starts[run_id] = (time.monotonic(), model)
        trace(f"[LLM ->] model={model}", log_path=self.log_path)

    def on_llm_start(
        self,
        serialized: dict[str, Any],
        prompts: list[str],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        if run_id not in self._llm_starts:
            model = _extract_model_name(serialized, kwargs)
            self._llm_starts[run_id] = (time.monotonic(), model)
            trace(f"[LLM ->] model={model}", log_path=self.log_path)

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        t0, started_model = self._llm_starts.pop(run_id, (time.monotonic(), "llm"))
        elapsed = round(time.monotonic() - t0, 2)
        http_status, finish_reason, resp_model, in_tok, out_tok = _extract_response_details(response)
        model = resp_model if resp_model != "llm" else started_model
        trace(
            f"[LLM <-] model={model} | status={http_status} | finish={finish_reason} | "
            f"{elapsed}s | in={in_tok} | out={out_tok}",
            log_path=self.log_path,
        )

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        t0, model = self._llm_starts.pop(run_id, (time.monotonic(), "llm"))
        elapsed = round(time.monotonic() - t0, 2)
        status = _extract_error_status(error)
        err_preview = " ".join(str(error).split())[:220]
        trace(
            f"[LLM ERR] model={model} | status={status} | {elapsed}s | {type(error).__name__}: {err_preview}",
            log_path=self.log_path,
        )

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        name = str(serialized.get("name") or "tool")
        self._tool_starts[run_id] = (time.monotonic(), name)
        trace(f"[TOOL ->] {name}({_format_tool_input(name, input_str)})", log_path=self.log_path)

    def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        t0, name = self._tool_starts.pop(run_id, (time.monotonic(), "tool"))
        elapsed = round(time.monotonic() - t0, 2)
        raw = str(getattr(output, "content", output))
        preview = " ".join(raw.split())[:160]
        trace(f"[TOOL <-] {name} ({elapsed}s): {preview}", log_path=self.log_path)

    def on_tool_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        t0, name = self._tool_starts.pop(run_id, (time.monotonic(), "tool"))
        elapsed = round(time.monotonic() - t0, 2)
        trace(f"[TOOL ERR] {name} ({elapsed}s): {type(error).__name__}: {error}", log_path=self.log_path)
