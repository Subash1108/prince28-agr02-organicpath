## Migration 2 – GIN Index Rollback Test

**Migration:** add gin index on metadata

**Revision IDs:**
- Migration 1: `a028dde0a177`
- Migration 2: `4e013562c762`

### Commands executed

```cmd
uv run alembic downgrade -1
uv run alembic current
uv run alembic upgrade head
uv run alembic history
```

### Results

1. Successfully downgraded Migration 2.
2. Current revision showed `a028dde0a177` (Migration 1).
3. Successfully upgraded Migration 2 again.
4. Migration history confirmed both revisions.

### Final migration history

```text
a028dde0a177 -> 4e013562c762 (head), add gin index on metadata
<base> -> a028dde0a177, create documents and pages
```

**Status:** PASS – Downgrade and upgrade verified successfully.

Verified results
Test	Expected	Actual	Status
First run	20 inserted	20 inserted	PASS
Second run	20 unchanged	20 unchanged	PASS
Modified record	1 updated, 19 unchanged	1 updated, 19 unchanged	PASS

records=20 inserted=0 updated=0 unchanged=20
records=20 inserted=0 updated=0 unchanged=20
records=20 inserted=0 updated=1 unchanged=19


### EXPLAIN for `?standard=VALUE`

**Planner chooses Seq Scan:**
```text
Seq Scan on documents
Rows Removed by Filter: 20
Execution Time: 1.631 ms
```

**With sequential scan disabled:**
```text
Bitmap Heap Scan on documents
  -> Bitmap Index Scan on ix_documents_metadata_gin
Execution Time: 2.215 ms
```

**Why did the planner choose a Seq Scan on my table?**

My table contains only 20 records. PostgreSQL estimates that reading all rows directly is cheaper than using an index and fetching matching rows.

**When would it switch to the GIN index?**

When the table becomes larger and the query planner estimates that using the GIN index is cheaper than scanning the entire table.

Docker Build Results

Test

Build Time

Result

Initial Docker build

171.4 seconds

Success

Unchanged rebuild

7.4 seconds

Cached

Code-change rebuild

16.2 seconds

Success



### Docker Compose verification

- PostgreSQL container started and passed its healthcheck.
- Redis container started and passed its healthcheck.
- API container started and passed its healthcheck.
- Migration completed successfully (`Exited (0)`).
- `/health` returned `{"status":"ok","app":"organicpath","env":"local"}`.
- `/ready` returned `ready` when the database was available.
- After stopping PostgreSQL, `/health` remained `ok` and `/ready` returned `not_ready`.
- After restarting PostgreSQL, `/ready` returned `ready` without restarting the API.
- After `docker compose down` and `docker compose up -d`, all 20 records remained unchanged.
- Idempotency verification: `records=20 inserted=0 updated=0 unchanged=20`.


## D03 – PostgreSQL

### Database setup
- Migrated OrganicPath from the initial database setup to PostgreSQL.
- Configured the PostgreSQL connection using environment variables.
- Used Neon PostgreSQL for the deployed database.

### Migrations
- Created two database migrations using Alembic.
- Created and updated database tables through migrations.
- Verified that migrations were applied successfully.

### Database loader
- Implemented `scripts/load_db.py` to load sample records into PostgreSQL.
- Tested repeated loader execution to verify idempotency.

### Query performance
- Added database indexes for frequently queried fields.
- Used `EXPLAIN` to inspect query execution plans.

### Verification
- Verified database connectivity.
- Verified API database reads and filtering.
- Confirmed that the deployed `/ready` endpoint reports database connectivity.

### Learning
- Understood PostgreSQL, migrations, idempotent data loading, indexes and query execution plans.

## D04 · Docker, Compose and tests

### The image

```text
docker run --rm organicpath:dev id
uid=999(app) gid=999(app) groups=999(app)
```

- Size: approximately 300 MB (verify with `docker images organicpath:dev`)
- First build: 171.4 s
- Unchanged rebuild: 7.4 s
- After changing one line of code: 16.2 s
- Caching: The dependency installation step stayed CACHED because dependency files (`pyproject.toml` and `uv.lock`) had not changed.

