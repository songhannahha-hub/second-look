"""What else is in a message that says yes?

An acceptance covers the exact offer and nothing more. Instead of looking for warning words, this
removes everything a plain yes may contain (agreement, politeness, the offer's own terms) and
shows a person whatever is left. New ways of adding a term therefore stop the first tap too.
"""

import re
import unicodedata

from .scope import clauses, flat
from .wording import color

# A yes that depends on something isn't a yes yet. It needs new terms, so there is no override.
CONDITION = re.compile(
    r"\b(neu|chi khi|mien la|mien sao|voi dieu kien|tru khi|tru phi|voi lai phai|if|unless|provided|providing|as long as|so long as|only when|on condition|assuming|otherwise)\b"
)
# Longer phrases first. They are removed before single words.
PHRASES = [
    r"dong y( het| luon| hoan toan)?", r"nhat tri", r"chuan( roi)?", r"tuyet( voi| qua)?", r"xac nhan", r"tien hanh",
    r"(cam|cham) on( nhieu)?", r"duoc roi", r"vay (di|nha|nhe|la duoc)", r"the (di|nha|nhe)", r"lam (luon|vay|di)( di)?",
    r"cu (vay|the)( ma lam| di| lam)?", r"cho hang", r"may qua", r"kip roi", r"nhu (vay|the|tren|em (noi|bao|gui)|shop (noi|bao|gui))",
    r"khong (sao|van de gi|co gi)( dau)?", r"yen tam", r"chap (nhan|thuan)", r"dung (y|roi|vay|the)", r"(dat|len|lam) (don )?(di|luon|nha|nhe|em)",
    r"cung (duoc|ok\w*|dc)", r"phai (khong|ko|hong|k)( em| anh| chi| shop)?", r"(ok\w* |dong y )?voi (gia|lich|don|tong|muc) (nay|do|tren)", r"(cho|doi) (hang|em|shop)( nha| nhe| ne)?",
    r"(on|from) (my|our) (side|end)", r"i'?m in", r"count me in", r"(this|that|the) (schedule|plan|price|order|total)", r"i('ll| will) take (it|them|that)", r"we have a deal", r"consider it done",
    r"thong nhat", r"hop ly", r"(lay|gui|lam) (hang|don nay|giup)( di)?", r"(chot|lam) le", r"see you", r"happy with", r"place the order", r"that'?s a yes( from (me|us))?",
    r"(xin )?chot (don |gia |lich )?(nay|do|tren|vay|luon|giup|lai)?",
    r"sounds? (good|great|fine|perfect)", r"looks? (good|great|fine|perfect)", r"(all|that'?s|is|are|it'?s) (good|fine|ok|okay|perfect|great|correct|right)",
    r"go (ahead|for it)", r"(that )?works( for me)?", r"let'?s (do it|do this|do that|go)", r"book it", r"thank you( so much| very much)?",
    r"thanks( so much| a lot| again)?", r"looking forward to (it|this|that|them)", r"as (offered|you said|discussed|agreed)", r"no problem", r"of course",
    r"please (confirm|proceed|go ahead)", r"i('m| am) (happy|good|ok|okay|fine) with",
]  # fmt: skip
WORDS = set(
    """ok oke okay okie oki okela oce uh uhm uhu um u uk vang da yes yep yeah yup ya sure deal done agree agreed accept accepted confirm
    confirmed perfect great good fine cool nice awesome correct right absolutely definitely alright approved approve ordered wonderful excellent brilliant lovely exactly indeed yay duyet dung cung iu yeu chot chuan duoc dc dk
    em anh chi shop ban minh co chu bac di con chau ad ban toi tui tao moi nguoi
    a ah ha nha nhe nhen nghen nghe ne ni oi luon roi vay the di thoi_ do day la thi va voi cho giup gium dum voi_ hihi haha hehe hi
    don hang nay do hang nhan giao ca het tat
    the that this it is to i we us me you my our your and for please now then all both everything order offer total delivery deliveries
    shipping price a an of on in at with_ will be are so just_ very""".split()
) - {"thoi_", "voi_", "with_", "just_"}
ASKING = set("""xin voi bao nhieu may tong tien gia ship phi gui cho biet khi nao luc ngay lich sao how much what when which can could you send tell me know
    total price cost shipping fee date cai co khong ko k vay the nhi""".split())  # fmt: skip
# Without accents these read as two different words, and one of them changes the order: "bộ" is a
# set but "bỏ" is remove, "chị" is the customer but "chỉ" is only. Accented text must match exactly.
EXACT = {
    "bo": {"bộ"}, "chi": {"chị"}, "cho": {"cho"}, "do": {"đó", "do"}, "quan": {"quần"}, "co": {"cô", "có"},
    "tru": set(), "dung": {"đúng"}, "duyet": {"duyệt"}, "cung": {"cũng"}, "ca": {"cả"}, "la": {"là"}, "the": {"thế", "the"}, "nhan": {"nhận"}, "voi": {"với"}, "tao": {"tao"},
}
TRAPS = {"đổi", "đừng", "dừng", "bỏ", "chỉ", "đỏ"}
DAYS = {
    0: ("thu hai", "thu 2", "t2", "monday", "mon"), 1: ("thu ba", "thu 3", "t3", "tuesday", "tue", "tues"),
    2: ("thu tu", "thu 4", "t4", "wednesday", "wed"), 3: ("thu nam", "thu 5", "t5", "thursday", "thu", "thurs"),
    4: ("thu sau", "thu 6", "t6", "friday", "fri"), 5: ("thu bay", "thu 7", "t7", "saturday", "sat"),
    6: ("chu nhat", "cn", "sunday", "sun"),
}  # fmt: skip
MONEY = re.compile(
    r"(?<![\w.,])(?:(?P<tr>\d{1,3}) ?(?:tr|trieu|m|cu)(?: ?(?P<rest>\d{1,3})(?: ?k)?)?|(?P<k>\d{1,3}(?:[.,]\d{3})?|\d{4,5}) ?(?:k|nghin|ngan)"
    r"|(?P<full>\d{1,3}(?:[.,]\d{3})+|\d{5,9}))(?: ?(?:d|dong|vnd))?(?!\w)"
)


def amount(m):
    if m["tr"]:
        rest = m["rest"] or ""
        return int(m["tr"]) * 1_000_000 + (int(rest) * 10 ** (6 - len(rest)) if rest else 0)
    if m["k"]:
        return int(re.sub(r"[.,]", "", m["k"])) * 1000
    return int(re.sub(r"[.,]", "", m["full"]))


EVERYTHING = r"\b(all|everything|both|whole|het|tat ca|ca don|toan bo)\b"


def swapped(offer, plain, known):
    """'8 đen 7 trắng' uses the offer's own numbers on the wrong colours."""
    amounts = {}
    for x in offer.order.lines:
        for name in color(x.color):
            if name:
                parts = {x.quantity} | {d.items[x.id] for d in offer.plan.drops if x.id in d.items}
                amounts.setdefault(flat(name), set()).update(parts)
    if not amounts:
        return
    names = "|".join(sorted(map(re.escape, amounts), key=len, reverse=True))
    marks = [
        (m, int(m[0]) if m[0].isdigit() else m[0])
        for m in re.finditer(rf"\b({names})\b|(?<![\w.,/])\d{{1,4}}(?![\w.,/]*\d)", plain)
    ]

    def pairs(number_first):
        out = []
        for (m, a), (n, b) in zip(marks, marks[1:]):
            near = len(plain[m.end() : n.start()].split()) <= 3
            if near and isinstance(a, int) == number_first and isinstance(b, int) != number_first:
                num, tone, at = (a, b, m) if number_first else (b, a, n)
                out.append((num in amounts[tone], at))
        return out

    # "7 đen 8 trắng" or "đen 7 trắng 8". Whichever comes first sets the pattern.
    for ok, m in pairs(isinstance(marks[0][1], int)) if marks else []:
        if not ok:
            known[m.start() : m.end()] = [None] * (m.end() - m.start())


def partial(offer, shop, plain, known, money):
    """A yes that names only part of the offer may be a yes to that part.

    "Ok đen nha" uses nothing but the offer's own words. If any colour, size, item, day, count or
    amount is named, the whole set has to be, or the merchant takes a look.
    """

    def flag(spots):
        for a, b in spots:
            known[a:b] = [None] * (b - a)

    def named(options):
        """options: {thing: names}. Flags what is named when some of the things are not."""
        found = {}
        for thing, names in options.items():
            spots = [m.span() for n in names if n for m in re.finditer(rf"\b{re.escape(n)}\b", plain)]
            if spots:
                found[thing] = spots
        if found and len(found) < len(options):
            flag([x for spots in found.values() for x in spots])

    lines, drops = offer.order.lines, offer.plan.drops
    named({c: {flat(n) for n in color(c)} for c in {x.color for x in lines if x.color}})
    named({z: {f"size {z.casefold()}"} for z in {x.size for x in lines if x.size}})
    named({d.day: DAYS[d.day.weekday()] for d in drops})
    own = {}
    for key in {x.product for x in lines if x.product}:
        p = shop.products.get(key)
        own[key] = {w for n in ((p.name, p.name_en) if p else ()) if n for w in flat(n).split()} - {"bo", "set", "ao", "quan"}
    if len(own) > 1:
        named({k: v - set().union(*(o for j, o in own.items() if j != k)) for k, v in own.items()})
    counts = [
        m for m in re.finditer(r"(?<![\w.,/])\d{1,4}(?![\w.,/]*\d)", plain)
        if not re.search(r"(thu |ngay |\bt|/ ?|(jan|dec|january|december|thang) )$", plain[: m.start()])
        and not re.match(r" ?(/|lan\b|chuyen|dot\b|deliver|trip|shipment|k\b|(tr|trieu)\b|jan|dec|thang|st\b|nd\b|rd\b|th\b)", plain[m.end():])
    ]  # fmt: skip
    priced = [m.span() for m in MONEY.finditer(plain)]
    counts = [m for m in counts if not any(a <= m.start() < b for a, b in priced)]
    said = {int(m[0]) for m in counts}
    whole = ({sum(x.quantity for x in lines)}, {x.quantity for x in lines}, {sum(d.items.values()) for d in drops})
    if said and not any(w <= said for w in whole):
        flag([m.span() for m in counts])
    amounts = [m for m in MONEY.finditer(plain) if amount(m) in money]
    if amounts and offer.plan.total not in {amount(m) for m in amounts}:
        flag([m.span() for m in amounts])
    # "All in white" claims one thing about everything.
    if len({x.color for x in lines}) > 1:
        flag([m.span() for m in re.finditer(rf"{EVERYTHING}(?: (in|mau|do))? ({'|'.join(re.escape(flat(n)) for x in lines for n in color(x.color) if n)})\b", plain)])


def misplaced(plan, plain, known, text):
    """Restated terms must also be put together the way the offer has them.

    "All 15 on Wednesday" uses only words from an offer of 13 on Wednesday and 2 on Saturday.
    """
    if len(plan.drops) < 2:
        return
    for a, b in clauses(text):
        piece = plain[a:b]
        days = []
        for d in plan.drops:
            at = [m.start() for name in DAYS[d.day.weekday()] for m in re.finditer(rf"\b{name}\b", piece)]
            if at:
                days.append((min(at), d))
        numbers = [m for m in re.finditer(r"(?<![\w.,])\d{1,4}(?![\w.,]*\d)", piece) if all(known[a + m.start() : a + m.end()])]
        numbers = [m for m in numbers if not re.search(r"(thu |ngay |t|/ ?)$", piece[: m.start()]) and not re.match(r" ?(/|lan|chuyen|dot|deliver|trip|k\b|(tr|trieu)\b)", piece[m.end():])]
        if len(days) == 1:
            d = days[0][1]
            fits = {sum(d.items.values()), *d.items.values()}
            wrong = [m for m in numbers if int(m[0]) not in fits] or [m for m in [re.search(EVERYTHING, piece)] if m]
        else:
            order = [sum(d.items.values()) for _, d in sorted(days, key=lambda x: x[0])]
            told = [int(m[0]) for m in numbers]
            wrong = numbers if days and len(told) == len(order) and told != order else []
        for m in wrong:
            known[a + m.start() : a + m.end()] = [None] * (m.end() - m.start())


