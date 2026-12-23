# Phase 8 reliability checks

Local verification on 23 December 2026 with Python 3.14, Django 5.2, SQLite and headless Chrome. All 84 pytest cases passed. Django checks, migration drift, applied migrations, pip check and all four browser scripts passed.

## Failure and recovery

- Before the fix, a separate SQLite connection holding BEGIN IMMEDIATE caused an unhandled OperationalError during creation. After the fix Chrome received a 503 with the original values and form key. The table was empty after rollback. A second submit event was blocked while Saving was visible.
- Playwright sent the retry to Django and discarded its successful response. Reposting the same form produced one assigned task. Automated tests covered distinct creation keys with identical titles in both the application and admin. The key belongs to the saved row and disappears on deletion.
- A real lock restored the previous inline status with an error message. Kanban kept the original count and successfully retried without reload after the lock cleared. Admin retained the submitted title. Tests also covered failed edits, rollback during scoring and unrelated database errors.
- Chrome checked counts, document width and menu expansion at 320 and 390 CSS pixels for a manager and member. Physical devices were not tested. Favicon requests returned 404 on the local test servers.
- Fresh databases migrated successfully. Upgrading a disposable 0005 database preserved the legacy task with a null submission ID. Local migration 0006 passed integrity and foreign-key checks. A repeated upgrade on an in-memory copy preserved all prior fields across 8 accounts, 420 tasks, 280 observations and 239 comments.

## Concurrent requests

Repeated the [architecture workload](../architecture/test_report.md) with the existing SQLite timeout and three synchronized bursts per size. Values are successful request p95 latency in milliseconds. The lock and HTTP 503 refer to the same request.

| Users / candidates | Requests | Create | Update | Dashboard | Analytics | Locks | HTTP 503 | HTTP 500 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [50 / 100](default-50.csv) | 150 | 2006 | 1757 | 227 | 253 | 0 | 0 | 0 |
| [100 / 500](default-100.csv) | 300 | 2830 | 2825 | 466 | 530 | 0 | 0 | 0 |
| [200 / 500](default-200.csv) | 600 | 5897 | 5463 | 959 | 979 | 1 | 1 | 0 |

1,049 of 1,050 requests succeeded. The failed status change returned a retryable 503 after 6,497 ms with the prior status intact. The earlier run had one unhandled 500 during creation. Request timing varies across runs. The improvement is controlled recovery. The 1 s creation and 500 ms update targets remain unmet at these burst sizes.

## Repeat locally

Run from the root in PowerShell. Chrome needs CDN access. The browser test shortens its disposable database timeout to 250 ms to force a lock. The load test uses separate temporary databases and overwrites matching CSVs in the output folder.

    .\venv\Scripts\python.exe qa/phase-8/browser_check.py
    foreach ($size in 50,100,200) { .\venv\Scripts\python.exe qa/architecture/load_test.py $size --output qa/phase-8 }
    .\venv\Scripts\python.exe qa/architecture/summarize.py qa/phase-8
