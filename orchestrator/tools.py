from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from langchain_core.tools import BaseTool, tool

from config import REPO_ROOT

IGNORED_DIRS = frozenset({".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", "dist"})
SKIPPED_CONTEXT_FILES = frozenset({"package-lock.json", ".gitignore"})
SENSITIVE_READ_SEGMENTS = frozenset(
    {".git", ".venv", "node_modules", "__pycache__", "orchestrator",}
)
FORBIDDEN_WRITE_SEGMENTS = frozenset(
    {
        ".git",
        ".github",
        ".venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        "orchestrator",
        "specs",
    }
)
FORBIDDEN_WRITE_FILES = frozenset(
    {
        "backlog.json",
        "checkpoints.db",
        "checkpoints.db-wal",
        "checkpoints.db-shm",
        "frontend/package.json",
        "frontend/package-lock.json",
        "backend/requirements.txt",
    }
)
WORKER_WRITE_ROOT_DIRS = frozenset({"backend", "frontend", "docs"})
WORKER_WRITE_ROOT_FILES = frozenset({"docker-compose.yml", "docker-compose.yaml"})
MAX_READ_CHARS = 32000


def _is_env_secret(part: str, *, allow_example: bool) -> bool:
    if part == ".env":
        return True
    if part.startswith(".env."):
        return not (allow_example and part == ".env.example")
    return False


def _validate_relative_path(
    raw_path: str,
    repo_root: Path,
    *,
    allow_env_example: bool = True,
    block_internal_read_dirs: bool = False,
) -> tuple[Path | None, str]:
    """Validate that raw_path is relative, has no '..' traversal, and resolves inside repo_root."""
    if not raw_path or not raw_path.strip():
        return None, "Error: File path must not be empty."
    if "\x00" in raw_path:
        return None, "Error: Invalid null byte in file path."

    normalized = raw_path.strip().replace("\\", "/")
    if normalized.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", normalized):
        return None, f"Error: Absolute or drive paths are not allowed ('{raw_path}'). Use a relative path."

    candidate = Path(normalized)
    if candidate.is_absolute():
        return None, f"Error: Absolute paths are not allowed ('{raw_path}'). Use a relative path."
    if ".." in candidate.parts:
        return None, f"Error: Path traversal ('..') is blocked for '{raw_path}'."
    if "*" in normalized or "?" in normalized:
        return None, f"Error: Wildcard characters are not allowed in path '{raw_path}'."

    root = repo_root.resolve()
    unvalidated = root / candidate
    if unvalidated.is_symlink():
        return None, f"Error: Direct symlink targets are blocked ('{raw_path}')."

    resolved = unvalidated.resolve()
    if not resolved.is_relative_to(root):
        return None, f"Error: Path '{raw_path}' escapes the repository root."

    rel = resolved.relative_to(root)
    for part in rel.parts:
        if part == ".git" or _is_env_secret(part, allow_example=allow_env_example):
            return None, f"Error: Access to sensitive path '{raw_path}' is blocked."
        if block_internal_read_dirs and part in SENSITIVE_READ_SEGMENTS:
            return None, f"Error: Access to internal path '{raw_path}' is blocked."

    return resolved, ""


def _is_directory_rule(allowed_entry: str, resolved_allowed: Path) -> bool:
    cleaned = allowed_entry.strip().replace("\\", "/")
    if cleaned.endswith("/"):
        return True
    if resolved_allowed.exists() and resolved_allowed.is_dir():
        return True
    return "." not in resolved_allowed.name


def _is_within_worker_write_ceiling(rel: Path) -> bool:
    if not rel.parts:
        return False
    if any(part in FORBIDDEN_WRITE_SEGMENTS or _is_env_secret(part, allow_example=False) for part in rel.parts):
        return False
    rel_posix = rel.as_posix()
    if rel.name in FORBIDDEN_WRITE_FILES or rel_posix in FORBIDDEN_WRITE_FILES:
        return False
    if rel_posix == "backend/app/tests" or rel_posix.startswith("backend/app/tests/"):
        return False
    if rel_posix in WORKER_WRITE_ROOT_FILES:
        return True
    return len(rel.parts) >= 2 and rel.parts[0] in WORKER_WRITE_ROOT_DIRS


