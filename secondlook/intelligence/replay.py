"""Private records of model calls, and a provider that answers from them for free."""

import json
import os
from collections import defaultdict
from pathlib import Path

from .provider import Failure, Usage, digest, request_id


class Recorder:
    """One line per call in calls.jsonl. Prompts and schemas are stored once, by hash.

    Records hold customer text (already masked) and raw model output, so the folder is private to
    this account and belongs outside the repository or in an ignored one. No key or header is kept.
    """

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.fixed, self.context, self.calls = {}, {}, 0
        known = self.folder / "fixed.json"
        if known.exists():
            self.fixed = json.loads(known.read_text(encoding="utf-8"))
        self.recent = []

    def append(self, name, row):
        path = self.folder / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def __call__(self, record):
        row = dict(record)
        for name in ("system", "schema"):
            text = row.pop(name)
            text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
            key = digest(text)[:16]
            row[f"{name}_sha"] = key
            if key not in self.fixed:
                self.fixed[key] = text
                (self.folder / "fixed.json").write_text(json.dumps(self.fixed, ensure_ascii=False, indent=1), encoding="utf-8")
        self.calls += 1
        row = {"n": self.calls, **self.context, **row}
        self.recent.append(row)
        self.append("calls.jsonl", row)


class Recorded:
    """Answers exactly as the recorded run did. A request it hasn't seen fails and is never guessed."""

    mode = "replay"
    rates = (0, 0)

    def __init__(self, *paths):
        self.rows, self.model = defaultdict(list), "recorded"
        for path in paths:
            for line in Path(path).read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                self.rows[r["request"]].append(r)
                self.model = r["model"]

    def generate(self, system, data, schema):
        rows = self.rows.get(request_id(system, data, schema))
        if not rows:
            raise Failure("not_recorded")
        r = rows.pop(0) if len(rows) > 1 else rows[0]
        if r["raw"] is None or r["code"] not in ("ok", "invalid_output"):
            raise Failure(r["code"])
        return Usage(r["raw"], 0, 0, detail={"stop": r["stop"]})
