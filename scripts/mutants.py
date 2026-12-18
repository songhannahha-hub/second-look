"""Break the code on purpose and check that the tests notice.

Each mutant is a plausible mistake. Runs against a temporary copy.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MUTANTS = [
    ("policy.py", 'if w.receipt == "primary":', 'if False:', "ignore a hub-1-only buyer"),
    ("policy.py", "if packs > hub1 + hub2 or hub1 == 0:", "if packs > hub1 + hub2 + 1 or hub1 == 0:", "oversell by one pack"),
    ("policy.py", 'if situation.transfer == "pending":', "if False:", "ask the buyer before dispatch"),
    ("capacity.py", "on_hand - qc - reserved - local", "on_hand - reserved - local", "count stock on quality hold"),
    ("capacity.py", "extra_hold_hub2 if hub == 2 else 0", "extra_hold_hub2", "apply a hub 2 hold to both hubs"),
    ("evidence.py", "elif m.role != \"sales\" or last_buyer < i:", "elif False:", "let anyone grant permission"),
    ("evidence.py", "elif not s.quote.strip() or _nfc(s.quote) not in m.text:", "elif False:", "accept invented quotes"),
    ("sandbox.py", "if moved or not now.can_approve or now.plan is None:", "if now.plan is None:", "apply a stale approval"),
    ("sandbox.py", 'self._held(thread.card, exclude=case_id)', "{}", "forget other orders' holds"),
    ("extract/rules.py", "asked = None\n        # warehouse", "pass\n        # warehouse", "let a yes answer an old question"),
    ("service.py", "can_approve=route.action in ACTIONABLE and not issues", "can_approve=route.action in ACTIONABLE", "approve without evidence"),
]  # fmt: skip

alive = 0
for file, old, new, what in MUTANTS:
    with tempfile.TemporaryDirectory() as tmp:
        box = Path(tmp) / "kit"
        shutil.copytree(ROOT, box, ignore=shutil.ignore_patterns(".venv", "full", "runs", ".local", "__pycache__", "img"))
        (box / "full").symlink_to(ROOT / "full")
        f = box / "secondlook" / file
        src = f.read_text(encoding="utf-8")
        assert src.count(old) == 1, f"mutant is out of date: {what}"
        f.write_text(src.replace(old, new), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "pytest", "-x", "--deselect", "tests/test_experiment.py::test_committed_results_still_reproduce", "-p", "no:cacheprovider"], cwd=box, capture_output=True, text=True)
        caught = r.returncode == 1
        alive += not caught
        first = next((x for x in r.stdout.splitlines() if x.startswith("FAILED")), "").removeprefix("FAILED ").split(" - ")[0]
        print(f"{'caught  ' if caught else 'SURVIVED'}  {what:38} {first}")
print(f"\n{len(MUTANTS) - alive} of {len(MUTANTS)} deliberate mistakes caught")
raise SystemExit(bool(alive))
