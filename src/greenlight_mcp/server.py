from __future__ import annotations

import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from .client import GreenlightClient
from .models import ChoreItem
from .parser import _get_allowed_roots, parse_chore_file, parse_csv_content, parse_json_content

# Load environment variables ONLY from an explicit path if configured (prevents CWD .env hijacking)
_explicit_env = os.getenv("GREENLIGHT_ENV_FILE", "").strip()
if _explicit_env:
    load_dotenv(dotenv_path=Path(_explicit_env).expanduser().resolve(), override=False)

# Route all server logs strictly to stderr so stdio JSON-RPC frames are never corrupted
logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger("greenlight_mcp.server")

mcp = MCPServer("greenlight-mcp")

_client: GreenlightClient | None = None
_PROMPT_TAG_RE = re.compile(r"<\s*/?\s*(?:system|important|instruction|tool_call)\b[^>]*>", re.IGNORECASE)


def _tool_kwargs(
    *,
    read_only: bool = False,
    destructive: bool = False,
    idempotent: bool = False,
) -> dict[str, Any]:
    """Build MCP tool decorator kwargs with ToolAnnotations."""
    return {
        "annotations": ToolAnnotations(
            read_only_hint=read_only,
            destructive_hint=destructive,
            idempotent_hint=idempotent,
            open_world_hint=not read_only,
        )
    }


def _neutralize_prompt_markers(text: str | None) -> str:
    """Strip prompt-injection XML/HTML directive tags from untrusted external text returned to LLMs."""
    if not text:
        return ""
    return _PROMPT_TAG_RE.sub("[filtered]", text)


def get_client() -> GreenlightClient:
    global _client
    if _client is None:
        _client = GreenlightClient()
    return _client


@mcp.tool(**_tool_kwargs(read_only=True, destructive=False, idempotent=True))
async def validate_chores_file(file_path: str) -> str:
    """Validate a CSV or JSON chore file without creating chores (dry-run check).

    Args:
        file_path: Path to a .csv or .json chore file within allowed workspace directories.
    """
    try:
        chores, parse_errors = parse_chore_file(file_path, enforce_sandbox=True)
        client = get_client()
        family_members = await client.get_family_members()
        children_summary = [
            {"id": c.id, "name": _neutralize_prompt_markers(c.full_name)} for c in family_members
        ]

        validation_errors = list(parse_errors)
        valid_chores = []

        for chore in chores:
            target = chore.child_id or chore.child_name
            try:
                resolved_id = await client.resolve_child_id(target)
                valid_chores.append(
                    {
                        "title": _neutralize_prompt_markers(chore.title),
                        "description": _neutralize_prompt_markers(chore.description),
                        "amount": f"${chore.amount:.2f}",
                        "frequency": chore.frequency.value,
                        "chore_type": chore.chore_type.value,
                        "days": chore.days,
                        "due_date": chore.due_date,
                        "target_child": target,
                        "resolved_child_id": resolved_id,
                    }
                )
            except Exception as e:
                validation_errors.append(
                    {
                        "chore_title": _neutralize_prompt_markers(chore.title),
                        "target_child": target,
                        "error": str(e),
                    }
                )

        output = {
            "status": "valid" if not validation_errors else "issues_found",
            "file_path": file_path,
            "total_parsed": len(chores),
            "valid_chores_count": len(valid_chores),
            "error_count": len(validation_errors),
            "available_children": children_summary,
            "valid_chores": valid_chores,
            "errors": validation_errors,
        }
        return json.dumps(output, indent=2)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=False, destructive=False, idempotent=False))
