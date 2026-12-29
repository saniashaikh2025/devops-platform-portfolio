import json
from argparse import Namespace
from pathlib import Path

import httpx
import pytest

from evalgate.__main__ import run
from evalgate.cases import Case, load
from evalgate.fetch import fetch
from evalgate.gate import Rules, decide
from evalgate.model import Model, ModelUnavailable, label

ROOT = Path(__file__).parent.parent
LABELS = {"capacity", "network", "storage", "access", "release"}


def cases(count=10, critical=()):
    return [Case(str(i), f"alert {i}", "storage", i in critical) for i in range(count)]


def answers(wrong=(), count=10):
    return {str(i): "network" if i in wrong else "storage" for i in range(count)}


def test_same_answers_pass():
    assert decide(cases(), answers({1}), answers({1})).passed


def test_one_lost_case_is_tolerated_and_two_are_not():
    assert decide(cases(), answers(), answers({1})).passed
    assert not decide(cases(), answers(), answers({1, 2})).passed


def test_fixed_cases_make_up_for_broken_ones():
    result = decide(cases(), answers({3, 4}), answers({1, 2}))
    assert result.passed
    assert [c.id for c in result.broken] == ["1", "2"]
    assert [c.id for c in result.fixed] == ["3", "4"]


def test_a_broken_critical_case_blocks_even_when_the_total_improves():
    result = decide(cases(critical={1}), answers({3, 4, 5}), answers({1}))
    assert result.new_correct > result.live_correct
    assert result.reasons == ["broke critical cases: 1"]


def test_a_critical_case_that_was_already_wrong_does_not_block():
    assert decide(cases(critical={1}), answers({1}), answers({1})).passed


def test_a_bad_live_prompt_does_not_lower_the_bar():
    wrong = {1, 2, 3, 4, 5}
    assert not decide(cases(), answers(wrong), answers(wrong), Rules(min_correct=0.6)).passed


@pytest.mark.parametrize("text", ["storage", " Storage.\n", "STORAGE"])
def test_label_accepts_small_differences(text):
    assert label(text) == "storage"


def test_a_sentence_is_not_a_label():
    assert label("The cause is storage.") != "storage"


def client(handler):
    return httpx.Client(base_url="http://model", transport=httpx.MockTransport(handler))


def reply(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_a_short_outage_is_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503) if len(calls) < 3 else reply("storage")

    assert Model(client(handler), pause=0).ask("p", "a") == "storage"
    assert len(calls) == 3


@pytest.mark.parametrize("body", [b"not json", b"{}", b'{"choices": []}'])
def test_an_unreadable_reply_is_not_an_answer(body):
    model = Model(client(lambda _: httpx.Response(200, content=body)), pause=0)
    with pytest.raises(ModelUnavailable):
        model.ask("p", "a")


def gate(tmp_path, handler):
    (tmp_path / "live").write_text("good")
    (tmp_path / "new").write_text("bad")
    args = Namespace(
        live=tmp_path / "live",
        new=tmp_path / "new",
        cases=ROOT / "cases/alerts.jsonl",
        pause=0,
    )
    return run(args, client(handler))


def test_exit_codes(tmp_path, capsys):
    expected = {c.alert: c.expected for c in load(ROOT / "cases/alerts.jsonl")}

    def by_prompt(request):
        system, user = json.loads(request.content)["messages"]
        right = expected[user["content"].removeprefix("Alert: ")]
        return reply(right if system["content"] == "good" else "no idea")

    assert gate(tmp_path, by_prompt) == 1
    assert "BLOCKED" in capsys.readouterr().out
    assert gate(tmp_path, lambda r: httpx.Response(500)) == 2
    assert "NO VERDICT" in capsys.readouterr().out


def test_the_shipped_cases_are_balanced():
    shipped = load(ROOT / "cases/alerts.jsonl")
    counts = {name: sum(c.expected == name for c in shipped) for name in LABELS}
    assert set(counts.values()) == {10}
    assert len(shipped) == 50


def test_a_changed_model_file_is_refused(tmp_path):
    target = tmp_path / "model.gguf"
    with client(lambda _: httpx.Response(200, content=b"other")) as c, pytest.raises(SystemExit):
        fetch(c, "http://model/file", "0" * 64, target)
    assert list(tmp_path.iterdir()) == []
