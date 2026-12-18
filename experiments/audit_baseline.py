"""How many of the supplied SQL's phrase rules fire only on test conversations?

Prints match counts. Never prints a conversation.
"""

import re

import duckdb

from secondlook.capacity import ROOT


def audit() -> list[tuple[str, str, int, int]]:
    sql = (ROOT / "conversation_baseline.sql").read_text(encoding="utf-8")
    db = duckdb.connect()
    files = [str(ROOT / "cases" / f"{s}.jsonl") for s in ("demo", "dev", "test")]
    db.execute("CREATE TEMP TABLE inputs AS FROM read_json_auto(?, format='newline_delimited')", [files])
    db.execute("""CREATE TEMP TABLE txt AS SELECT DISTINCT thread, split = 'test' AS held,
        lower(strip_accents(list_aggregate([t.text FOR t IN turns IF t.role = 'buyer'], 'string_agg', ' '))) AS msg,
        lower(list_aggregate([t.text FOR t IN turns IF t.role = 'signed_po'], 'string_agg', ' ')) AS po FROM inputs""")
    out = []
    for col, rx in re.findall(r"(?:regexp_matches|contains)\((msg|po),'([^']+)'\)", sql):
        for p in re.split(r"\|(?![^(]*\))", rx):
            seen, held = db.execute(
                f"SELECT count(*) FILTER (NOT held), count(*) FILTER (held) FROM txt WHERE regexp_matches({col}, ?)", [p]
            ).fetchall()[0]
            out.append((col, p, seen, held))
    return out


if __name__ == "__main__":
    rows = audit()
    print(f"{'phrase rule':36}{'demo+dev':>9}{'test':>6}")
    for col, p, a, b in rows:
        print(f"{col + ': ' + p:36}{a:>9}{b:>6}{'   only test' if b and not a else ''}")
    n = sum(1 for *_, a, b in rows if b and not a)
    print(f"\n{n} of {len(rows)} phrase rules match test conversations and nothing in demo or dev.")