async def import_chores_from_file(
    file_path: str,
    default_child_name_or_id: str | None = None,
) -> str:
    """Batch-import chores from a validated CSV or JSON file into Greenlight.

    Args:
        file_path: Path to the .csv or .json file within allowed workspace directories.
        default_child_name_or_id: Optional fallback child name or ID if a chore omits one.
    """
    try:
        chores, parse_errors = parse_chore_file(file_path, enforce_sandbox=True)
        if not chores and parse_errors:
            return json.dumps(
                {
                    "status": "failed",
                    "message": "File could not be parsed.",
                    "errors": parse_errors,
                },
                indent=2,
            )

        client = get_client()
        default_child_id = None
        if default_child_name_or_id:
            default_child_id = await client.resolve_child_id(default_child_name_or_id)

        result = await client.batch_create_chores(chores, default_child_id=default_child_id)

        if parse_errors:
            result.errors.extend(
                [
                    {
                        "title": f"Row {e.get('row', e.get('item', '?'))}",
                        "error": e.get("error", "Parse error"),
                    }
                    for e in parse_errors
                ]
            )
            result.failed += len(parse_errors)
            result.total += len(parse_errors)

        return json.dumps(
            {
                "status": "completed",
                "mode": "live" if client.is_live else "mock/dry_run",
                "total_chores": result.total,
                "succeeded": result.succeeded,
                "failed": result.failed,
                "created": result.created_chores,
                "errors": result.errors,
            },
            indent=2,
        )
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=False, destructive=False, idempotent=False))
async def import_chores_from_text(
    content: str,
    format: str = "csv",
    default_child_name_or_id: str | None = None,
) -> str:
    """Batch-import chores directly from raw CSV or JSON text.

    Args:
        content: Raw CSV or JSON string containing chores.
        format: Format of content, either 'csv' or 'json'.
        default_child_name_or_id: Optional default child name or ID.
    """
    try:
        fmt = format.strip().lower()
        if fmt not in ("csv", "json"):
            return json.dumps(
                {"status": "error", "message": "Invalid format: must be 'csv' or 'json'."},
                indent=2,
            )

        if fmt == "json":
            chores, parse_errors = parse_json_content(content)
        else:
            chores, parse_errors = parse_csv_content(content)

        if not chores and parse_errors:
            return json.dumps(
                {
                    "status": "failed",
                    "message": "Content could not be parsed.",
                    "errors": parse_errors,
                },
                indent=2,
            )

        client = get_client()
        default_child_id = None
        if default_child_name_or_id:
            default_child_id = await client.resolve_child_id(default_child_name_or_id)

        result = await client.batch_create_chores(chores, default_child_id=default_child_id)
        return json.dumps(
            {
                "status": "completed",
                "mode": "live" if client.is_live else "mock/dry_run",
                "total_chores": result.total,
                "succeeded": result.succeeded,
                "failed": result.failed,
                "created": result.created_chores,
                "errors": result.errors,
            },
            indent=2,
        )
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=True, destructive=False, idempotent=True))
async def list_children() -> str:
    """List all children profiles and balances in the Greenlight account."""
    try:
        client = get_client()
        children = await client.get_family_members()
        data = [
            {
                "id": c.id,
                "name": _neutralize_prompt_markers(c.full_name),
                "first_name": _neutralize_prompt_markers(c.first_name),
                "last_name": _neutralize_prompt_markers(c.last_name),
                "balance": f"${c.balance:.2f}" if c.balance is not None else "N/A",
            }
            for c in children
        ]
        return json.dumps(
            {
                "mode": "live" if client.is_live else "mock/dry_run",
                "children": data,
            },
            indent=2,
        )
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=True, destructive=False, idempotent=True))
async def list_chores(child_name_or_id: str | None = None) -> str:
    """List current chores in the Greenlight account, optionally filtered by child.

    Args:
        child_name_or_id: Optional child name (e.g. 'Zee' or 'Lex') or ID to filter by.
    """
    try:
        client = get_client()
        child_id = None
        if child_name_or_id:
            child_id = await client.resolve_child_id(child_name_or_id)

        chores = await client.get_chores(child_id=child_id)
        data = [
            {
                "id": c.id,
                "title": _neutralize_prompt_markers(c.title),
                "description": _neutralize_prompt_markers(c.description),
                "amount": f"${c.amount:.2f}",
                "frequency": c.frequency,
                "chore_type": c.chore_type,
                "status": c.status,
                "child_id": c.child_id,
                "due_date": c.due_date,
                "days": c.days,
            }
            for c in chores
        ]
        return json.dumps(
            {
                "mode": "live" if client.is_live else "mock/dry_run",
                "count": len(data),
                "chores": data,
            },
            indent=2,
        )
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=False, destructive=False, idempotent=False))
async def create_chore(
    title: str,
    description: str = "",
    amount: float = 0.0,
    frequency: str = "once",
    chore_type: str = "allowance",
    days: list[str] | None = None,
    due_date: str | None = None,
    child_name_or_id: str | None = None,
    requires_photo: bool = False,
) -> str:
    """Create a single chore in Greenlight.

    Args:
        title: Name or title of the chore (e.g., 'Clean Bedroom').
        description: Optional details or instructions.
        amount: Reward or payment amount in dollars (e.g., 2.50).
        frequency: 'once', 'daily', 'weekly', 'biweekly', or 'monthly'.
        chore_type: 'allowance', 'pay_per_chore', 'routine', or 'up_for_grabs'.
        days: Days of the week if recurring weekly (e.g. ['monday', 'friday']).
        due_date: Due date (YYYY-MM-DD) for one-time chores.
        child_name_or_id: Target child's name (e.g., 'Zee' or 'Lex') or child ID.
        requires_photo: True if child must take photo proof to complete.
    """
    try:
        client = get_client()
        item = ChoreItem.model_validate(
            {
                "title": title,
                "description": description,
                "amount": amount,
                "frequency": frequency,
                "chore_type": chore_type,
                "days": days or [],
                "due_date": due_date,
                "child_name": child_name_or_id,
                "requires_photo": requires_photo,
            }
        )
        res = await client.create_chore(item)
        return json.dumps({"status": "success", "result": res}, indent=2)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=False, destructive=True, idempotent=True))
