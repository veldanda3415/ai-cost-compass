"""Load ``KEY=value`` lines from a local ``.env`` file into the environment.

Used by the build-time scripts so a contributor can keep ``GCP_PRICING_API_KEY`` in a
git-ignored ``.env`` (see ``.env.example``). Values already in the environment win, so a CI
secret is never overridden by a stray file. No dependency: the format is the simple subset
``python-dotenv`` and ``docker --env-file`` share.
"""

from __future__ import annotations

import os
from pathlib import Path


def load_env_file(path: Path) -> list[str]:
    """Set each ``KEY=value`` from ``path`` that is not already set. Returns the keys set."""
    if not path.is_file():
        return []
    loaded: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded
