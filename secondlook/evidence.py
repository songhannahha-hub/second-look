"""Checks on an extraction before anything acts on it.

These catch invented sources, words borrowed from someone without authority,
numbers that are not in the cited text, and terms that contradict a signed
order. They cannot prove a correct quote was *understood* correctly: "Ừ" to a
question about invoices is a real quote. That gap is why a person approves.
"""

from __future__ import annotations

import re

from .domain import AUTHORITY, Extraction, Issue, Message, OrderThread, Span
from .extract.rules import PO_MANY, PO_ONE, WORDS, fold


def check(thread: OrderThread, ex: Extraction) -> list[Issue]:
    if not ex.cites_evidence:
        return [Issue(code="NO_EVIDENCE", message="This extractor does not say which words support its result.")]
    out: list[Issue] = []

    def bad(code: str, message: str) -> None:
        out.append(Issue(code=code, message=message))

    def authority(spans: tuple[Span, ...], what: str) -> set[str]:
        """Roles that really are cited. Our own question may be quoted, but only
        together with a buyer's reply that comes after it."""
        roles: set[str] = set()
        cited: list[tuple[int, Message]] = []
        for s in spans:
            m = thread.message(s.message_id)
            if m is None:
                bad("UNKNOWN_MESSAGE", f"{what} cites message '{s.message_id}', which is not in this thread.")
            elif not s.quote.strip() or _nfc(s.quote) not in m.text:
                bad("QUOTE_NOT_FOUND", f"{what} quotes words that are not in message {m.id}.")
            else:
                cited.append((thread.messages.index(m), m))
        last_buyer = max((i for i, m in cited if m.role == "buyer"), default=-1)
        for i, m in cited:
            if m.role in AUTHORITY:
                roles.add(m.role)
            elif m.role != "sales" or last_buyer < i:
                bad("NO_AUTHORITY", f"{what} relies on a {m.role.replace('_', ' ')} message, which cannot bind this order.")
        return roles

    qty_roles = authority(ex.quantity_evidence, "The quantity")
    rec_roles = authority(ex.receipt_evidence, "The delivery term")
    gate_roles = authority(ex.gate_evidence, "The order status")

    if ex.packs is not None:
        if ex.packs <= 0 or ex.packs > 100_000:
            bad("BAD_QUANTITY", "The quantity is not a plausible positive number of packs.")
        elif not qty_roles:
            bad("UNSUPPORTED_QUANTITY", "No buyer or purchase order text supports the quantity.")
        elif not _derivable(ex.packs, [s.quote for s in ex.quantity_evidence]):
            bad("QUANTITY_MISMATCH", f"{ex.packs} packs does not follow from the cited numbers.")
    elif ex.gate == "ok":
        bad("MISSING_QUANTITY", "The order is marked valid but has no quantity.")

    if ex.receipt != "unknown" and not rec_roles:
        bad("UNSUPPORTED_TERM", "No buyer or purchase order text supports the delivery term.")
    if ex.gate in ("cancel", "check") and "buyer" not in gate_roles:
        bad("UNSUPPORTED_STATUS", "No buyer text supports this order status.")
    if ex.gate == "conflict" and not {"buyer", "signed_po"} <= gate_roles:
        bad("UNSUPPORTED_CONFLICT", "A conflict needs both the signed order and the buyer's message.")

    # Signed terms are formulaic English, so read them again here rather than
    # take any extractor's word for them.
    signed = signed_term(thread)
    if signed == "one" and ex.receipt == "many" and ex.gate == "ok":
        bad("BREAKS_SIGNED_TERM", "The signed order requires one delivery.")
    if signed == "unclear" and ex.receipt == "many" and "signed_po" not in rec_roles:
        bad("SIGNED_TERM_UNREAD", "There is a signed order whose delivery terms these checks cannot read.")
    return out


def signed_term(thread: OrderThread) -> str | None:
    """The latest signed order's delivery term: one, many, silent, unclear or None."""
    term = None
    for m in thread.messages:
        if m.role == "signed_po":
            f = fold(m.text)
            if PO_ONE.search(f):
                term = "one"
            elif PO_MANY.search(f):
                term = "many"
            elif re.search(r"partial|split|deliver|ship|consign", f):
                term = "unclear"
            else:
                term = term or "silent"
    return term


def _nfc(text: str) -> str:
    import unicodedata

    return unicodedata.normalize("NFC", text)


def _derivable(packs: int, quotes: list[str]) -> bool:
    """Could this total come from the cited numbers? Allows tens, sums,
    differences and pieces divided by three. Rejects numbers from nowhere."""
    nums: set[int] = set()
    for q in quotes:
        for m in re.finditer(rf"\b(\d{{1,6}}|{'|'.join(WORDS)})(?:\s+(chuc|tram))?\b", fold(q).replace(",", "").replace(".", " ")):
            n = int(m[1]) if m[1].isdigit() else WORDS[m[1]]
            nums.add(n * {"chuc": 10, "tram": 100, None: 1}[m[2]])
    direct = nums | {n // 3 for n in nums if n % 3 == 0}
    pairs = {a + b for a in nums for b in nums if a != b} | {a - b for a in nums for b in nums}
    return packs in direct | pairs