async def complete_chore(chore_id: str) -> str:
    """Mark a chore as completed or approved in Greenlight (may release payout funds).

    Args:
        chore_id: Validated ID of the chore to complete.
    """
    try:
        client = get_client()
        res = await client.complete_chore(chore_id)
        return json.dumps({"status": "success", "result": res}, indent=2)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=False, destructive=True, idempotent=True))
async def delete_chore(chore_id: str) -> str:
    """Delete a chore from Greenlight.

    Args:
        chore_id: Validated ID of the chore to delete.
    """
    try:
        client = get_client()
        res = await client.delete_chore(chore_id)
        return json.dumps({"status": "success", "result": res}, indent=2)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


@mcp.tool(**_tool_kwargs(read_only=False, destructive=False, idempotent=False))
async def backup_greenlight_account(output_dir: str = "backups") -> str:
    """Capture a live Android emulator state snapshot (manifest, UI XML dumps, and screenshots).

    Args:
        output_dir: Target backup directory inside an allowed workspace directory (default: 'backups').
    """
    try:
        candidate = Path(output_dir).expanduser().resolve()
        for part in candidate.parts:
            if part.startswith("."):
                raise PermissionError(f"Hidden backup output directory is prohibited: '{part}'")

        allowed_roots = _get_allowed_roots()
        if not any(candidate.is_relative_to(root) for root in allowed_roots):
            raise PermissionError(
                "output_dir must reside within an allowed workspace directory (GREENLIGHT_ALLOWED_DIRS)."
            )

        from .backup import GreenlightBackupRunner

        runner = GreenlightBackupRunner(output_base_dir=candidate)
        snapshot_path = runner.perform_full_backup()
        return json.dumps(
            {
                "status": "success",
                "snapshot_dir": str(snapshot_path),
                "manifest": str(snapshot_path / "backup_manifest.json"),
            },
            indent=2,
        )
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)}, indent=2)


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
