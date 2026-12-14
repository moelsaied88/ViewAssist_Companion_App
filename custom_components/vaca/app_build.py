"""Validate the optional app_build extension to Wyoming capabilities."""

from __future__ import annotations

import re
from typing import Any


def parse_app_build(data: object) -> dict[str, Any] | None:
    """Allow only well-formed fields reported by this process, never infer a release."""
    if not isinstance(data, dict):
        return None
    build: dict[str, Any] = {}
    for name in ("version_code", "built_at_ms", "started_at_ms"):
        value = data.get(name)
        if type(value) is not int or not 0 < value < 2**53:
            return None
        build[name] = value
    if not isinstance(data.get("wave_to_stop"), bool):
        return None
    build["wave_to_stop"] = data["wave_to_stop"]

    commit = data.get("commit")
    if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit):
        build["commit"] = commit
        release = data.get("release")
        if isinstance(release, str) and re.fullmatch(r"jarvis-[1-9][0-9]{0,17}", release):
            build["release"] = release
    return build
