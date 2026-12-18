"""What the running application is not allowed to know or touch."""

import ast
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = ("gold", "grader_only", "authoring.txt", "eval/", "cases/test", "threads.jsonl", "CONVERSATIONS", "scoring")


def test_runtime_code_never_mentions_answer_files():
    for f in (ROOT / "secondlook").rglob("*.py"):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                assert not any(x in n.value for x in FORBIDDEN), f"{f.name}: {n.value!r}"
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in n.names] + [getattr(n, "module", "") or ""]
                assert not any(x.split(".")[0] in ("scoring", "eval", "experiments") for x in names), f.name


def test_no_branch_on_example_names():
    import re

    for f in (ROOT / "secondlook").rglob("*.py"):
        code = "\n".join(line.split("#")[0] for line in f.read_text(encoding="utf-8").splitlines())
        for n in ast.walk(ast.parse(code)):
            if isinstance(n, ast.Compare):
                assert not re.search(r"'T\d\d'", ast.unparse(n)), f.name


def test_supplied_files_are_unchanged():
    changed = []
    for line in (ROOT / "reports" / "supplied_files.sha256").read_text().splitlines():
        want, name = line.split(maxsplit=1)
        p = ROOT / name.strip().removeprefix("*")
        if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() != want:
            changed.append(name)
    # README and .gitignore are extended; the supplied README is kept in docs/.
    assert set(changed) <= {"./README.md", "./.gitignore"}


def test_app_examples_exclude_the_test_partition():
    from secondlook.cases import examples

    assert {split for split, _ in examples().values()} == {"demo", "dev"}
    assert len(examples()) == 26
