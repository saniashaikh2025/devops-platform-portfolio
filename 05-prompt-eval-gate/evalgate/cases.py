"""Loads the labelled alerts."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Case:
    id: str
    alert: str
    expected: str
    critical: bool = False


def load(path: Path) -> list[Case]:
    cases = [Case(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]
    if not cases:
        raise ValueError(f"{path} has no cases")
    if len({c.id for c in cases}) != len(cases):
        raise ValueError(f"{path} has the same id twice")
    return cases
