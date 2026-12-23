# Architecture review after Phase 7

Measured on 23 December 2026 against main 5f993d8 on Windows, 8 logical processors, Python 3.14.7, Django 5.2.20 and SQLite 3.50.4. The application, models and database configuration were unchanged. All records were synthetic and disposable.

## Decision

Keep synchronous assignment for now. The current SQLite setup misses both write targets in bursts from 50 simultaneous requests upward. At 200, a creation returned HTTP 500 after 5.80 s with "database is locked". There was no extra task after the failure. Treat this as a reliability issue. Handle lock failures with a clear retry response after rollback and test against a server database such as PostgreSQL with bounded connections before increasing traffic. Check assignment fairness and concurrent edits again under the new transaction semantics.

A Redis read cache would leave the observed write contention unresolved. Moving scoring to Celery could shorten write transactions but would change when the assignee and priority become available. Reconsider that tradeoff only after measuring the same workload against the proposed deployment database. No Redis, Celery or PostgreSQL instance was benchmarked.

## Current application

The Phase 3 sequential benchmark used ten measured pairs per size after warm-up. Milliseconds below are median / maximum.

| Candidates | Create and assign | Update status |
| ---: | ---: | ---: |
| 10 | 30.06 / 31.58 | 17.17 / 18.31 |
| 50 | 30.22 / 46.06 | 17.61 / 24.63 |
| 100 | 29.56 / 34.59 | 15.60 / 18.80 |
| 500 | 38.12 / 42.15 | 16.90 / 18.42 |

Three synchronized bursts per size used distinct authenticated Django sessions. Successful latency in milliseconds is nearest-rank p50 / p95. Failures count separately. Small samples make tail estimates especially noisy at 10 users.

| Users / candidates | Initial tasks | Create | Update | Personal dashboard | Manager analytics | Errors / requests |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 / 50 | 315 | 92 / 171 | 121 / 170 | 39 / 54 | 42 / 43 | 0 / 30 |
| 50 / 100 | 634 | 610 / 1535 | 562 / 1447 | 188 / 232 | 236 / 254 | 0 / 150 |
| 100 / 500 | 3234 | 1555 / 2962 | 1463 / 3085 | 414 / 591 | 516 / 640 | 0 / 300 |
| 200 / 500 | 3234 | 2814 / 5385 | 2836 / 5704 | 723 / 946 | 871 / 971 | 1 / 600 |

Of 1,080 requests, 1,079 succeeded. At 50 users, 23/30 creates met the 1 s target and 17/45 updates met 500 ms. At 100, only 19/60 creates and 0/90 updates met those targets. At 200, 0/120 creates and 0/180 updates met them. The one failure was 0.17% of stress requests and 0.83% of stress creates. See [the stress samples](default-200.csv), wave 1, actor 170.

## Contention controls

A harness-only lock admitted one write request at a time, including middleware. Readers continued concurrently. Timing includes waiting for admission. This is a diagnostic experiment and provides no cross-process coordination.

| Users | Create p95 | Update p95 | Errors / requests |
| ---: | ---: | ---: | ---: |
| 100 | 1846 ms | 1743 ms | 0 / 300 |
| 200 | 3245 ms | 3253 ms | 0 / 600 |

Two additional 100-user runs timed the first task INSERT or UPDATE before scoring. The [normal run](default-trace-100.csv) spent a median 1,080 ms on the insert and 1,122 ms on the update, with median per-request shares of 74% and 70%. The [serialized control](serial-trace-100.csv) reduced those SQL medians to 0.79 and 0.68 ms. All 600 traced requests succeeded. SQL elapsed time includes thread scheduling and disk work. The contrast supports write contention as a major contributor. Other writers also hold transactions during scoring. Queuing moves waiting outside SQL and still misses the latency targets.

## Reproduction and limits

Use the existing root venv in PowerShell. The load script replaces the corresponding local CSV on each successful run. Summaries show success counts, p50, p95, maximum and counts within target.

    .\venv\Scripts\python.exe qa/phase-3/benchmark.py --http
    foreach ($size in 10,50,100,200) { .\venv\Scripts\python.exe qa/architecture/load_test.py $size }
    foreach ($size in 100,200) { .\venv\Scripts\python.exe qa/architecture/load_test.py $size --serial }
    .\venv\Scripts\python.exe qa/architecture/load_test.py 100 --trace
    .\venv\Scripts\python.exe qa/architecture/load_test.py 100 --trace --serial
    .\venv\Scripts\python.exe qa/architecture/summarize.py

Each fresh file starts with 1 to 12 open tasks per candidate, due in two days. The assumed mix is 20% automatic creates by managers, 30% member updates on distinct tasks, 40% personal dashboards and 10% manager analytics. Updates progress to In Progress, Done and To Do in successive waves. Checks verify persisted assignments, forecasts, update status and completion timestamps after each wave. Both model bundles loaded.

Each thread sends one request per wave through Django's in-process handler with middleware and CSRF checks. Timings exclude login, network, redirects, browser rendering and server worker admission. Stress bursts deliberately align demand. These figures do not establish sustained throughput, production capacity or a safe number of logged-in employees. No same-card races or real outcome accuracy were measured.
