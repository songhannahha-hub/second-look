# Second Look | Should we ask the customer?

Start Claude Code in this directory. Tell it to read CLAUDE_BUILD.md and execute the first milestone immediately. This is an implementation kit with real offline baselines, not a completed application.

## Reproduce locally

Use Python 3.11+ and DuckDB. From this directory run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python verify.py mini
python verify.py full
python preview.py T02 mini
python run_baseline.py mini
python run_baseline.py full
python -c 'import duckdb; duckdb.sql(open("SecondLook_Baseline.sql").read()).show()'
```

If the tested DuckDB pin is unavailable, use a current release supporting WITH ORDINALITY and strip_accents. The original Parquet files are prebuilt. No API key is required for these checks. The old SQL reads full/ only.

## What's in this release

- CLAUDE_BUILD.md is the complete replacement brief. Ignore older chat prompts. This package needs no other ZIP.
- CONVERSATIONS.md contains all 52 synthetic threads in reading order. The application reads cases/demo.jsonl, dev.jsonl or test.jsonl. cases/threads.jsonl is a deduplicated reading copy. Do not concatenate these representations.
- POLICY.md defines the fictional service policy. INVENTORY.md documents the original inventory only. Its single-message shipping rules apply exclusively to the old CSV benchmark.
- capacity.sql + conversation_baseline.sql + route.sql implement the new baseline. run_baseline.py scores it offline. SecondLook_Baseline.sql is the untouched old baseline.
- eval/ is offline only. gold.jsonl contains scenario labels, authoring.txt contains source conversations with manual scenario annotations and build.py rebuilds those JSONL files. Do not import this directory into production code or show it to the model.
- mini/ and full/ are alternative inventory snapshots. generate.py and verify.py are legacy generation and integrity scripts. The 15.4M total includes linked and derived rows. The current scenario uses stock, reservations, components and variants. Most historical rows are unnecessary for a single decision.
- RESULTS.md covers observed SQL results. No Claude calls, measured pilot outcomes, private merchant records, real Zalo exports or user research are included.

All conversations and labels are constructed by an AI assistant for this project. They have not been independently reviewed by a native speaker. No use of family or employer data. All names of locations are illustrative. No attribution to a real merchant.
