# Phase 5 performance verification

**Result** ? The manager task list stayed at five SQL statements for both one and 25 rows. The original review's 83-query result predates earlier permission fixes. The measured baseline for this phase was six, already below the ten-query target.

## Matched page measurements

The [benchmark](../../benchmarks/queries.py) used a signed-in manager, Django 5.2.20, Python 3.14 and disposable SQLite databases. The same script ran on the Phase 4 merge (`4544099`) and Phase 5. The 420-task fixture had 18 open and 402 completed tasks across 25 users. Each row shows the median of seven sequential test-client GETs after one warm-up. Timings include template rendering and exclude browser and network time.

| Page | Tasks / users | SQL before | SQL after | Before (ms) | After (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Task list | 1 / 1 | 6 | 5 | 4.41 | 4.19 |
| Task list | 25 / 25 | 6 | 5 | 10.97 | 9.75 |
| User directory | 1 / 1 | 6 | 5 | 3.59 | 3.71 |
| User directory | 25 / 25 | 6 | 5 | 6.38 | 7.84 |
| Task list | 420 / 25 | 6 | 5 | 11.41 | 10.24 |
| Dashboard | 420 / 25 | 8 | 4 | 4.37 | 3.03 |
| Manager dashboard | 420 / 25 | 15 | 5 | 9.27 | 6.11 |
| Kanban | 420 / 25 | 5 | 6 | 64.56 | 10.36 |

The directory used fewer queries but had a higher median in the final run. An earlier run took 5.68 ms at 25 users. These short samples do not demonstrate a reliable directory latency improvement. Group lookups remain constant as the directory grows.

Kanban now returns all open work plus 25 completed cards per page. One additional statement counts the full completed history. HTML fell from 768,188 to 84,295 bytes. Large open backlogs still increase rendering time. Moving a card across a full history page reloads the board to reconcile page boundaries.

## Database plan and migration

At 5,000 tasks the proposed latest-completions query previously used `SCAN workflow_task` and `USE TEMP B-TREE FOR ORDER BY`. The open-work query also scanned the table. After adding the index on status, descending completion time and descending ID, both used `SEARCH workflow_task USING INDEX task_status_completed_idx (status=?)`. SQLite no longer reported a temporary sort for completed history. The index adds storage and write maintenance.

The disposable Phase 4 upgrade preserved the task, assignee, completion, demo marker and forecast. Local migration kept all 8 users, 420 tasks, 280 forecasts and 239 comments. Fresh migrations passed in the test and browser fixtures.

## Assignment checks

The earlier batched workload and model implementation remains in place. [Processing tests](../../../workflow/tests/test_processing.py) verify one workload query and one assignment prediction batch. The [request benchmark](../../benchmarks/scoring.py) measured ten sequential samples per size with zero to eleven pre-existing open tasks per candidate. All sizes used 14 SQL statements per creation.

| Candidates | Create median / max (ms) | Status median / max (ms) |
| ---: | ---: | ---: |
| 10 | 29.67 / 37.80 | 17.33 / 20.37 |
| 50 | 30.01 / 35.10 | 16.27 / 23.67 |
| 100 | 32.83 / 37.57 | 17.22 / 20.48 |
| 500 | 39.46 / 45.78 | 17.10 / 20.61 |

## Regression and browser checks

- All 60 pytest cases passed. The [four new tests](../../../workflow/tests/test_performance.py) cover query growth, role changes across requests, dashboard totals and scoped Kanban pagination.
- All 20 templates compiled. Django checks, migration drift checks, dependency checks and Git whitespace checks passed.
- [Headless Chrome](../../browser/phase_5.py) verified Older and Newer navigation, a drag to Done with 26 existing completed cards, reopening into In Progress and an inline HTMX edit to To Do. Reload confirmed persisted status. The local test server returned 404 for favicon requests. No workflow check failed.
- No concurrent traffic, production database or mobile browser measurements were made.

## Reproduce

Run in PowerShell from the repository root after local setup. The browser check uses the existing Playwright installation, Chrome and the application's CDN assets.

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe qa/benchmarks/queries.py
.\venv\Scripts\python.exe qa/benchmarks/scoring.py --http
.\venv\Scripts\python.exe qa/browser/phase_5.py
```
