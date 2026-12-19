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

def run_tests(directory: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-x", "--deselect",
         "tests/test_experiment.py::test_committed_results_still_reproduce", "-p", "no:cacheprovider"],
        cwd=directory, capture_output=True, text=True,
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        box = Path(tmp) / "kit"
        ignore = shutil.ignore_patterns(".git", ".venv", "full", "runs", ".local", ".env*", "private",
                                       "__pycache__", ".hypothesis", ".pytest_cache", "img")
        shutil.copytree(ROOT, box, ignore=ignore)
        if (ROOT / "full").exists():
            (box / "full").symlink_to(ROOT / "full")

        # Run the same selection on the same snapshot before introducing a defect.
        # An existing failure must never be counted as a caught mutation.
        clean = run_tests(box)
        if clean.returncode:
            print(clean.stdout, clean.stderr, file=sys.stderr)
            raise SystemExit("Unmodified tests failed. No mutation score was produced.")
        print("Unmodified baseline passed.", flush=True)
        caught = 0
        for file, old, new, what in MUTANTS:
            f = box / "secondlook" / file
            src = f.read_text(encoding="utf-8")
            if src.count(old) != 1:
                raise SystemExit(f"Mutation is out of date: {what}")
            f.write_text(src.replace(old, new), encoding="utf-8")
            try:
                result = run_tests(box)
            finally:
                f.write_text(src, encoding="utf-8")
            first = next((x for x in result.stdout.splitlines() if x.startswith("FAILED tests/")), "")
            if result.returncode and (result.returncode != 1 or not first):
                print(result.stdout, result.stderr, file=sys.stderr)
                raise SystemExit(f"Test infrastructure failed during mutation: {what}")
            if result.returncode == 1:
                caught += 1
            print(f"{'caught  ' if first else 'SURVIVED'}  {what:38} {first[7:].split(' - ')[0]}", flush=True)
    print(f"\n{caught} of {len(MUTANTS)} deliberate mistakes caught")
    return int(caught != len(MUTANTS))


if __name__ == "__main__":
    raise SystemExit(main())
