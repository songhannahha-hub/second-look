# Data provenance and checks

The app archive included the original generation code, mini tables, conversation fixtures, SQL, frozen reports and checksums. The separate full archive was unavailable for direct comparison. The counts below were measured on a fresh generation, with both CSV counts excluding headers.

| Table | Rows |
|---|---:|
| Orders | 5,000,004 |
| Order lines | 10,000,004 |
| Reservations | 320,004 |
| Variants | 15,015 |
| Component mappings | 45,045 |
| Warehouse stock | 60,060 |
| Legacy requests | 1,202 |
| Legacy reference answers | 1,202 |
| **Total** | **15,442,536** |

Historical, derived and evaluation rows contribute to this count. DuckDB reads four business tables for capacity and joins lines for the explanatory breakdown. The language reader receives only messages and the product card.

From the root after setup, generate in a separate directory to preserve the original file-integrity boundary.

```sh
root="$PWD"
dest="$(mktemp -d)"
(
  cd "$dest"
  "$root/.venv/bin/python" "$root/generate.py" full
  "$root/.venv/bin/python" "$root/verify.py" full
  "$root/.venv/bin/python" -c 'import duckdb,sys; print(duckdb.connect().execute(open(sys.argv[1]).read()).fetchall())' "$root/SecondLook_Baseline.sql"
)
echo "$dest"
```

The supplied generator does not order the stock join. Two regenerations gave equal multisets by bidirectional EXCEPT ALL and different Parquet hashes. The regenerated stock and its manifest differed from the supplied checksums. No original checksum was changed. A generated full/ inside the checkout can therefore fail the original byte-integrity test. The remaining seven files matched. Obtain the original files before asserting byte identity.

The separate language task has 2 demo, 24 development and 26 test conversations. Each has four conditions. The unit of comparison is the conversation. The public runtime image includes only demo and development inputs, a development error gallery and aggregate reports. Keep test fixtures, grader files and annotated authoring sources out of the reader and any prompt iteration.
