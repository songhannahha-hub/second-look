"""My own reading of the 26 demo and dev threads, written from POLICY.md and the
messages before looking at the supplied answer key.

It is a second annotation, not ground truth. ``scoring/score.py agreement``
reports how often it matches the key without printing the key. A Vietnamese
speaker still needs to check both.

thread: (packs, receipt, gate)
"""

READING = {
    "T01": (120, "one", "ok"),
    "T02": (120, "unknown", "ok"),
    "T03": (120, "many", "ok"),
    "T04": (120, "one", "ok"),
    "T05": (60, "unknown", "ok"),
    "T06": (120, "unknown", "ok"),
    "T07": (120, "one", "ok"),
    "T08": (120, "many", "ok"),
    "T09": (120, "primary", "ok"),
    "T10": (120, "unknown", "cancel"),
    "T11": (None, "unknown", "unit"),
    "T12": (40, "unknown", "ok"),
    "T13": (120, "unknown", "check"),
    "T14": (120, "one", "conflict"),
    "T15": (130, "many", "ok"),
    "T16": (120, "one", "ok"),
    "T17": (60, "many", "ok"),
    "T18": (60, "one", "ok"),
    "T19": (60, "unknown", "ok"),
    "T20": (60, "unknown", "ok"),
    "T21": (60, "primary", "ok"),
    "T22": (None, "unknown", "unit"),
    "T23": (60, "one", "ok"),
    "T24": (60, "many", "ok"),
    "T25": (60, "unknown", "cancel"),
    "T26": (60, "unknown", "check"),
}
