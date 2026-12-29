"""python -m evalgate --live live.txt --new new.txt --cases alerts.jsonl --model http://...

Exit codes: 0 the new prompt may go live, 1 it may not, 2 no verdict.
"""

import argparse
import hashlib
import sys
from pathlib import Path

import httpx

from .cases import load
from .gate import decide
from .model import Model, ModelUnavailable, label


def fingerprint(prompt: str) -> str:
    return hashlib.sha256(prompt.encode()).hexdigest()[:12]


def run(args: argparse.Namespace, client: httpx.Client) -> int:
    live, new = args.live.read_text(), args.new.read_text()
    cases = load(args.cases)
    model = Model(client, pause=args.pause)
    answers: dict[str, dict[str, str]] = {"live": {}, "new": {}}
    try:
        for name, prompt in (("live", live), ("new", new)):
            for case in cases:
                answers[name][case.id] = label(model.ask(prompt, case.alert))
    except ModelUnavailable as error:
        print(f"NO VERDICT: the model did not answer ({error})")
        return 2

    result = decide(cases, answers["live"], answers["new"])
    print(f"live prompt {fingerprint(live)}: {result.live_correct} of {result.total} correct")
    print(f"new prompt  {fingerprint(new)}: {result.new_correct} of {result.total} correct")
    for word, changed in (("broken", result.broken), ("fixed", result.fixed)):
        for case in changed:
            print(
                f"  {word} {case.id}: {case.alert!r} expected {case.expected},"
                f" live said {answers['live'][case.id]!r}, new says {answers['new'][case.id]!r}"
            )
    if result.passed:
        print("PASSED")
        return 0
    print("BLOCKED: " + "; ".join(result.reasons))
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="evalgate")
    parser.add_argument("--live", type=Path, required=True)
    parser.add_argument("--new", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--pause", type=float, default=2.0)
    args = parser.parse_args()
    with httpx.Client(base_url=args.model, timeout=60) as client:
        return run(args, client)


if __name__ == "__main__":
    # An unexpected crash would exit with 1, which means "blocked". Keep the two apart.
    try:
        code = main()
    except Exception as error:
        print(f"NO VERDICT: {type(error).__name__}: {error}")
        code = 2
    sys.exit(code)
