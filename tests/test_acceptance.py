"""Bilingual replies to an exact offer, when the model has already called each one a plain yes.

The question is what the software does next: record it, show the extra words, or refuse. These are
examples written for this repository, not a sample of real customers, so the counts are not rates.
"""

import json
from pathlib import Path

import pytest
from test_review_findings import accept, final

ROWS = json.loads(Path(__file__).with_name("acceptance_examples.json").read_text(encoding="utf-8"))["examples"]


def pick(*kinds):
    return [text for kind, text in ROWS if kind in kinds]


@pytest.mark.parametrize("text", pick("yes"))
def test_a_genuine_yes_can_be_recorded(tmp_path, text):
    d = final(tmp_path, text)
    assert accept(d) == 200 or accept(d, acknowledge=True) == 200
    assert d.order["can_confirm"]


@pytest.mark.parametrize("text", pick("adds", "if"))
def test_an_addition_is_never_recorded_in_one_tap(tmp_path, text):
    d = final(tmp_path, text)
    assert accept(d) == 409 and not d.order["can_confirm"]


@pytest.mark.parametrize("text", pick("if"))
def test_a_condition_has_no_override(tmp_path, text):
    d = final(tmp_path, text)
    assert accept(d) == 409 and accept(d, acknowledge=True) == 409
    assert not d.order["can_confirm"]