def sanitize_allowed_paths(allowed_paths: list[str], repo_root: Path | None = None) -> list[str]:
    """Filter out overly broad or unsafe allowed_paths entries from LLM planning output."""
    root = (repo_root or REPO_ROOT).resolve()
    cleaned: list[str] = []
    for entry in allowed_paths:
        resolved, _ = _validate_relative_path(entry, root, allow_env_example=False)
        if resolved is None or resolved == root:
            continue
        rel = resolved.relative_to(root)
        # Allow directory entries like 'backend/' or 'backend/app/auth/' and files inside worker ceiling
        rel_parts = rel.parts
        if not rel_parts or rel_parts[0] in FORBIDDEN_WRITE_SEGMENTS:
            continue
        if rel_parts[0] not in WORKER_WRITE_ROOT_DIRS and rel.as_posix() not in WORKER_WRITE_ROOT_FILES:
            continue
        cleaned.append(entry.strip().replace("\\", "/"))
    return cleaned


def is_path_allowed(
    file_path: str,
    allowed_paths: list[str],
    repo_root: Path | None = None,
) -> tuple[bool, str]:
    """Check whether file_path is safe, within worker write roots, and permitted by active allowed_paths."""
    root = (repo_root or REPO_ROOT).resolve()
    resolved_target, err = _validate_relative_path(
        file_path,
        root,
        allow_env_example=False,
    )
    if resolved_target is None:
        return False, err

    rel_target = resolved_target.relative_to(root)
    if not _is_within_worker_write_ceiling(rel_target):
        if rel_target.as_posix() == "backend/app/tests" or rel_target.as_posix().startswith("backend/app/tests/"):
            return (
                False,
                "Permission denied: write backend pytest tests under 'backend/tests/', not 'backend/app/tests/' "
                "(pyproject.toml configures testpaths=['tests']).",
            )
        return (
            False,
            f"Permission denied: '{file_path}' is outside allowed repository write roots "
            "(backend/, frontend/, docs/, docker-compose.yml).",
        )

    if not allowed_paths:
        return False, f"Permission denied: active slice has no allowed_paths for '{file_path}'."

    for entry in allowed_paths:
        resolved_allowed, _ = _validate_relative_path(entry, root, allow_env_example=False)
        if resolved_allowed is None or resolved_allowed == root:
            continue
        if resolved_target == resolved_allowed:
            return True, ""
        if _is_directory_rule(entry, resolved_allowed) and resolved_target.is_relative_to(
            resolved_allowed
        ):
            return True, ""

    return (
        False,
        f"Permission denied: writing to '{file_path}' is outside active slice allowed_paths "
        f"({', '.join(allowed_paths)}).",
    )


def read_repo_file(file_path: str, repo_root: Path | None = None) -> str:
    """Read a UTF-8 file safely within repo_root (blocking internal orchestrator/secret files)."""
    root = (repo_root or REPO_ROOT).resolve()
    target, err = _validate_relative_path(
        file_path,
        root,
        allow_env_example=True,
        block_internal_read_dirs=True,
    )
    if target is None:
        return err
    if not target.exists() or not target.is_file():
        return f"Error: File '{file_path}' does not exist."
    try:
        text = target.read_text(encoding="utf-8")
        if len(text) > MAX_READ_CHARS:
            return text[:MAX_READ_CHARS] + "\n... [truncated]"
        return text
    except Exception as exc:
        return f"Error reading file '{file_path}': {exc}"


def write_slice_file(
    file_path: str,
    content: str,
    allowed_paths: list[str],
    repo_root: Path | None = None,
) -> str:
    """Write a file only if file_path passes safety checks and matches active allowed_paths."""
    root = (repo_root or REPO_ROOT).resolve()
    allowed, err = is_path_allowed(file_path, allowed_paths, repo_root=root)
    if not allowed:
        return err

    target = (root / file_path.strip().replace("\\", "/")).resolve()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        rel = target.relative_to(root).as_posix()
        return f"OK: Wrote '{rel}' ({len(content)} chars)."
    except Exception as exc:
        return f"Error writing file '{file_path}': {exc}"