def leftover(text, offer, shop, asked=()):
    """Words that neither agree nor restate the offer. Returns (fragments, conditional)."""
    text = unicodedata.normalize("NFC", text)
    plain = flat(text)
    known = [False] * len(plain)

    def clear(m):
        known[m.start() : m.end()] = [True] * (m.end() - m.start())

    plan = offer.plan
    # Restated terms count only when they are the offer's own.
    money = {plan.total, plan.goods, plan.shipping, *plan.prices.values(), *(plan.prices.get(x.id, 0) * x.quantity for x in offer.order.lines)} if offer.scope == "full" else set()
    for m in MONEY.finditer(plain):
        if amount(m) in money:
            clear(m)
    for d in {d.day for d in plan.drops}:
        for name in DAYS[d.weekday()]:
            for m in re.finditer(rf"\b(ngay |on )?{name}\b", plain):
                clear(m)
        for m in re.finditer(rf"\b(ngay )?0?{d.day} ?[/-] ?0?{d.month}\b|\bngay 0?{d.day}\b|\b{d.day}(st|nd|rd|th)?\b(?= (jan|dec|thang|january|december))|\b(jan|dec|january|december|thang (1|12)) ?{d.day}?\b", plain):
            clear(m)
    counts = {sum(d.items.values()) for d in plan.drops} | {x.quantity for x in offer.order.lines} | {sum(x.quantity for x in offer.order.lines)}
    things = {"bo", "cai", "set", "sets", "piece", "pieces", "mon", "item", "items"}
    for x in offer.order.lines:
        for name in color(x.color):
            things |= set(flat(name).split())
        p = shop.products.get(x.product)
        things |= {w for n in ((p.name, p.name_en) if p else ()) if n for w in flat(n).split()}
        if x.size:
            things |= {x.size.casefold(), "size"}
    for m in re.finditer(r"(?<![\w.,])\d{1,4}(?![\w.,]*\d)", plain):
        after = re.match(r" ?(\w+)", plain[m.end():])
        unit = after[1] if after else ""
        trips = unit in ("lan", "chuyen", "dot", "deliveries", "trips", "delivery", "trip") and int(m[0]) == len(plan.drops)
        if trips:
            known[m.start() : m.end() + after.end()] = [True] * (m.end() + after.end() - m.start())
        elif int(m[0]) in counts and unit not in ("k", "tr", "h", "gio", "pm", "am", "thang", "month", "months", "percent"):
            clear(m)
    n = len(plan.drops)
    for m in re.finditer(r"\b(mot|hai|one|two) (lan|chuyen|dot|deliver(y|ies)|trips?|shipments?)\b", plain):
        if {"mot": 1, "one": 1, "hai": 2, "two": 2}[m[1]] == n:
            clear(m)
    for p in PHRASES:
        for m in re.finditer(rf"\b{p}\b", plain):
            # "đợi hàng" waits for the goods, "đổi hàng" exchanges them. "đừng" is not "đúng".
            if not TRAPS & set(re.findall(r"\w+", text[m.start() : m.end()].casefold())):
                clear(m)
    # Checked last. These mark words again that were cleared one at a time.
    swapped(offer, plain, known)
    misplaced(plan, plain, known, text)
    partial(offer, shop, plain, known, money)
    fine = WORDS | things | {"tong", "tien", "ship", "phi", "gia", "vnd", "dong"} | (ASKING if asked else set())
    accented = plain != text.casefold().replace("đ", "d")
    tones = {t for x in offer.order.lines for t in color(x.color)[0].split()}

    def plain_word(a, b):
        word, seen = plain[a:b], text[a:b].casefold()
        if None in known[a:b]:
            return False
        if word not in fine:
            return False
        if word not in EXACT:
            return True
        if accented and seen != word:
            return seen in EXACT[word] or seen in tones
        # Typed without accents. "bo" is a set only after a number, and "quan 7" is a district.
        if word == "bo":
            return re.search(r"\d ?$", plain[:a]) is not None
        return word != "quan" or not re.match(r" ?\d", plain[b:])

    left = []
    for a, b in clauses(text):
        at = [
            m.span()
            for m in re.finditer(r"[a-z0-9%$]+(?:['’][a-z]+)?", plain[a:b])
            if not all(known[a + m.start() : a + m.end()])
            and not plain_word(a + m.start(), a + m.end())
        ]
        if at:
            left.append(text[a + at[0][0] : a + at[-1][1]].strip())
    return left, bool(CONDITION.search(plain))
