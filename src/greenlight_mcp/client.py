from __future__ import annotations

import logging
import os
import re
import time
import uuid
from typing import Any
from urllib.parse import urlparse

import httpx

from .models import (
    BatchImportResult,
    ChildProfile,
    ChoreItem,
    ChoreRecord,
    validate_safe_identifier,
)

logger = logging.getLogger("greenlight_mcp.client")

ALLOWED_API_HOSTS = frozenset({"api.greenlight.me", "api.greenlightcard.com"})
FAMILY_CACHE_TTL_SECONDS = 60.0
_TOKEN_REDACT_RE = re.compile(
    r"(Bearer\s+[A-Za-z0-9._\-]+|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]*)"
)


def validate_base_url(url: str, *, allow_custom_host: bool = False) -> str:
    """Validate base_url to prevent SSRF and cleartext credential transmission."""
    cleaned = url.strip().rstrip("/")
    parsed = urlparse(cleaned)

    if parsed.scheme != "https":
        if allow_custom_host and parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost"):
            return cleaned
        raise ValueError(
            "Invalid base_url: HTTPS scheme is strictly required to protect session credentials."
        )

    if not parsed.hostname:
        raise ValueError("Invalid base_url: missing hostname.")

    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Invalid base_url: userinfo, query parameters, and fragments are not permitted.")

    if not allow_custom_host and parsed.hostname.lower() not in ALLOWED_API_HOSTS:
        allowed_list = ", ".join(sorted(ALLOWED_API_HOSTS))
        raise ValueError(
            f"Untrusted API host '{parsed.hostname}'. Allowed Greenlight hosts: {allowed_list}."
        )

    return cleaned


def sanitize_upstream_error(text: str, max_len: int = 200) -> str:
    """Redact potential tokens and truncate upstream API error text before logging or returning."""
    if not text:
        return ""
    redacted = _TOKEN_REDACT_RE.sub("[REDACTED_TOKEN]", text)
    single_line = redacted.replace("\r", " ").replace("\n", " ").strip()
    if len(single_line) > max_len:
        return single_line[:max_len] + "..."
    return single_line


