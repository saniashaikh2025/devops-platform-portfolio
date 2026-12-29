"""Decides whether a new prompt may replace the live one."""

from dataclasses import dataclass

from .cases import Case


@dataclass(frozen=True)
class Rules:
    min_correct: float = 0.6  # Share of all cases the new prompt must get right.
    max_net_loss: int = 1  # Cases broken minus cases fixed.


@dataclass(frozen=True)
class Decision:
    live_correct: int
    new_correct: int
    total: int
    broken: list[Case]
    fixed: list[Case]
    reasons: list[str]

    @property
    def passed(self) -> bool:
        return not self.reasons


def decide(
    cases: list[Case], live: dict[str, str], new: dict[str, str], rules: Rules | None = None
) -> Decision:
    rules = rules or Rules()
    live_ok = {c.id for c in cases if live[c.id] == c.expected}
    new_ok = {c.id for c in cases if new[c.id] == c.expected}
    broken = [c for c in cases if c.id in live_ok - new_ok]
    fixed = [c for c in cases if c.id in new_ok - live_ok]

    reasons = []
    if len(new_ok) < rules.min_correct * len(cases):
        reasons.append(f"only {len(new_ok)} of {len(cases)} correct")
    if len(broken) - len(fixed) > rules.max_net_loss:
        reasons.append(f"broke {len(broken)} cases and fixed {len(fixed)}")
    critical = [c.id for c in broken if c.critical]
    if critical:
        reasons.append("broke critical cases: " + ", ".join(critical))
    return Decision(len(live_ok), len(new_ok), len(cases), broken, fixed, reasons)
