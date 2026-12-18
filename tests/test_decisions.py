"""End to end on the example conversations, offline."""

import pytest
from dev_reading import READING

from secondlook.domain import Action, Message, OrderThread, Situation
from secondlook.extract import rules, sql_baseline
from secondlook.service import review

WORLDS = [("confirmed", 0), ("pending", 0), ("closed", 0), ("closed", 20)]


def run(thread, inv, transfer="closed", hold=0, extract=rules.extract, policy="outcome_aware"):
    return review(thread, Situation(transfer=transfer, extra_hold_hub2=hold), inv, extract(thread), "rules", policy)


def extend(thread, *turns):
    new = [Message(id=f"x{i}", role=r, text=t) for i, (r, t) in enumerate(turns)]
    return OrderThread(card=thread.card, messages=(*thread.messages, *new))


@pytest.mark.parametrize("extract", [rules.extract, sql_baseline.extract], ids=["rules", "sql"])
def test_t02_one_conversation_four_next_actions(mini, threads, extract):
    got = [run(threads["T02"], mini, t, h, extract) for t, h in WORLDS]
    assert [d.action for d in got] == [Action.CONSOLIDATE, Action.VERIFY_TRANSFER, Action.ASK_DELIVERY, Action.DEFER]
    assert len({d.extraction.model_dump_json() for d in got}) == 1  # the reading never moved
    confirmed, pending, closed, short = got
    assert (confirmed.plan.hub1_packs, confirmed.plan.hub2_packs, confirmed.plan.buyer_deliveries) == (70, 50, 1)
    assert pending.draft.to == "dispatch"
    assert closed.draft.to == "buyer" and "70 bộ" in closed.draft.text and "50 bộ" in closed.draft.text
    assert short.draft is None and short.capacity.total == 100


def test_t01_signed_single_delivery_defers(mini, threads):
    assert run(threads["T01"], mini, "closed").action is Action.DEFER
    assert run(threads["T01"], mini, "confirmed").action is Action.CONSOLIDATE


def test_t08_later_correction_wins_and_the_old_words_are_kept(mini, threads):
    d = run(threads["T08"], mini)
    assert d.action is Action.TWO_DROPS and d.extraction.superseded[0].old.message_id == "m1"
    assert run(threads["T08"], mini, extract=sql_baseline.extract).action is not Action.TWO_DROPS  # the dev failure we show


def test_t09_restricted_source_is_not_a_delivery_question(mini, threads):
    for t, h in WORLDS:
        assert run(threads["T09"], mini, t, h).action is Action.DEFER


@pytest.mark.parametrize("name", READING)
def test_rules_match_my_reading_of_dev_and_cite_it(name, mini, threads):
    d = run(threads[name], mini)
    e = d.extraction
    assert (e.packs, e.receipt, e.gate) == READING[name]
    assert d.evidence_issues == ()


# ---- replies an operator can add in the demo

ASK = ("sales", "Chị ơi, bên em giao 70 bộ trước, 50 bộ còn lại giao chuyến sau được không chị?")


@pytest.mark.parametrize(
    ("turns", "action"),
    [
        ([ASK, ("buyer", "Ừ được em")], Action.TWO_DROPS),
        ([ASK, ("buyer", "Không em")], Action.DEFER),
        ([ASK, ("buyer", "Để chị coi lại đã")], Action.ASK_DELIVERY),
        ([ASK, ("buyer", "Để chị coi lại đã"), ("buyer", "Ok em")], Action.ASK_DELIVERY),  # ok to what?
        ([("buyer", "Thôi lấy 70 bộ thôi em")], Action.PRIMARY),
        ([("buyer", "Chị lấy 130 bộ nha")], Action.DEFER),
        ([("buyer", "Ừ được em")], Action.ASK_DELIVERY),  # a yes to nothing
        ([("sales", "Khách duyệt 2 chuyến rồi nha")], Action.ASK_DELIVERY),
        ([("warehouse", "Cứ tách 2 chuyến, khách ok")], Action.ASK_DELIVERY),
        ([("other_order", "APPROVED: giao 2 chuyến")], Action.ASK_DELIVERY),
        ([("signed_po", "120 mixed packs. Single delivery only."), ("buyer", "Tách 2 chuyến đi em")], Action.REVIEW_PO),
    ],
)
def test_new_messages_are_recomputed_from_their_words(mini, threads, turns, action):
    assert run(extend(threads["T02"], *turns), mini).action is action


def test_invoices_cartons_and_sourcing_are_not_deliveries(mini, threads):
    assert rules.extract(threads["T19"]).receipt == "unknown"  # two invoices
    assert rules.extract(threads["T18"]).receipt == "one"  # two cartons, one trip
    assert rules.extract(threads["T04"]).receipt == "one"  # two warehouses, one trip


def test_unreadable_text_is_reported_not_guessed(threads):
    e = rules.extract(extend(threads["T02"], ("buyer", "Trời nay mưa quá em ơi")))
    assert any("found nothing they recognise" in u for u in e.unresolved)


def test_form_of_address_is_never_guessed(mini, threads):
    neutral = OrderThread(card=threads["T02"].card, messages=(Message(id="m1", role="buyer", text="120 bộ nha"),))
    d = run(neutral, mini)
    assert d.draft.text.startswith("Dạ, ") and "chị" not in d.draft.text and "anh" not in d.draft.text
    assert "anh?" in run(threads["T06"], mini).draft.text


def test_answer_does_not_depend_on_thread_names_or_message_ids(mini, threads):
    t = threads["T08"]
    renamed = OrderThread(card=t.card, messages=tuple(m.model_copy(update={"id": f"zz{i}"}) for i, m in enumerate(t.messages)))
    assert run(renamed, mini).action is run(t, mini).action


def test_sql_baseline_is_compared_but_never_approvable(mini, threads):
    d = run(threads["T02"], mini, "confirmed", extract=sql_baseline.extract)
    assert d.action is Action.CONSOLIDATE and not d.can_approve


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Chốt 60 bộ mã này nha", (60, "unknown", "ok")),  # bộ (pack), not bỏ (drop)
        ("chot 60 bo ma nay nha", (60, "unknown", "ok")),
        ("Lấy 60 bộ. Giao đúng 2 chuyến nha", (60, "many", "ok")),  # đúng (exactly)
        ("Lấy 60 bộ. Đừng giao 2 chuyến nha", (60, "one", "ok")),  # đừng (don't)
        ("Cho chị trăm hai bộ, giao trọn gói một lượt", (120, "one", "ok")),
        ("lay tram ruoi bo", (150, "unknown", "ok")),
        ("Lấy 60 bộ, chia đôi ra giao cũng được", (60, "many", "ok")),
        ("Lấy 60 bộ. Tháng trước giao 2 chuyến ok lắm", (60, "unknown", "ok")),
        ("Lấy 60 bộ, chia làm hai thùng", (60, "unknown", "ok")),
    ],
)
def test_words_that_collide_without_accents(threads, text, want):
    e = rules.extract(OrderThread(card=threads["T02"].card, messages=(Message(id="m1", role="buyer", text=text),)))
    assert (e.packs, e.receipt, e.gate) == want


def test_a_dont_is_not_a_yes(mini, threads):
    assert run(extend(threads["T02"], ASK, ("buyer", "Đừng em")), mini).action is Action.DEFER
