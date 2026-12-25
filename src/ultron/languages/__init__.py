"""Language packs: the words and voices that differ per language, as data.

One JSON file per language in this folder (see README.md). English always loads
first; the other packs follow in alphabetical order, so the regular expressions built
here put English phrases before the rest.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_DIR = Path(__file__).parent


@lru_cache(maxsize=1)
def packs() -> dict[str, dict[str, Any]]:
    """Every pack by language code, English first."""
    found = {}
    for path in sorted(_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        found[data["code"]] = data
    return {k: found[k] for k in sorted(found, key=lambda c: (c != "en", c))}


def get(code: str) -> dict[str, Any]:
    return packs()[code]


def phrases(kind: str) -> str:
    """The phrases of one kind from every pack, as one regular-expression fragment."""
    return "|".join(p[kind] for p in packs().values() if p.get(kind))
