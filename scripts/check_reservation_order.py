"""Re-run only the existing unordered reservations join, outside frozen data."""

import hashlib
import json
import sys
import tempfile
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(folder):
    frozen = {
        name.removeprefix("./full/"): digest
        for digest, name in (
            line.split()
            for line in (ROOT / "reports/supplied_files.sha256")
            .read_text()
            .splitlines()
        )
        if name.startswith("./full/")
    }
    query = (
        (ROOT / "generate.py")
        .read_text()
        .split("table('reservations',")[1]
        .split('"""')[1]
    )
    baseline = folder / "reservations.parquet"
    name = baseline.name
    with tempfile.TemporaryDirectory() as tmp, duckdb.connect() as db:
        db.execute("SET threads=2; SET memory_limit='1GB'")
        for table in ("orders", "lines", "components", "reservations"):
            path = folder / (table + ".parquet")
            if table != "reservations" and sha(path) != frozen[path.name]:
                raise ValueError(f"Different input {table}")
            db.read_parquet(str(path)).create_view(table)
        print("DuckDB", duckdb.__version__, "baseline", sha(baseline))
        seen = set()
        for n in range(30):
            f = Path(tmp) / f"attempt{n}.parquet"
            db.execute(
                f"COPY ({query}) TO '{f}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 100000)"
            )
            digest = sha(f)
            if digest in seen:
                continue
            seen.add(digest)
            db.read_parquet(str(f)).create_view("fresh", replace=True)
            diff = db.execute(
                "select count(*) from ((from reservations except all from fresh) union all (from fresh except all from reservations))"
            ).fetchone()[0]
            moved = db.execute(
                "select count(*) from reservations a positional join fresh b where a.line_id!=b.line_id or a.sku!=b.sku"
            ).fetchone()[0]
            manifest = json.loads((folder / "manifest.json").read_text())
            manifest[name]["sha256"] = digest
            match = (
                hashlib.sha256(json.dumps(manifest, indent=2).encode()).hexdigest()
                == frozen["manifest.json"]
            )
            print(
                digest,
                "multiset delta",
                diff,
                "line/SKU positions changed",
                moved,
                "matches frozen manifest",
                match,
            )
            if diff:
                raise ValueError("Logical rows changed")
            if len(seen) > 1 and frozen[name] in seen:
                return
        raise RuntimeError("Both orders not reproduced within 30 attempts")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