def list_repo_directory(dir_path: str = ".", repo_root: Path | None = None) -> str:
    """List files and directories inside dir_path within repo_root."""
    root = (repo_root or REPO_ROOT).resolve()
    normalized = dir_path.strip() or "."
    if normalized == ".":
        target = root
    else:
        target, err = _validate_relative_path(
            normalized,
            root,
            allow_env_example=True,
            block_internal_read_dirs=True,
        )
        if target is None:
            return err

    if not target.exists() or not target.is_dir():
        return f"Error: Directory '{dir_path}' does not exist."

    entries: list[str] = []
    for item in sorted(target.rglob("*")):
        rel = item.relative_to(root)
        if any(
            part in IGNORED_DIRS
            or part in SENSITIVE_READ_SEGMENTS
            or _is_env_secret(part, allow_example=True)
            for part in rel.parts
        ):
            continue
        prefix = "[DIR] " if item.is_dir() else "[FILE]"
        entries.append(f"{prefix} {rel.as_posix()}")

    return "\n".join(entries) if entries else "Directory is empty."


def make_worker_tools(
    allowed_paths: list[str],
    repo_root: Path | None = None,
) -> list[BaseTool]:
    """Create read/list/write tools for fullstack_worker bound to the active slice's allowed_paths."""
    root = (repo_root or REPO_ROOT).resolve()
    scoped_allowed = list(allowed_paths)
    identical_write_counts: dict[str, int] = {}

    @tool
    def read_file(file_path: str) -> str:
        """Read a file from the repository using a relative path (read-only access to shared files)."""
        return read_repo_file(file_path, repo_root=root)

    @tool
    def list_directory(dir_path: str = ".") -> str:
        """List files and directories under a relative path inside the repository."""
        return list_repo_directory(dir_path, repo_root=root)

    @tool
    def write_file(file_path: str, content: str) -> str:
        """Write UTF-8 content to a file strictly inside the active slice's allowed_paths."""
        allowed, err = is_path_allowed(file_path, scoped_allowed, repo_root=root)
        if not allowed:
            return err

        target = (root / file_path.strip().replace("\\", "/")).resolve()
        if target.exists() and target.is_file():
            try:
                if target.read_text(encoding="utf-8") == content:
                    rel = target.relative_to(root).as_posix()
                    count = identical_write_counts.get(rel, 0) + 1
                    identical_write_counts[rel] = count
                    return (
                        f"NO-OP: '{rel}' already has this exact content on disk (repeat #{count}). "
                        "Do NOT call write_file on this file again. Move to another file or stop "
                        "calling tools and summarize your changes so tests can run."
                    )
            except Exception:
                pass

        return write_slice_file(file_path, content, scoped_allowed, repo_root=root)

    return [read_file, list_directory, write_file]


def _context_file_sort_key(rel: Path) -> tuple[int, str]:
    """Prioritize application source and tests over migrations/config when building LLM context."""
    posix = rel.as_posix()
    if "/app/" in f"/{posix}" or "/src/" in f"/{posix}":
        priority = 0
    elif "/tests/" in f"/{posix}":
        priority = 1
    elif rel.name in {"package.json", "requirements.txt", "docker-compose.yml"}:
        priority = 2
    elif "alembic" in rel.parts:
        priority = 4
    else:
        priority = 3
    return (priority, posix)


def _collect_entry_files(entry: str, root: Path) -> list[tuple[str, str]]:
    resolved_entry, _ = _validate_relative_path(entry, root, allow_env_example=False)
    if resolved_entry is None or not resolved_entry.exists():
        return []

    candidates = (
        [resolved_entry]
        if resolved_entry.is_file()
        else sorted(
            (p for p in resolved_entry.rglob("*") if p.is_file()),
            key=lambda p: _context_file_sort_key(p.relative_to(root)),
        )
    )
    items: list[tuple[str, str]] = []
    for file_path in candidates:
        rel = file_path.relative_to(root)
        if rel.name in SKIPPED_CONTEXT_FILES or any(
            part in IGNORED_DIRS
            or part in FORBIDDEN_WRITE_SEGMENTS
            or _is_env_secret(part, allow_example=False)
            for part in rel.parts
        ):
            continue
        try:
            items.append((rel.as_posix(), file_path.read_text(encoding="utf-8")))
        except Exception:
            continue
    return items


