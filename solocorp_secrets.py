"""Admin key resolution — no credential is ever shipped in the product.

Before Rung 1 the repo carried one literal admin key in several modules (the
same value in code, docs and scripts). Packaging made that literal part of
every wheel, so any install shipped a working admin credential for the local
bus. This module replaces it with one resolver:

1. ``SOLOCORP_ADMIN_KEY`` — explicit operator intent, wins.
2. ``SOLOCORP_API_KEY`` — the name the bus and existing scripts already use.
3. ``<data root>/secret/admin.key`` — a per-install random key, mode 0600.
4. Nothing configured → :func:`admin_key` generates (3) once and prints a
   single hint line; :func:`configured_admin_key` never generates, so
   verification stays fail-closed on a machine where nobody set a key.

The data root comes from :mod:`axis_mcp.paths`, so the app, the department
MCPs, the bus and the loop scripts of one installation resolve the same file
without sharing a hardcoded string.
"""

from __future__ import annotations

import errno
import os
import secrets
import sys
from pathlib import Path

ADMIN_KEY_ENV = "SOLOCORP_ADMIN_KEY"
LEGACY_API_KEY_ENV = "SOLOCORP_API_KEY"

KEY_PREFIX = "sk-solocorp-admin-"

#: One hint per process; the key itself is never printed.
_hinted_path: Path | None = None


def _data_root() -> Path:
    """Resolve the data root without importing the whole registry stack."""

    from axis_mcp import paths

    return paths.data_root()


def admin_key_path() -> Path:
    """Where the generated admin key lives for this installation."""

    return _data_root() / "secret" / "admin.key"


def env_admin_key() -> str | None:
    """The operator-provided key, if any (admin name first, then legacy)."""

    for name in (ADMIN_KEY_ENV, LEGACY_API_KEY_ENV):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def configured_admin_key() -> str | None:
    """Env key, else the stored file; ``None`` when nothing is configured."""

    env_value = env_admin_key()
    if env_value is not None:
        return env_value
    path = admin_key_path()
    try:
        stored = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return stored or None


def admin_key() -> str:
    """The admin key, generating and persisting one on first use.

    Generation is the only write: the file is created with mode 0600 inside a
    0700 directory. The claim is atomic (``os.link`` of a temp file onto the
    final name), so two processes starting at once cannot end up using
    different keys — the loser reads the winner's file.
    """

    configured = configured_admin_key()
    if configured is not None:
        return configured

    path = admin_key_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(path.parent, 0o700)
        except OSError:  # pragma: no cover - filesystems without POSIX modes
            pass

        generated = KEY_PREFIX + secrets.token_urlsafe(24)
        temp = path.with_name(
            f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        )
        fd = os.open(str(temp), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(generated + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(temp, path)  # atomic claim: fails if a peer won
            except FileExistsError:
                existing = configured_admin_key()
                if existing is not None:
                    return existing
                raise
            except OSError as exc:
                # Filesystems without hard links (some network/exFAT mounts):
                # fall back to a plain replace. The window is narrow and the
                # value is still 0600; document rather than fail the app.
                if exc.errno not in {errno.EPERM, errno.EOPNOTSUPP, errno.ENOTSUP, errno.EXDEV}:
                    raise
                os.replace(temp, path)
        finally:
            try:
                temp.unlink()
            except FileNotFoundError:
                pass
    except OSError:
        # Read-only data root: still usable in-process, just not persisted.
        generated = KEY_PREFIX + secrets.token_urlsafe(24)
        _hint(path, persisted=False)
        return generated

    _hint(path, persisted=True)
    return generated


def _hint(path: Path, *, persisted: bool) -> None:
    """Print the path once per process — never the key itself."""

    global _hinted_path
    if _hinted_path == path:
        return
    _hinted_path = path
    if persisted:
        message = (
            f"solocorp: generated a local admin key at {path} (mode 0600). "
            f"Set {ADMIN_KEY_ENV} to override it."
        )
    else:
        message = (
            f"solocorp: could not persist an admin key at {path}; using an "
            "in-memory key for this process. Set SOLOCORP_ADMIN_KEY to make it "
            "stable."
        )
    print(message, file=sys.stderr, flush=True)


def reset_hint_state() -> None:
    """Forget the once-per-process hint (tests only)."""

    global _hinted_path
    _hinted_path = None


__all__ = [
    "ADMIN_KEY_ENV",
    "KEY_PREFIX",
    "LEGACY_API_KEY_ENV",
    "admin_key",
    "admin_key_path",
    "configured_admin_key",
    "env_admin_key",
    "reset_hint_state",
]
