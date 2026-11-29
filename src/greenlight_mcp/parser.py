from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .models import ChoreItem

MAX_FILE_BYTES = 1_048_576  # 1 MiB safety limit against memory exhaustion
MAX_CHORES_PER_BATCH = 500
ALLOWED_EXTENSIONS = {".csv", ".json"}

# Map common header variations to standard ChoreItem fields
COLUMN_MAPPINGS: dict[str, str] = {
    # Title
    "title": "title",
    "chore": "title",
    "chore_name": "title",
    "chore_title": "title",
    "task": "title",
    "task_name": "title",
    "name": "title",
    "item": "title",
    # Description
    "description": "description",
    "desc": "description",
    "details": "description",
    "notes": "description",
    "instructions": "description",
    "comment": "description",
    # Amount / Reward
    "amount": "amount",
    "reward": "amount",
    "payout": "amount",
    "price": "amount",
    "cost": "amount",
    "allowance": "amount",
    "value": "amount",
    "pay": "amount",
    # Frequency
    "frequency": "frequency",
    "freq": "frequency",
    "recurrence": "frequency",
    "repeat": "frequency",
    "schedule": "frequency",
    # Chore Type / Earnings Classification (kept distinct from frequency!)
    "type": "chore_type",
    "chore_type": "chore_type",
    "payment_type": "chore_type",
    "category": "chore_type",
    # Days
    "days": "days",
    "day": "days",
    "days_of_week": "days",
    "schedule_days": "days",
    "weekdays": "days",
    # Due Date
    "due_date": "due_date",
    "due": "due_date",
    "date": "due_date",
    "deadline": "due_date",
    # Child identifier
    "child": "child_name",
    "child_name": "child_name",
    "kid": "child_name",
    "kid_name": "child_name",
    "assignee": "child_name",
    "assigned_to": "child_name",
    "child_id": "child_id",
    "kid_id": "child_id",
    # Photo requirement
    "requires_photo": "requires_photo",
    "photo": "requires_photo",
    "photo_required": "requires_photo",
    "needs_photo": "requires_photo",
}


def normalize_key(key: str) -> str:
    """Normalize string key by lowercasing, stripping, and replacing spaces/hyphens with underscores."""
    clean = key.strip().lower().replace(" ", "_").replace("-", "_")
    return COLUMN_MAPPINGS.get(clean, clean)


def _get_allowed_roots() -> list[Path]:
    """Return canonical directory roots allowed for sandboxed MCP file operations."""
    raw = os.getenv("GREENLIGHT_ALLOWED_DIRS", "").strip()
    if not raw:
        return [Path.cwd().resolve()]
    roots: list[Path] = []
    for part in raw.split(os.pathsep):
        cleaned = part.strip()
        if cleaned:
            roots.append(Path(cleaned).expanduser().resolve())
    return roots or [Path.cwd().resolve()]


def validate_safe_file_path(
    file_path: str | Path,
    *,
    enforce_sandbox: bool = False,
    allowed_extensions: set[str] | None = None,
) -> Path:
    """Validate file path extension, dotfile restrictions, size, and optional directory confinement."""
    raw_path = Path(file_path).expanduser()

    # Block hidden dotfiles or hidden directory traversal segments (e.g. .env, .ssh, .aws, .git)
    for part in raw_path.parts:
        if part.startswith(".") and part not in (".", ".."):
            raise PermissionError(f"Access to hidden files or directories is prohibited: '{part}'")

    resolved = raw_path.resolve()

    for part in resolved.parts:
        if part.startswith("."):
            raise PermissionError(f"Access to hidden files or directories is prohibited: '{part}'")

    if enforce_sandbox:
        allowed_roots = _get_allowed_roots()
        if not any(resolved.is_relative_to(root) for root in allowed_roots):
            raise PermissionError(
                "File path is outside allowed directories. "
                "Place chore files in the active workspace or configure GREENLIGHT_ALLOWED_DIRS."
            )

    exts = allowed_extensions if allowed_extensions is not None else ALLOWED_EXTENSIONS
    if resolved.suffix.lower() not in exts:
        allowed_str = ", ".join(sorted(exts))
        raise ValueError(
            f"Unsupported file extension '{resolved.suffix}'. Allowed extensions: {allowed_str}"
        )

    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"Chore file not found: {file_path}")

    size = resolved.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(f"Chore file exceeds maximum allowed size ({MAX_FILE_BYTES} bytes).")

    return resolved


def _sanitize_validation_error(err: Exception) -> str:
    """Format validation error cleanly without echoing raw untrusted file lines."""
    if isinstance(err, ValidationError):
        parts: list[str] = []
        for item in err.errors():
            loc = ".".join(str(x) for x in item.get("loc", ()))
            msg = item.get("msg", "Invalid value")
            parts.append(f"{loc}: {msg}" if loc else msg)
        return "; ".join(parts)[:240]
    msg = str(err).splitlines()[0] if str(err) else "Validation error"
    return msg[:240]


