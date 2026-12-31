# Phase 11.1 and 11.2 performance review

## Read performance

Local Chrome on disposable SQLite databases. Both builds used 100,000 To Do, three In Progress and two Done tasks, 1,000 employees and a real-workspace superuser. Each build warmed each route once and recorded five more visits in the same order. Values are medians in milliseconds, shown from [merged baseline](baseline.json) to [candidate](candidate.json).

| Route | SQL execute | Template excluding SQL execute | Server | Chrome navigation |
|---|---:|---:|---:|---:|
| Board | 282.8 to 39.4 | 55.4 to 27.9 | 435.7 to 87.8 | 613.5 to 170.4 |
| Board To Do page 4,000 | 983.3 to 95.4 | 60.0 to 33.8 | 1,209.8 to 153.5 | 1,415.3 to 257.6 |
| Analytics | 376.8 to 103.2 | 15.1 to 6.3 | 414.1 to 120.8 | 579.8 to 194.8 |
| Task list | 222.1 to 122.6 | 57.1 to 30.8 | 296.3 to 181.1 | 483.7 to 302.3 |

The board now sorts and slices permission-filtered task IDs before joining assignees and calculating eligibility for up to 25 rows per lane. Analytics groups by owner ID and looks up usernames separately in the same query. Migration 0009 adds two indexes starting with status and workspace. An initial index starting with owner ID gave inconsistent Analytics results and was dropped from the proposed migration before release.

Every measured board and Analytics visit improved against the corresponding baseline visit. Runs were sequential, so changes in machine load can affect the size of the difference. Even template times varied substantially. SQL timing includes cursor execution and excludes subsequent row fetching. Template timing includes lazy result fetching and Python work. Browser timing includes the server and waits for fonts. These are overlapping measurements. The workload does not cover simultaneous writers, other databases or the extra disk and write cost of indexing.

## Status saves

Chrome moved a card and changed a row on disposable fixtures with 159 tasks. Each confirmed save issued one follow-up GET to the current scoped URL. The browser verified that the document remained in place. The new GET requests a result fragment, verifies the signed-in user ID before replacement and keeps the standard page available for direct navigation. Both representations vary on the request header. The board still redraws all three lanes because the save can affect ordering, eligibility, counts and pagination.

| Action | Response bytes before and after | Save plus refresh, ms |
|---|---:|---:|
| Board move | 62,672 to 53,364 | 216 to 209 |
| Task list status | 61,792 to 56,935 | 181 to 205 |

A second fragment run measured 193 ms on the board and 157 ms on the list with identical byte counts. These interaction samples compare full and partial refreshes with the read optimizations in place. They demonstrate smaller response bodies. They do not establish faster saves.

## Local verification

All 157 pytest tests passed, including migration upgrade, page ordering, workload ties, response variation and authorization. Dependency, Django and migration drift checks passed. The Chrome runs covered phases 3, 5, 6, 8, 9 and 10, including the UI, queue, workspaces and integrity variants. The interaction run also rejected a simulated response from another user without replacing the board. Hosted CI remains unverified.

## Reproduction

Use the same benchmark script on each revision. For the baseline use 1528780 with the new benchmark harness copied into qa/browser. Run the candidate command on the updated code. Both create temporary databases with fresh migrations. Output goes to qa/results/phase-11. The interaction script on the candidate also checks that no HTML document is returned by the follow-up read.

```powershell
.\venv\Scripts\python.exe qa/browser/task_performance.py baseline
.\venv\Scripts\python.exe qa/browser/task_performance.py candidate
.\venv\Scripts\python.exe qa/browser/product_audit.py --interactions
```

Apply workflow migration 0009 through the standard deployment migration step. Allow time for index creation on populated tables. The local developer database was left at 0008.
