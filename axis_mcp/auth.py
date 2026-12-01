"""
SoloCorp MCP Server — Access Control

3-tier scope:
  - public (level 1): ไม่ต้องใช้ key — list, commands, routing summary
  - team   (level 2): ต้องมี key scope >= team — SOUL.md, search, routing detail
  - admin  (level 3): ต้องมี key scope >= admin — reserved for future admin tools

No key is compiled into the product. The registered key is resolved at call
time from :mod:`solocorp_secrets` (``SOLOCORP_ADMIN_KEY`` → ``SOLOCORP_API_KEY``
→ ``<data root>/secret/admin.key``). With nothing configured, ``team``/``admin``
tools are denied — fail-closed — instead of accepting a well-known default.
"""

from __future__ import annotations

import functools
import hmac
import os
import re

SCOPE_LEVELS = {"public": 1, "team": 2, "admin": 3}

# Pattern: sk-solocorp-{scope}-{id}
KEY_PATTERN = re.compile(r"^sk-solocorp-(public|team|admin)-(.+)$")

#: Kept as an empty mapping for import compatibility. Keys are never stored in
#: code: :func:`registered_scope` reads the operator-configured key on each
#: call so a rotation does not need a process restart.
VALID_KEYS: dict[str, str] = {}


def parse_api_key(key: str) -> tuple[str, str] | None:
    """Return (scope, key_id) or None if invalid format."""
    m = KEY_PATTERN.match(key.strip())
    if m:
        return m.group(1), m.group(2)
    return None


def configured_key() -> str | None:
    """The operator-configured admin key, or ``None`` (never generated here)."""

    from solocorp_secrets import configured_admin_key

    return configured_admin_key()


def registered_scope(key: str) -> str | None:
    """Scope granted to ``key``, or ``None`` when it is not the configured key.

    The comparison is constant-time: key material must not leak through timing.
    """

    candidate = key.strip() if isinstance(key, str) else ""
    if not candidate:
        return None
    configured = configured_key()
    if configured is None:
        return None
    if not hmac.compare_digest(candidate, configured):
        return None
    parsed = parse_api_key(candidate)
    return parsed[0] if parsed else None


def is_key_registered(key: str) -> bool:
    """Check whether the key is the configured one (never a built-in default)."""
    return registered_scope(key) is not None


def verify_scope(required: str, key: str | None) -> bool:
    """Check if key has at least 'required' scope level.

    - public = ถ้าไม่มี key ก็ผ่าน (default public access)
    - team/admin = ต้องมี key ที่ตรงกับ key ที่ operator ตั้งไว้ และ scope >= level นั้น

    No credential configured means no team/admin key is valid: denying is the
    safe answer, and the caller sees the same "set SOLOCORP_API_KEY" hint.
    """
    level_required = SCOPE_LEVELS.get(required, 0)

    if key is None:
        # No key provided → only public tools are accessible
        return level_required <= SCOPE_LEVELS["public"]

    # Step 1: Validate format
    parsed = parse_api_key(key)
    if not parsed:
        return False  # Invalid key format

    # Step 2: The key must be the configured one (not just any string that
    # happens to match the pattern).
    registered = registered_scope(key)
    if registered is None:
        return False

    scope, _ = parsed
    level_granted = SCOPE_LEVELS.get(scope, 0)

    # Step 3: Verify scope matches what is configured for that key.
    if SCOPE_LEVELS.get(registered, 0) != level_granted:
        return False  # Scope mismatch

    # Step 4: Check sufficient level
    return level_granted >= level_required


def require_scope(level: str):
    """Decorator: gate an MCP tool behind a scope level.

    Usage:
        @mcp.tool()
        @require_scope("team")
        def solocorp_get_department(...):
            ...
    """

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            key = os.environ.get("SOLOCORP_API_KEY")
            if not verify_scope(level, key):
                raise PermissionError(
                    f"Requires scope '{level}' — set SOLOCORP_API_KEY with scope >= '{level}'"
                )
            return func(*args, **kwargs)

        return wrapper

    return decorator