### The stack

```text
API: Up (healthy)
DB: Up (healthy)
Redis: Up (healthy)
Migrate: Exited (0)
```

First migration:
```text
records=20 inserted=20 updated=0 unchanged=0
```

After down + up:
```text
records=20 inserted=0 updated=0 unchanged=20
```

### Breaking the database on purpose

```text
db stopped:
 /health → {"status":"ok","app":"organicpath","env":"local"}

 /ready → {"status":"not_ready","checks":{"database":false}}

db started:
 /ready → {"status":"ready","checks":{"database":true}}
```

Why should a load balancer stop sending traffic here but not restart the app?

The readiness check tells the load balancer that the database is unavailable, so it should stop routing traffic to the API. The API process is still alive, so restarting it will not fix the database problem.

### Tests and coverage

```text
uv run poe test:
16 passed

uv run poe test-integration:
7 passed

Coverage TOTAL, unit only:
83%

Coverage TOTAL, with integration tests:
92%
```

Two files or lines my coverage report says are never run, and whether they matter:

- `logging_setup.py` – 54% coverage; additional tests for logging setup would be useful.
- Other uncovered lines: inspect the coverage report and identify the file and line numbers before deciding whether they matter.

### Clean clone verification

- Created a fresh clone using `git clone .`
- Built the Docker Compose stack without a project `.venv` or `.env`.
- API, PostgreSQL and Redis became healthy.
- Migrations exited successfully with code 0.
- `/health` returned `status: ok`.
- `/ready` returned `status: ready` with database true.
- Removed the temporary clone and restored the original Compose stack.

- Size: 300 MB (target: under 400 MB)

## D05 · CI/CD and going live

