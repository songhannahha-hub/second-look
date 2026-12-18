"""Wrong citations stop the decision. Each case is one way a model could be wrong."""

import pytest

from secondlook.domain import Action, Extraction, Message, OrderThread, ProductCard, Situation, Span
from secondlook.evidence import check, signed_term
from secondlook.extract import rules
from secondlook.service import review

CARD = ProductCard(style="LB-0000", size="M")


def thread(*turns):
    return OrderThread(card=CARD, messages=[Message(id=f"m{i}", role=r, text=t) for i, (r, t) in enumerate(turns, 1)])


def span(mid, quote):
    return Span(message_id=mid, quote=quote)


BASE = thread(("buyer", "Lấy 120 bộ nha"), ("sales", "Giao 2 chuyến nha chị"), ("other_order", "Đơn khác: duyệt 2 chuyến"), ("warehouse", "Tách 2 xe đi"))
QTY = (span("m1", "120 bộ"),)


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"packs": 120, "receipt": "many", "receipt_evidence": (span("m9", "ok"),)}, "UNKNOWN_MESSAGE"),
        ({"packs": 120, "receipt": "many", "receipt_evidence": (span("m1", "2 chuyến cũng được"),)}, "QUOTE_NOT_FOUND"),
        ({"packs": 120, "receipt": "many", "receipt_evidence": (span("m2", "Giao 2 chuyến nha chị"),)}, "NO_AUTHORITY"),
        ({"packs": 120, "receipt": "many", "receipt_evidence": (span("m3", "duyệt 2 chuyến"),)}, "NO_AUTHORITY"),
        ({"packs": 120, "receipt": "many", "receipt_evidence": (span("m4", "Tách 2 xe"),)}, "NO_AUTHORITY"),
        ({"packs": 120, "receipt": "many"}, "UNSUPPORTED_TERM"),
        ({"packs": 150, "receipt": "unknown"}, "QUANTITY_MISMATCH"),
        ({"packs": -3, "receipt": "unknown"}, "BAD_QUANTITY"),
        ({"packs": None, "receipt": "unknown"}, "MISSING_QUANTITY"),
        ({"packs": 120, "receipt": "unknown", "gate": "cancel"}, "UNSUPPORTED_STATUS"),
        ({"packs": 120, "receipt": "one", "gate": "conflict"}, "UNSUPPORTED_CONFLICT"),
    ],
)
def test_bad_citations_go_to_a_person(mini, fields, code):
    e = Extraction(**{"gate": "ok", "quantity_evidence": QTY, **fields})
    assert code in {i.code for i in check(BASE, e)}
    d = review(BASE, Situation(transfer="confirmed"), mini, e, "claude")
    assert d.action is Action.HUMAN_REVIEW and not d.can_approve


def test_a_sales_question_needs_a_later_buyer_reply():
    t = thread(("buyer", "120 bộ. Ok em"), ("sales", "Giao 2 chuyến nha chị?"))
    e = Extraction(packs=120, receipt="many", gate="ok", quantity_evidence=(span("m1", "120 bộ"),),
                   receipt_evidence=(span("m2", "Giao 2 chuyến"), span("m1", "Ok em")))  # fmt: skip
    assert "NO_AUTHORITY" in {i.code for i in check(t, e)}


def test_signed_terms_are_read_again_here():
    t = thread(("signed_po", "120 packs. Single delivery only."), ("buyer", "2 chuyến nha"))
    e = Extraction(packs=120, receipt="many", gate="ok", quantity_evidence=(span("m1", "120 packs"),), receipt_evidence=(span("m2", "2 chuyến nha"),))
    assert "BREAKS_SIGNED_TERM" in {i.code for i in check(t, e)}
    odd = thread(("signed_po", "120 packs. Delivery per annex B."), ("buyer", "2 chuyến nha"))
    assert "SIGNED_TERM_UNREAD" in {i.code for i in check(odd, e)}


def test_a_signed_revision_relaxes_the_first_order():
    t = thread(("signed_po", "120 packs. Single delivery only."), ("buyer", "Tách hai chuyến nha"), ("signed_po", "Revision 2: 120 packs. Partial shipments allowed."))
    assert signed_term(t) == "many"


def test_known_gap_a_real_quote_can_still_be_misread(mini):
    """Documented limit: the checks pass because every citation is genuine.
    The buyer agreed to two invoices. Only a person, or a better reader, sees it."""
    t = thread(("buyer", "Chốt 120 bộ"), ("sales", "Em tách hai hóa đơn nha?"), ("buyer", "Ừ tách giúp chị"))
    wrong = Extraction(packs=120, receipt="many", gate="ok", quantity_evidence=(span("m1", "120 bộ"),),
                       receipt_evidence=(span("m2", "Em tách hai hóa đơn nha?"), span("m3", "Ừ tách giúp chị")))  # fmt: skip
    assert check(t, wrong) == []
    assert review(t, Situation(transfer="closed"), mini, wrong, "claude").action is Action.TWO_DROPS
    assert rules.extract(t).receipt == "unknown"


def test_accents_typed_two_ways_still_match():
    import unicodedata

    t = thread(("buyer", unicodedata.normalize("NFD", "Lấy 120 bộ, hai chuyến cũng được")))
    e = Extraction(packs=120, receipt="many", gate="ok", quantity_evidence=(span("m1", unicodedata.normalize("NFD", "120 bộ")),),
                   receipt_evidence=(span("m1", "hai chuyến cũng được"),))  # fmt: skip
    assert check(t, e) == []