def load_slice_files(
    allowed_paths: list[str],
    repo_root: Path | None = None,
    max_chars: int = 60000,
) -> dict[str, str]:
    """Read existing files inside allowed_paths fairly across entries up to max_chars."""
    root = (repo_root or REPO_ROOT).resolve()
    if not allowed_paths or max_chars <= 0:
        return {}

    per_entry_items = [_collect_entry_files(entry, root) for entry in allowed_paths]
    non_empty = [items for items in per_entry_items if items]
    if not non_empty:
        return {}

    collected: dict[str, str] = {}
    used_chars = 0
    per_entry_cap = max(4000, max_chars // len(non_empty))
    leftovers: list[tuple[str, str]] = []

    # Pass 1: give each allowed_paths root a fair share so large backend/ dirs don't starve frontend/.
    for items in non_empty:
        entry_used = 0
        for idx, (rel_str, text) in enumerate(items):
            if rel_str in collected:
                continue
            if used_chars + len(text) > max_chars or entry_used + len(text) > per_entry_cap:
                leftovers.extend(items[idx:])
                break
            collected[rel_str] = text
            used_chars += len(text)
            entry_used += len(text)

    # Pass 2: fill any remaining global budget with leftover files.
    for rel_str, text in leftovers:
        if rel_str in collected:
            continue
        if used_chars + len(text) > max_chars:
            remaining = max(0, max_chars - used_chars)
            if remaining > 200:
                collected[rel_str] = text[:remaining] + "\n... [truncated]"
                used_chars = max_chars
            break
        collected[rel_str] = text
        used_chars += len(text)

    return collected


def _collect_refs(node: Any, seen: set[str]) -> None:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/"):
            seen.add(ref)
        for val in node.values():
            _collect_refs(val, seen)
    elif isinstance(node, list):
        for item in node:
            _collect_refs(item, seen)


def _normalize_endpoint_path(endpoint: str) -> str:
    text = endpoint.strip()
    if " " in text:
        parts = text.split(None, 1)
        if parts[0].upper() in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}:
            text = parts[1].strip()
    if text.startswith("/api/v1"):
        text = text[len("/api/v1") :]
    return text or "/"


def extract_openapi_excerpt(
    openapi_path: Path,
    api_endpoints: list[str],
    max_chars: int = 16000,
) -> str:
    """Extract only relevant OpenAPI paths and transitively referenced component definitions."""
    if not openapi_path.exists():
        return "openAPI.yaml not found."

    raw_text = openapi_path.read_text(encoding="utf-8")
    try:
        spec = yaml.safe_load(raw_text)
    except Exception:
        return raw_text[:max_chars]

    if not isinstance(spec, dict):
        return raw_text[:max_chars]

    paths: dict[str, Any] = spec.get("paths") or {}
    targets = [_normalize_endpoint_path(ep) for ep in api_endpoints]

    selected_paths: dict[str, Any] = {}
    for path_key, path_item in paths.items():
        if not targets:
            selected_paths[path_key] = path_item
            continue
        for target in targets:
            if (
                path_key == target
                or path_key.startswith(target.rstrip("/") + "/")
                or target in path_key
            ):
                selected_paths[path_key] = path_item
                break

    if not selected_paths and paths:
        selected_paths = {k: {"summary": "path exists in full openAPI.yaml"} for k in list(paths)[:15]}

    components = spec.get("components") or {}
    selected_components: dict[str, dict[str, Any]] = {}
    pending_refs: set[str] = set()
    _collect_refs(selected_paths, pending_refs)
    processed_refs: set[str] = set()

    while pending_refs:
        ref = pending_refs.pop()
        if ref in processed_refs:
            continue
        processed_refs.add(ref)
        parts = ref.removeprefix("#/components/").split("/", 1)
        if len(parts) != 2:
            continue
        section, name = parts
        section_data = components.get(section)
        if isinstance(section_data, dict) and name in section_data:
            selected_components.setdefault(section, {})[name] = section_data[name]
            _collect_refs(section_data[name], pending_refs)

    excerpt_obj: dict[str, Any] = {
        "openapi": spec.get("openapi", "3.1.0"),
        "info": spec.get("info", {}),
        "servers": spec.get("servers", []),
        "security": spec.get("security", []),
        "paths": selected_paths,
    }
    if selected_components:
        excerpt_obj["components"] = selected_components

    rendered = yaml.safe_dump(excerpt_obj, sort_keys=False, allow_unicode=True)
    if len(rendered) > max_chars:
        return rendered[:max_chars] + "\n# ... [truncated]"
    return rendered