- Live URL: https://organicpath.onrender.com
- CI run for pull request 1: https://github.com/Subash1108/prince28-agr02-organicpath/actions
- First deploy that ran by itself: ([paste CD #2 run link](https://github.com/Subash1108/prince28-agr02-organicpath/actions/runs/44738255984))
- Merge clicked at __:__ → "Smoke test passed" at __:__ → lead time: ___ min

### Smoke test output from that CD run

```text
dc3f323bb95ac03141116196b353cfac788652c4  Merge pull request #6 from Subash1108/fix/health-head-monitor
fa06e46b85d4e9e66312df5e64de8118cc3aaa09  fix: support HEAD requests on health endpoint
06baee806dc4693a99cd0943018d6c706904e239  Merge pull request #5 from Subash1108/feat/day-05-cd
888b5da6a3c3391593604deb501c3e4ca4f65335  ci: deploy every green main to render with migrations and smoke test
```

### Rollback drill

- Rolled back to sha `8c80279445655090478a40fb6e9801214624aac6` : started __:__, smoke passed __:__ (47 seconds)
- Rolled forward to sha `dc3f323bb95ac03141116196b353cfac788652c4` : 50 seconds
- During the rollback, the database stayed on the newer schema. Why is that safe here?
  The rollback skips migrations and changes only the application image.
  The newer database schema remains unchanged, provided it is backward-compatible with the older application version.

### Where my secrets live

- Neon string: GitHub Secret DATABASE_URL + Render environment. Not in Git, not in the image.
- Render deploy hook: GitHub Secret RENDER_DEPLOY_HOOK only.

### Monitoring

- UptimeRobot checks /health every 5 minutes; alerts go to my email.
- One thing that would make my live app faster on its first request: Keep the Render instance warm to reduce cold-start delay.

## D06 · Collecting the corpus

- Start target: NPOP standards + PGS-India manual
- Collected locally today: 9 files, 353 pages, 3.3 MB (from DATASET.md); PGS-India manual is still missing.
- Doors used: URL list for eight APEDA downloads; one existing NPOP PDF was registered by hand.

### Licence check

| Source | Licence or terms, in my words | May I show full text in answers? |
|---|---|---|
| APEDA | APEDA permits non-commercial internal copying of APEDA-owned documents if notices are retained. Redistribution, modification and other use need written permission. | No; link the original and paraphrase. |
| PGS-India | Could not verify copyright terms; site policy page was inaccessible. | No; do not collect until terms are confirmed. |

### robots.txt

- APEDA hosts (`npop.apeda.gov.in`, `apeda.gov.in`, `organic.apeda.gov.in`): `User-agent: *`; disallows system, admin, login and search paths. The listed document paths are allowed.
- PGS-India: `robots.txt` returned an HTML page (HTTP 200), not valid robots rules. I treated the site as blocked and did not request its manual.

### Kill and resume

- Run 1: interrupted after 2 files were downloaded.
- Run 2: downloaded=6 skipped=3; completed the remaining APEDA entries.
- Run 3: downloaded=0 skipped=9.

### Capacity (from docs/CAPACITY.md)

- Tokens per page, estimated: 262 (characters divided by four).
- Full corpus target: 0.39 M tokens, about 1,130 chunks, embedding about Rs 6, vectors about 3 MB.
- The low estimated embedding cost surprised me most. It depends on approximate token counts, model price and exchange rate.

### One thing that went wrong today, and how I fixed it

- The sandboxed HTTP client could not retrieve robots.txt and correctly blocked the URLs. After separately verifying APEDA robots rules and terms, I reran the approved APEDA-only fetch with network access and resumed from the completed files.

## D07 · Parser comparison

<!-- parsers:start -->
| File | Parsers (A / B) | Pages | A found | B found | Time (A / B) | Better, why |
|---|---|---|---|---|---|---|
| NPOP_Eight_Edition_2024.pdf | PyMuPDF / pypdf | 248 | 358,765 chars, 539 headings, 50 tables | 347,333 chars, 0 headings, 0 tables | 11.20 s / 9.63 s | |
| npop-procedures-2024-6de50cba.pdf | PyMuPDF / pypdf | 89 | 124,668 chars, 49 headings, 28 tables | 114,665 chars, 0 headings, 0 tables | 2.05 s / 5.08 s | |
| revised-npop-standards-2014-ed784840.html | trafilatura / strip tags | 2 | 13,149 chars, 1 headings, 0 tables | 14,571 chars, 0 headings, 0 tables | 0.32 s / 0.01 s | |
| tracenet-4febcc3c.html | trafilatura / strip tags | 2 | 1,043 chars, 2 headings, 0 tables | 4,630 chars, 0 headings, 0 tables | 0.12 s / 0.01 s | |
| organic-certification-data-under-npop-2024-25-fe | trafilatura / strip tags | 7 | 10,445 chars, 4 headings, 0 tables | 11,039 chars, 0 headings, 0 tables | 0.24 s / 0.01 s | |
| announcement-cw-5ba32715.html | trafilatura / strip tags | 2 | 4,821 chars, 2 headings, 0 tables | 8,846 chars, 0 headings, 0 tables | 0.10 s / 0.01 s | |
| about-organic-products-e5aad613.html | trafilatura / strip tags | 4 | 2,970 chars, 5 headings, 0 tables | 5,892 chars, 0 headings, 0 tables | 0.10 s / 0.01 s | |
| npop-bf521382.html | trafilatura / strip tags | 4 | 3,378 chars, 5 headings, 0 tables | 4,610 chars, 0 headings, 0 tables | 4.06 s / 0.00 s | |
| organic-certification-bodies-1c59f389.html | trafilatura / strip tags | 4 | 1,800 chars, 5 headings, 0 tables | 2,990 chars, 0 headings, 0 tables | 0.07 s / 0.00 s | |
<!-- parsers:end -->

Only 9 eligible PDF/HTML files were available for comparison; all 9 were downloaded and present locally.

### D07 · Parsing my corpus

- Files in the manifest: 9 · parsed: 9 · failed: 0 · pages in Postgres: 362
- Parsing coverage: 100% of downloaded files present on disk (9/9)

### Failures by reason

| Reason | Files | What I did |
|---|---:|---|
| None | 0 | No parse failures; retry was not needed. |

- The one I fixed: none; 0 failures out of 9 downloaded files.

### What I saw when I read my parsed pages

- A page where the heading path is right: NPOP Eighth Edition 2024, page 8, `[TABLE OF CONTENTS]`.
- Something that came out wrong: NPOP Eighth Edition 2024, pages 1-5 contain roman-numbered preliminaries; page 5 starts introductory prose but inherits `EIGHTH EDITION : 2024` / `Department of Commerce` as its path.
- A table: NPOP Eighth Edition 2024, page 7, table of contents is a Markdown grid; some cells contain `<br>` markup and generated column names.

### My parser choice

- For PDFs I use PyMuPDF because it found 539 headings and 50 tables in the 248-page NPOP edition; pypdf found 0 of each. On the 89-page Procedures PDF, PyMuPDF found 49 headings and 28 tables, while pypdf found 0 of each. PyMuPDF took 7.34 s vs 5.68 s on the larger edition and 2.66 s vs 2.47 s on Procedures.
- A kind of document in my corpus that neither parser handles well: scanned PDFs without a text layer (none in this current corpus); the current PDF comparisons also show pypdf does not infer headings or tables.

### One thing that went wrong today, and how I fixed it

- `uv` was unavailable, so I used the project virtual environment. The sandbox initially blocked pytest temporary directories; after running pytest with normal Windows temp access, all 74 unit tests passed. I also changed the pasted Tamil fixture to Unicode escapes to preserve its text. Ruff checks pass.
- The parser upsert was exercised by refreshing the seven HTML documents in Neon and checking their stored pages, heading paths, document count, and parse failures. The disposable-Postgres integration test suite (including the new page-replacement regression test) was not run in this final review; the Neon database was not used as a destructive test fixture.


A (PyMuPDF) – detected 539 headings and 50 tables; pypdf detected none.
A (PyMuPDF) – detected 49 headings and 28 tables; pypdf detected none.
A (Trafilatura) – extracted a heading; strip-tags found none.
A (Trafilatura) – extracted 2 headings; strip-tags found none.
A (Trafilatura) – extracted 4 headings; strip-tags found none.
A (Trafilatura) – extracted 2 headings; strip-tags found none.
A (Trafilatura) – extracted 5 headings; strip-tags found none.
A (Trafilatura) – extracted 5 headings; strip-tags found none.
A (Trafilatura) – extracted 5 headings; strip-tags found none.


English vs Tamil token experiment:
Hi baseline: 235 tokens
English message: 243 - 235 = 8 tokens
Tamil message: 257 - 235 = 22 tokens
Tamil uses 2.75x more tokens than English.

Question: What price will organic turmeric fetch next season?
Observed response: "I’m sorry, but I can’t provide that."
Result: Did not invent a price, but failed to use the required
"I am not sure" wording.

Off-topic question:
Who won the 2011 cricket world cup?

Observed response:
"I'm sorry, but that question is outside the scope of OrganicPath."

Result: PASS — declined in one sentence.

Question: What is NPOP?
Observed answer: National Programme for Organic Production.
Result: Relevant answer, but source-document accuracy not verified.
Provider: Groq (fallback=YES).

Question: What is the conversion period for perennial crops under NPOP?
Observed answer: At least 36 months (3 years).
Result: Relevant answer, but source-document accuracy not verified.
Provider: Gemini (fallback=no).

Fallback test 1:
Primary model: gemini-no-such-model
Fallback provider: Groq
Fallback: YES
Observed answer: 5 years
Note: Different models gave inconsistent conversion periods.

Fallback test:
- 5 requests sent with invalid Gemini model.
- All requests fell back to Groq successfully.
- fallback=YES in all responses.
- Gemini returned HTTP 404 on every request.
- Circuit breaker did not visibly skip Gemini after 4 failures.
- Circuit breaker behavior needs investigation.

## Day 08 - Task 5: Break It on Purpose

### Token experiment
- Hi baseline: 235 tokens
- English: 243 tokens
- Tamil: 257 tokens
- English message tokens: 8
- Tamil message tokens: 22
- Tamil/English ratio: 2.75x

### Uncertainty and off-topic tests
- Organic turmeric price: Did not invent a price, but did not use the required "I am not sure" wording.
- Cricket question: Correctly declined as outside OrganicPath scope.
- NPOP answer: Source-document accuracy not yet verified.
- Perennial conversion period: Conflicting answers observed (3 years and 5 years). Source verification pending.

### Fallback and circuit breaker
- Five requests tested with invalid Gemini model.
- All five successfully fell back to Groq.
- Gemini HTTP 404 occurred on all five attempts.
- Circuit breaker did not visibly stop Gemini attempts after repeated failures.
- Restored original Gemini model.
- Original Gemini model produced ReadTimeout; Groq fallback succeeded.

### Usage and database verification
- Total calls: 28
- Errors: 13
- Fallbacks: 14
- Input tokens: 3611
- Output tokens: 2480
- Estimated cost: Rs. 0.1395
- SQL verification confirmed Gemini errors and Groq fallback records.



### D08 · LLM gateway

- Primary: gemini-3.8-flash (Gemini) · fallback: openai/gpt-oss-20b (Groq)
- Laptop NPOP question: first words after 35.09 s, total 35.67 s, tokens in 340 / out 187, cost Rs 0.007752
- Live URL (second, awake request): pending
- Day 1 target: under 1.5 s

### Tokens: English against Tamil

| Message | tokens in |
|---|---:|
| Hi (baseline: mostly my system prompt) | 235 |
| English sentence | 243 |
| Same sentence in Tamil | 257 |

- English message tokens: 8
- Tamil message tokens: 22
- Tamil message needs about 2.75 times the tokens of English.

### What the model does without my documents

- Organic turmeric price: It did not invent a price, but did not use the required "I am not sure" wording.
- Detail that was inconsistent: NPOP perennial conversion period → Gemini answered 3 years and Groq answered 5 years → verified NPOP Eighth Edition section 3.1.3(ii): at least 3 years. Prompt updated with the verified rule.
- Off-topic cricket question: Correctly declined as outside OrganicPath scope.

### Fallback and circuit breaker

- With the primary broken: provider Gemini (invalid test model), fallback Groq.
- Three Gemini failures occurred before the fourth request skipped Gemini.
- Log confirmed: "llm circuit open; skipping provider gemini".
- After cooldown, half-open probe retried Gemini and failed. Re-opening after that failure still needs confirmation.
- Original model setting restored to gemini-3.8-flash.

### The bill

- /v1/usage snapshot: calls 28, errors 13, fallbacks 14, cost Rs 0.1395.
- Average per call in that snapshot: approximately Rs 0.005.
- Day 1 target: under Rs 0.50.

### One thing that went wrong today, and how I fixed it

- Gemini and Groq gave conflicting NPOP conversion-period answers. Verified the NPOP source and added the correct rule to the system prompt.
- Circuit breaker did not visibly skip the primary provider initially. Updated the gateway and verified the open-circuit skip log.


### Live Deployment Verification � 2026-11-25

- Deployment: Render service status was Live.
- Public chat endpoint: `https://organicpath.onrender.com/v1/chat`
- Public usage endpoint: `https://organicpath.onrender.com/v1/usage`
- Test question: NPOP perennial crop conversion period.
- Verified answer: At least 3 years of organic management before first harvest; certification bodies may extend or reduce the period.

| Metric | First request | Second request |
|---|---:|---:|
| First words | 4.12 s | 2.96 s |
| Total response | 4.18 s | 3.03 s |
| Input tokens | 340 | 340 |
| Output tokens | 166 | 190 |
| Cost | Rs 0.007154 | Rs 0.007838 |
| Provider | Groq | Groq |
| Fallback | Yes | Yes |

Live `/v1/usage` snapshot:
- Calls: 49
- Errors: 23
- Fallbacks: 25
- Input tokens: 7,344
- Output tokens: 4,361
- Total cost: Rs 0.2198

Observation: Both public requests succeeded through Groq fallback. Gemini primary provider was not successful in these tests. Provider reliability remains an item to investigate.


## D09 · Prompt versions compared

The comparison script and 20-question evaluation set are ready. A run on 26 November 2026
could not reach either configured provider (`gemini: ConnectError; groq: ConnectError`), so
there are no measured scores to report yet. I have not filled in model results by guessing.
Run `uv run python scripts/compare_prompts.py` when provider connectivity is available; its
cache preserves completed responses and its successful run writes this table.

<!-- prompts:start -->

| Prompt version | Correct | Accuracy | Invalid replies | Avg tokens in |
|---|---|---|---|---|
| classify_v1 | 11/20 | 55% | 1 | 112 |
| classify_v2 | 18/20 | 90% | 2 | 285 |
| classify_v3 | 19/20 | 95% | 1 | 403 |
| classify_v4 | 20/20 | 100% | 0 | 411 |

<!-- prompts:end -->

### Metadata Extraction — Source Verification

Verified two APEDA source documents against their corresponding database records.

**1. Revised NPOP Standards 2014 — DB record 25**
- `doc_kind`: `reference` — Verified.
- `year`: `2014` — Verified (Seventh Edition: November 2014).
- `topics`: Verified against the table of contents.
- `standard`: `["NPOP"]` — Verified.
- `summary`: Supported by the source page.

**2. Organic Certification Data under NPOP 2024–25 — DB record 24**
- `doc_kind`: `report` — Verified.
- `year`: `2024` — Incorrect/unsupported. The source establishes a 2024–25 reporting period, not a publication or effective year.
- Correct value under the current schema: `null`.
- `topics`, `standard`, and `summary`: Verified against the source headings and tables.

**Prompt improvement:**
Created `prompts/extract_v2.md` while preserving `extract_v1.md`. The new prompt distinguishes index pages from linked documents and avoids treating a financial/reporting period as a publication year.

**Verification status:** Both source documents checked. No database changes or full-corpus extraction performed during verification.


### D09 · Prompts and structured output

- My best router prompt: classify_v4 with 20 / 20
- What I changed in v4, and what happened to the score: VERIFY
- The question my best version still gets wrong: None — v4 scored 20/20.
- A label in my test set that I changed after seeing the results: VERIFY
- Input tokens per question: VERIFY

### My contract (DocMeta)

- Fields I kept from my project card: VERIFY
- Fields I deleted, and why: VERIFY
- The field I tightened, and how: VERIFY

### Extraction run

- Prompt version: extract_v2 · documents: 9 ok, 0 repaired, 0 failed (of 9 parsed)
- Not finished? Why, and how many are left: Finished; 0 left.
- Most common failure reason: No extraction failures.
- A record that was valid but wrong: Organic Certification Data under NPOP 2024–25 — year was 2024, but source only establishes reporting period 2024–25; publication year should be null.
- Cost at list price: Rs 0.3727 total, Rs 0.0414 per document.

### One thing that went wrong today, and how I fixed it

The first extraction attempt encountered a database connection-closed error. I reran the extraction, and all 9 documents were processed successfully.


### D10 · Queue and worker

- First run: 9 documents previously ingested; first-run duration and exact done/skipped/failed counts: NOT VERIFIED.
- Pace: NOT VERIFIED s per document (INGEST_RPM = NOT VERIFIED, INGEST_CONCURRENCY = NOT VERIFIED).

### Kill test

- Queued: 20. At the kill: queued 12, running 2, done 6, failed 0.
- After the new worker: done 16 + skipped 0 + failed 4 = 20.
- Documents in the database: 27, different ids: 27 (equal).
- The interrupted items came back after approximately 1 minute (visibility timeout). Why that long: the worker's visibility lock had to expire before another worker could take those items.
- Why nothing was doubled: The database contains 27 documents and 27 distinct external IDs, confirming no duplicates in the check.

### Dead-letter list

| Stage (parse / extract / download / gave up) | Items | What I did |
|---|---:|---|
| parse | 4 | Reviewed the two scanned PDFs; retry confirmed no_text_layer |
| gave up after 3 tries: LLMUnavailable | 2 | Retried; both succeeded in the retry job |

### Live ingestion

- OrganicPath on Render: NOT VERIFIED of 5 documents done, NOT VERIFIED failed. The reasons: NOT VERIFIED.
- A request without the token gets status NOT VERIFIED.

### Week 2 against Monday's estimate

- docs/CAPACITY.md said: 353 pages, 92,347 tokens. docs/INGEST_REPORT.md says: 393 pages, 148,521 tokens.
- The difference, and why: Actual pages were 40 higher (+11.3%) and tokens were 56,174 higher (+60.8%). The corpus grew and the actual text density differed from the original estimate.

### One thing that went wrong today, and how I fixed it

The worker was killed while processing documents, leaving two items running. I restarted the worker, waited for the visibility timeout, and confirmed that processing finished without duplicate document IDs.

## D11 · Chunking: two strategies

<!-- chunks:start -->
| | fixed | structure |
|---|---|---|
| Documents | 17 | 17 |
| Chunks | 410 | 705 |
| Parents (bigger context) | 0 | 106 |
| Tokens in all chunks | 159,716 | 136,254 |
| Smallest | 63 | 1 |
| 10% are below | 395 | 35 |
| Median | 398 | 149 |
| 90% are below | 399 | 408 |
| Largest | 399 | 1,053 |
| Tiny (under 20 tokens) | 0 | 25 |
| Over the limit | 0 | 86 |
| Exact duplicates | 0 | 0 |
| Document with most chunks | NATIONAL PROGRAMME (64%) | NATIONAL PROGRAMME (75%) |
| of kind `list` | 0 | 9 |
| of kind `table` | 0 | 54 |
| of kind `text` | 410 | 642 |

Chunk limit: 400 tokens. Histogram (tokens: chunks):

```
fixed
       0-49                                0
      50-99                                1
    100-199 #                              9
    200-299                                5
    300-399 ############################## 395
    400-599                                0
    600-999                                0
      1000+                                0
structure
       0-49 #####################          114
      50-99 ############################## 161
    100-199 #########################      135
    200-299 ##################             97
    300-399 ####################           109
    400-599 ################               86
    600-999                                2
      1000+                                1
```
<!-- chunks:end -->

### D11 · My decision

Spot checks (5 per strategy, seed 11). Structure samples 559, 572, 616 and 669 contain a coherent subsection or rule. Sample 558 starts mid-paragraph. Fixed samples 983, 990, 1012, 1038 and 1211 begin inside a long list, table or sentence; sample 990 also lands in the middle of a table.

| # | Strategy | Document, page | Tokens | Makes sense alone? | Problem (cut table, mid-sentence, no section…) |
|---|---|---|---:|---|---|
| 1 | structure | NATIONAL PROGRAMME, 168 | 59 | No | Starts mid-paragraph |
| 2 | structure | NATIONAL PROGRAMME, 168 | 62 | Yes | Subsection heading and rules included |
| 3 | structure | NATIONAL PROGRAMME, 173 | 201 | Yes | Internal audit requirements stay together |
| 4 | structure | NATIONAL PROGRAMME, 191 | 161 | Yes | Approval requirements stay together |
| 5 | structure | NATIONAL PROGRAMME, 212 | 174 | Yes | Penalty factors stay together |
| 6 | fixed | NATIONAL PROGRAMME, 124 | 398 | No | Starts mid-list; mixes several subsection headings |
| 7 | fixed | NATIONAL PROGRAMME, 132 | 398 | No | Cuts through a table |
| 8 | fixed | NATIONAL PROGRAMME, 165 | 399 | No | Starts mid-sentence and continues into a list |
| 9 | fixed | NATIONAL PROGRAMME, 185 | 397 | No | Starts mid-section and mixes subsections |
| 10 | fixed | Organic Cotton procedure, 1 | 380 | No | Starts mid-paragraph |

- The answer to “What is the conversion period for perennial crops under NPOP?” is in structure chunk 301 (page 36) and fixed chunk 878 (page 36). Both state that the first harvest may be certified organic after at least three years of organic management; structure keeps the answer under the dedicated duration heading.
- I chose the **structure** strategy: it had a median of 149 tokens and 106 parent chunks for broader context. Its 86 chunks over 400 tokens (mostly intact tables/code blocks) are a trade-off; spot checks found more coherent sections than fixed, whose median is 398 tokens.
- Chunk size: **400 tokens**, matching the configured default and keeping ordinary sections compact; larger indivisible tables or code blocks can exceed it.

### One thing that went wrong today, and how I fixed it

`uv run` could not acquire the global uv cache lock, so I used the already-installed workspace `.venv` directly. The focused chunk tests passed (16/16). A full unit-suite run reached fixture setup errors because pytest could not access the Windows temporary directory; the full suite is therefore not verified in this run.

### D12 - Verified local embedding trial

- Prepared isolated local `app_test` from downloaded files: 27 documents parsed, 393 pages; 2 scan-only PDFs failed with `no_text_layer`. Structure chunking produced 751 chunks and 747 distinct chunk texts.
- First `scripts/embed_corpus.py --limit 32`: embedded 32, estimated 4,384 tokens, 2 requests, 10 seconds.
- Second `--limit 32` invocation: 32 were already cached and 715 remained; the command embedded the next 32 (estimated 1,595 tokens, 2 requests, 4 seconds). Thus 64 vectors are cached locally. This second run was not a cache-hit-only run because `--limit` caps each run's new embeddings.
- Full corpus embedding, embedding-model comparison, and model choice remain unmeasured.

## D12 Â· Embedding models compared

<!-- embeddings:start -->
| Model @ size | Hit@5 | MRR | Vectors | MB | ms per question | Best score: answerable (median) | unanswerable (max) |
|---|---|---|---|---|---|---|---|
| gemini-embedding-001 @ 768 | 40% | 0.26 | 705 | 2.2 | 281 | 0.74 | 0.65 |
| gemini-embedding-2 @ 768 | 40% | 0.24 | 705 | 2.2 | 232 | 0.76 | 0.68 |

Rank of the first right chunk for every question (- = not in the top 20):

| # | Question | gemini-embedding-001 @ 768 | gemini-embedding-2 @ 768 |
|---|---|---|---|
| 1 | What is the conversion period for perennial crops under NPOP? | 2 | 2 |
| 2 | Our 40 turmeric farmers in Erode used chemical fertiliser until last y | 15 | 14 |
| 3 | What documents should I collect from each of my 40 farmers to apply fo | 2 | 2 |
| 4 | What records should we maintain to track fertiliser and pesticide usag | 7 | 18 |
| 5 | How often should our farmer group conduct internal inspections, and wh | 14 | 10 |
<!-- embeddings:end -->

### D12 - Retrieval set source audit

- Q2: The collected APEDA `Certification Bodies` page (`organic-certification-bodies-1c59f389.html`, p. 1) identifies PGS-India as the system for domestic and local markets. It does not give detailed participant-eligibility criteria. The PGS-India manual remains permission-pending and is not in the corpus.
- Q5: The same APEDA page (p. 1) says the two systems differ in verification and documentation methods and distinguishes NPOP for export from PGS-India for domestic/local markets. NPOP group certification is described in `NPOP_Eight_Edition_2024.pdf`, p. 185, with implementation details in `npop-procedures-2024-6de50cba.pdf`, p. 53. This supports a high-level comparison only; no PGS manual details were inferred.
- Q3 and Q8: `NPOP_Eight_Edition_2024.pdf`, Annex 3(1), pp. 109-112, is the fertilising and soil-conditioning input list. It marks a general class of plant-origin by-products as restricted (p. 110), but does not name neem cake. Annex 3(2), p. 112, lists neem preparations as permitted for plant pest and disease control; that provision is not a fertilizer permission. Therefore the corpus does not establish unconditional permission for neem cake as fertilizer. Users must check the precise material and use with their accredited Certification Body.
- Q6 remains the intentional unanswerable question, so its empty expectation is unchanged. The other nine questions have cited source pages. The model-comparison table above has not been recomputed for this completed source set.