class GreenlightClient:
    """Client for Greenlight family API with hardened security and dry-run/mock support."""

    def __init__(
        self,
        auth_token: str | None = None,
        family_id: str | None = None,
        base_url: str | None = None,
        dry_run: bool = False,
        allow_custom_host: bool = False,
    ):
        env_credential = (
            auth_token
            or os.getenv("GREENLIGHT_AUTH_TOKEN")
            or os.getenv("GREENLIGHT_TOKEN")
            or os.getenv("GREENLIGHT_SESSION")
            or ""
        ).strip()
        placeholder_markers = frozenset({"your_jwt_or_bearer_token_here", "your_bearer_token_here"})
        self._auth_token: str | None = (
            env_credential if (env_credential and env_credential not in placeholder_markers) else None
        )

        raw_family_id = (family_id or os.getenv("GREENLIGHT_FAMILY_ID") or "").strip()
        self.family_id: str | None = (
            validate_safe_identifier(raw_family_id, "family_id") if raw_family_id else None
        )

        candidate_url = base_url or os.getenv("GREENLIGHT_BASE_URL") or "https://api.greenlight.me"
        self.base_url: str = validate_base_url(candidate_url, allow_custom_host=allow_custom_host)

        env_dry_run = os.getenv("GREENLIGHT_DRY_RUN", "").strip().lower() in ("true", "1", "yes")
        self.dry_run: bool = bool(dry_run or env_dry_run)

        self._http_client: httpx.AsyncClient | None = None
        self._cached_children: list[ChildProfile] | None = None
        self._children_cached_at: float = 0.0

        # Synthetic in-memory store for mock / dry-run mode
        self._mock_children: list[ChildProfile] = [
            ChildProfile(id="child_zee", first_name="Zee", last_name="", balance=25.00),
            ChildProfile(id="child_lex", first_name="Lex", last_name="", balance=15.00),
            ChildProfile(id="child_vladito", first_name="Vladito", last_name="", balance=10.00),
        ]
        self._mock_chores: list[ChoreRecord] = []

    def __repr__(self) -> str:
        token_state = "***REDACTED***" if self._auth_token else "None"
        return (
            f"GreenlightClient(base_url={self.base_url!r}, "
            f"is_live={self.is_live}, auth_token={token_state})"
        )

    @property
    def auth_token(self) -> str | None:
        return self._auth_token

    @property
    def is_live(self) -> bool:
        """Return True only when a non-empty auth token is present and dry_run is False."""
        return bool(self._auth_token) and not self.dry_run

    async def __aenter__(self) -> GreenlightClient:
        self._ensure_http_client()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.aclose()

    def _ensure_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(15.0, connect=5.0),
                verify=True,
                follow_redirects=False,
            )
        return self._http_client

    async def aclose(self) -> None:
        """Close underlying HTTP connection pool."""
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def _get_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "Greenlight/5.0.0 (Android 16; Pixel)",
            "Client-App": "Greenlight-Android",
        }
        if self._auth_token:
            token = (
                self._auth_token if self._auth_token.startswith("Bearer ") else f"Bearer {self._auth_token}"
            )
            headers["Authorization"] = token
        return headers

    async def get_family_members(self, *, use_cache: bool = True) -> list[ChildProfile]:
        """Fetch list of children in the family account."""
        if not self.is_live:
            return list(self._mock_children)

        now = time.monotonic()
        if (
            use_cache
            and self._cached_children is not None
            and (now - self._children_cached_at) < FAMILY_CACHE_TTL_SECONDS
        ):
            return list(self._cached_children)

        client = self._ensure_http_client()
        url = f"{self.base_url}/v1/family/members"
        try:
            resp = await client.get(url, headers=self._get_headers())
            resp.raise_for_status()
            data = resp.json()

            children: list[ChildProfile] = []
            members = data.get("members") or data.get("children") or data.get("data") or []
            for m in members:
                if m.get("role", "child").lower() == "child" or m.get("is_child", True):
                    raw_id = str(m.get("id") or m.get("userId") or m.get("childId") or "")
                    safe_id = validate_safe_identifier(raw_id, "member_id")
                    raw_bal = m.get("balance", 0.0)
                    bal_val = (
                        float(raw_bal.get("amount", 0.0))
                        if isinstance(raw_bal, dict)
                        else float(raw_bal or 0.0)
                    )
                    children.append(
                        ChildProfile(
                            id=safe_id,
                            first_name=str(m.get("firstName") or m.get("first_name", "Child")),
                            last_name=str(m.get("lastName") or m.get("last_name", "")),
                            balance=bal_val,
                        )
                    )
            self._cached_children = children
            self._children_cached_at = now
            return list(children)
        except httpx.HTTPStatusError as e:
            detail = sanitize_upstream_error(e.response.text)
            logger.error("HTTP %s fetching family members: %s", e.response.status_code, detail)
            raise RuntimeError(f"Greenlight API error ({e.response.status_code}): {detail}") from e
        except httpx.RequestError as e:
            logger.error("Network error connecting to Greenlight API: %s", type(e).__name__)
            raise RuntimeError(f"Network error connecting to Greenlight API: {type(e).__name__}") from e

    async def resolve_child_id(
        self,
        child_name_or_id: str | None,
        default_child_id: str | None = None,
    ) -> str:
        """Resolve child name or ID to a valid child_id from family members."""
        children = await self.get_family_members(use_cache=True)
        if not children:
            raise ValueError("No children profiles found in family account.")

        if not child_name_or_id:
            if default_child_id:
                return default_child_id
            if len(children) == 1:
                return children[0].id
            names = ", ".join(f"'{c.full_name}' (ID: {c.id})" for c in children)
            raise ValueError(f"Chore does not specify a child. Available children: {names}")

        cleaned = child_name_or_id.strip()
        for c in children:
            if c.id == cleaned:
                return c.id

        query = cleaned.lower()
        if query in ("all", "both", "everyone", "up for grabs", "up_for_grabs", "any"):
            return "all"

        for c in children:
            if c.first_name.lower() == query or (c.full_name and c.full_name.lower() == query):
                return c.id

        for c in children:
            if len(query) >= 2 and c.first_name.lower().startswith(query):
                return c.id

        names = ", ".join(f"'{c.full_name}' (ID: {c.id})" for c in children)
        raise ValueError(f"Could not find child '{child_name_or_id}'. Available children: {names}")

    async def get_chores(self, child_id: str | None = None) -> list[ChoreRecord]:
        """Fetch list of chores for a child or all children."""
        safe_child_id: str | None = None
        if child_id:
            safe_child_id = (
                "all" if child_id.lower() == "all" else validate_safe_identifier(child_id, "child_id")
            )

        if not self.is_live:
            if safe_child_id and safe_child_id != "all":
                return [c for c in self._mock_chores if c.child_id == safe_child_id]
            return list(self._mock_chores)

        client = self._ensure_http_client()
        url = f"{self.base_url}/v1/chores"
        params: dict[str, str] = {}
        if safe_child_id and safe_child_id != "all":
            params["child_id"] = safe_child_id

        try:
            resp = await client.get(url, headers=self._get_headers(), params=params)
            resp.raise_for_status()
            data = resp.json()
            raw_chores = data.get("chores") or data.get("data") or []
            records: list[ChoreRecord] = []
            for c in raw_chores:
                records.append(
                    ChoreRecord(
                        id=validate_safe_identifier(str(c.get("id", "")), "chore_id"),
                        title=str(c.get("title") or c.get("name", "Untitled Chore")),
                        description=str(c.get("description", "")),
                        amount=float(c.get("amount", 0.0)),
                        frequency=str(c.get("frequency", "once")),
                        chore_type=str(c.get("type") or c.get("chore_type", "allowance")),
                        status=str(c.get("status", "pending")),
                        child_id=str(c.get("childId") or c.get("child_id", "")),
                        due_date=c.get("dueDate") or c.get("due_date"),
                        days=c.get("days", []),
                    )
                )
            return records
        except httpx.HTTPStatusError as e:
            detail = sanitize_upstream_error(e.response.text)
            raise RuntimeError(f"Greenlight API error ({e.response.status_code}): {detail}") from e

    async def create_chore(
        self,
        chore: ChoreItem,
        default_child_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a single chore in Greenlight."""
        target_child_id = await self.resolve_child_id(
            chore.child_id or chore.child_name,
            default_child_id,
        )

        payload: dict[str, Any] = {
            "title": chore.title,
            "description": chore.description or "",
            "amount": chore.amount,
            "frequency": chore.frequency.value,
            "chore_type": chore.chore_type.value,
            "child_id": target_child_id,
            "requires_photo": chore.requires_photo,
        }
        if chore.days:
            payload["days"] = chore.days
        if chore.due_date:
            payload["due_date"] = chore.due_date

        if not self.is_live:
            mock_id = f"chore_{uuid.uuid4().hex[:8]}"
            record = ChoreRecord(
                id=mock_id,
                title=chore.title,
                description=chore.description,
                amount=chore.amount,
                frequency=chore.frequency.value,
                chore_type=chore.chore_type.value,
                status="pending",
                child_id=target_child_id,
                due_date=chore.due_date,
                days=chore.days,
            )
            self._mock_chores.append(record)
            return {
                "id": mock_id,
                "status": "created",
                "mode": "dry_run" if self.dry_run else "mock",
                "chore": payload,
            }

        client = self._ensure_http_client()
        url = f"{self.base_url}/v1/chores"
        try:
            resp = await client.post(url, headers=self._get_headers(), json=payload)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            detail = sanitize_upstream_error(e.response.text)
            raise RuntimeError(
                f"Failed to create chore '{chore.title}' ({e.response.status_code}): {detail}"
            ) from e

    async def delete_chore(self, chore_id: str) -> dict[str, Any]:
        """Delete a chore by validated ID."""
        safe_id = validate_safe_identifier(chore_id, "chore_id")

        if not self.is_live:
            self._mock_chores = [c for c in self._mock_chores if c.id != safe_id]
            return {"id": safe_id, "status": "deleted", "mode": "mock"}

        client = self._ensure_http_client()
        url = f"{self.base_url}/v1/chores/{safe_id}"
        try:
            resp = await client.delete(url, headers=self._get_headers())
            resp.raise_for_status()
            return {"id": safe_id, "status": "deleted"}
        except httpx.HTTPStatusError as e:
            detail = sanitize_upstream_error(e.response.text)
            raise RuntimeError(
                f"Failed to delete chore {safe_id} ({e.response.status_code}): {detail}"
            ) from e

    async def complete_chore(self, chore_id: str) -> dict[str, Any]:
        """Mark a chore as completed / approved by validated ID."""
        safe_id = validate_safe_identifier(chore_id, "chore_id")

        if not self.is_live:
            for c in self._mock_chores:
                if c.id == safe_id:
                    c.status = "completed"
                    return {"id": safe_id, "status": "completed", "mode": "mock"}
            return {"id": safe_id, "status": "completed", "mode": "mock"}

        client = self._ensure_http_client()
        url = f"{self.base_url}/v1/chores/{safe_id}/complete"
        try:
            resp = await client.post(url, headers=self._get_headers())
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            detail = sanitize_upstream_error(e.response.text)
            raise RuntimeError(
                f"Failed to complete chore {safe_id} ({e.response.status_code}): {detail}"
            ) from e

    async def batch_create_chores(
        self,
        chores: list[ChoreItem],
        default_child_id: str | None = None,
    ) -> BatchImportResult:
        """Batch-create multiple chores while reusing HTTP connections and cached family profiles."""
        succeeded = 0
        failed = 0
        created: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for item in chores:
            try:
                res = await self.create_chore(item, default_child_id=default_child_id)
                succeeded += 1
                created.append({"title": item.title, "result": res})
            except Exception as e:
                failed += 1
                errors.append({"title": item.title, "error": str(e)})

        return BatchImportResult(
            total=len(chores),
            succeeded=succeeded,
            failed=failed,
            created_chores=created,
            errors=errors,
            dry_run=not self.is_live,
        )