def parse_csv_content(content: str) -> tuple[list[ChoreItem], list[dict[str, Any]]]:
    """Parse CSV text content into a list of ChoreItems and sanitized errors."""
    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError(f"CSV content exceeds maximum allowed size ({MAX_FILE_BYTES} bytes).")

    chores: list[ChoreItem] = []
    errors: list[dict[str, Any]] = []

    stripped = content.strip()
    if not stripped:
        return [], [{"row": 0, "error": "CSV content is empty."}]

    f = io.StringIO(stripped)
    try:
        sample = stripped[:1024]
        delimiter = ","
        if "\t" in sample and "," not in sample:
            delimiter = "\t"
        elif ";" in sample and "," not in sample:
            delimiter = ";"
        reader = csv.DictReader(f, delimiter=delimiter)
    except Exception as e:
        return [], [
            {"row": 0, "error": f"Failed to initialize CSV reader: {_sanitize_validation_error(e)}"}
        ]

    for row_idx, row in enumerate(reader, start=2):  # row 1 is header
        if row_idx - 1 > MAX_CHORES_PER_BATCH:
            errors.append(
                {"row": row_idx, "error": f"Batch limit exceeded (max {MAX_CHORES_PER_BATCH} rows)."}
            )
            break

        if not any(v.strip() for v in row.values() if isinstance(v, str) and v):
            continue  # skip empty lines

        normalized_row: dict[str, Any] = {}
        for k, v in row.items():
            if k:
                norm_k = normalize_key(k)
                # Preserve explicit frequency if both 'frequency' and an alias appear
                if norm_k in normalized_row and k.strip().lower() != norm_k:
                    continue
                normalized_row[norm_k] = v.strip() if isinstance(v, str) else v

        if not normalized_row.get("title"):
            errors.append({"row": row_idx, "error": "Missing required field: 'title' (or 'chore'/'task')"})
            continue

        try:
            item = ChoreItem(**normalized_row)
            chores.append(item)
        except Exception as e:
            errors.append({"row": row_idx, "error": _sanitize_validation_error(e)})

    return chores, errors


def parse_json_content(content: str) -> tuple[list[ChoreItem], list[dict[str, Any]]]:
    """Parse JSON string (list of objects, single object, or dict with 'chores' key)."""
    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        raise ValueError(f"JSON content exceeds maximum allowed size ({MAX_FILE_BYTES} bytes).")

    chores: list[ChoreItem] = []
    errors: list[dict[str, Any]] = []

    try:
        data = json.loads(content)
    except Exception as e:
        return [], [{"item": 0, "error": f"Invalid JSON syntax: {_sanitize_validation_error(e)}"}]

    if isinstance(data, dict):
        if "chores" in data and isinstance(data["chores"], list):
            items_list = data["chores"]
        elif "tasks" in data and isinstance(data["tasks"], list):
            items_list = data["tasks"]
        else:
            items_list = [data]
    elif isinstance(data, list):
        items_list = data
    else:
        return [], [{"item": 0, "error": "JSON root must be a list or object containing a 'chores' array."}]

    for idx, item in enumerate(items_list, start=1):
        if idx > MAX_CHORES_PER_BATCH:
            errors.append(
                {"item": idx, "error": f"Batch limit exceeded (max {MAX_CHORES_PER_BATCH} items)."}
            )
            break

        if not isinstance(item, dict):
            errors.append({"item": idx, "error": "Item must be a JSON object"})
            continue

        normalized_item: dict[str, Any] = {}
        for k, v in item.items():
            norm_k = normalize_key(k)
            if norm_k in normalized_item and k.strip().lower() != norm_k:
                continue
            normalized_item[norm_k] = v

        if not normalized_item.get("title"):
            errors.append({"item": idx, "error": "Missing required field: 'title'"})
            continue

        try:
            chore = ChoreItem(**normalized_item)
            chores.append(chore)
        except Exception as e:
            errors.append({"item": idx, "error": _sanitize_validation_error(e)})

    return chores, errors


def parse_chore_file(
    file_path: str | Path,
    *,
    enforce_sandbox: bool = False,
) -> tuple[list[ChoreItem], list[dict[str, Any]]]:
    """Read a validated .csv or .json file from disk and parse into ChoreItems."""
    path = validate_safe_file_path(file_path, enforce_sandbox=enforce_sandbox)
    content = path.read_text(encoding="utf-8-sig")
    ext = path.suffix.lower()

    if ext == ".csv":
        return parse_csv_content(content)
    return parse_json_content(content)
