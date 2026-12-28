"""Bilingual replies to an exact offer, when the model has already called each one a plain yes.

The question is what the software does next: record it, show the extra words, or refuse. These are
examples written for this repository, not a sample of real customers, so the counts are not rates.
"""

import json
from pathlib import Path

import pytest
from test_review_findings import accept, final

SETS = ("acceptance_examples", "acceptance_holdout", "acceptance_final")
ROWS = [row for name in SETS for row in json.loads(Path(__file__).with_name(f"{name}.json").read_text(encoding="utf-8"))["examples"]]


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


def terms(tmp_path):
    from test_review_findings import chat

    w, c = chat(final(tmp_path, "ok"))
    return c.offers[c.current], w.shop


@pytest.fixture(scope="module")
def sent(tmp_path_factory):
    return terms(tmp_path_factory.mktemp("offer"))


@pytest.mark.parametrize("text,words", [
    ("Ok 1.605.000, mà giao buổi sáng nha", "buổi sáng"),
    ("Yes, 13 on Saturday and 2 on Wednesday", "13"),
    ("Ok 1.650.000 nha em", "1.650.000"),
    ("Ok, giao 3 lần nha", "3"),
    ("Chốt 8 đen 7 trắng", "8 đen 7"),
    ("Ok 13 white and 2 black", "13 white and 2"),
])
def test_the_merchant_is_shown_the_words(sent, text, words):
    from secondlook.commerce.consent import leftover

    left, conditional = leftover(text, *sent)
    assert not conditional
    assert any(words in x for x in left), left


@pytest.mark.parametrize("text", ["Ok 7 đen 8 trắng, thứ Tư 13, thứ Bảy 2, tổng 1.605.000đ", "Ok thứ 4 30/12 và thứ 7 2/1 nha em", "đen 7 trắng 8, chốt", "Ok 7 black and 8 white"])
def test_restating_the_offer_exactly_is_a_plain_yes(sent, text):
    from secondlook.commerce.consent import leftover

    assert leftover(text, *sent) == ([], False)


def test_an_override_keeps_the_words_in_the_history(tmp_path):
    d = final(tmp_path, "Ok em, hàng xịn quá, chốt")
    assert d.c["pending"]["extra"]["words"]
    assert accept(d) == 409 and accept(d, acknowledge=True) == 200
    note = [e for e in d.c["events"] if e["type"] == "note" and e["kind"] == "accept"][-1]
    assert "xịn" in " ".join(note["words"])


@pytest.mark.parametrize("text", [
    "Ok đen nha", "ok chi trang nha", "Yes, the black", "Chốt 13 bộ nha", "Ok giao thứ Tư nha em", "Ok 2 bộ thứ Bảy", "Yes, 7",
    "Ok, Wednesday please", "ok 8 bo nha", "chot thu 7", "Chốt 15 bộ đen", "Chốt giao 1 lần", "Ok, tổng 1.575.000 nha", "Ok all in white",
])
def test_naming_part_of_the_offer_is_not_a_plain_yes(sent, text):
    """Found by attacking the rule: each of these uses only words the offer itself contains."""
    from secondlook.commerce.consent import leftover

    assert leftover(text, *sent)[0]


@pytest.mark.parametrize("text", [
    "Ok 15 bộ, chốt", "Yes, all 15 sets", "Ok 7 đen với 8 trắng", "ok 2 lần giao nha", "Ok thứ Tư với thứ Bảy nha",
    "Yes, black and white, size L", "Ok 1605000", "yes 1,605,000 for 2 deliveries", "OK tổng 1 triệu 605 phải không em, chốt nha",
])
def test_restating_all_of_it_still_takes_one_tap(sent, text):
    from secondlook.commerce.consent import leftover

    assert leftover(text, *sent) == ([], False)
