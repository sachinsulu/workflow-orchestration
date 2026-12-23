# Phase 9 verification

Local Windows verification on 23 December 2026 with Python 3.14 and SQLite. All 100 pytest cases and five Chrome scripts passed. Dependencies, Django checks, migration drift, applied migrations and the isolated production check passed. Both model bundles loaded. Static collection copied 127 files into a temporary directory. HSTS subdomains and preload remain domain-owner decisions (W005 and W021).

## Results and policy decisions

| Area | Evidence |
| --- | --- |
| Stale writes | A member completed a task after a manager opened Edit. Chrome retained the proposed title and the saved completion. Two concurrent threads using separate connections completed the same task with one revision increment and one timestamp. Tests also cover admin, stale rows and cards, reassignment and deadline races. |
| SQLite locks | A second connection held BEGIN IMMEDIATE during signup, profile editing, comment posting and deletion. The four requests returned 503 and preserved form values or the deletion target. Each retry succeeded after releasing the lock. Unrelated errors still propagate. |
| Profile | A concurrent employee ID change survived an unrelated profile edit. |
| Completion | Changing a completed deadline requires reopening. Late, on-time and undated cases retained the original outcome until reopening. |
| Demo data | Normal and demo sessions see separate task pools, candidates, dashboards and reports. The migration matches the original seed usernames and employee IDs. Review custom or renamed seed users separately. |
| Departures | Deactivation releases open tasks and preserves past ownership. Reopening releases an inactive owner. Deleting a user clears remaining assignments and recalculates workload and priority. Historical comments retain their text with a Former employee label. |
| Inline edits | Chrome moved the first result off page two of a status-sorted search containing + and #. The URL, fallback focus and row membership matched the reloaded page. The Phase 5 script now waits for automatic navigation before a second reload. |
| Replay | After deletion the UUID alone remains indefinitely. Replaying the original key created no task. A fresh key allowed the same title. Earlier deletions have no recoverable keys. |
| Access | Invalid inline statuses returned row errors. Authenticated members received a forbidden page for manager actions. Anonymous and expired sessions still reached login. |

Fresh databases migrated in the browser checks. An in-memory copy was upgraded before applying accounts 0002 and workflow 0007 locally. All pre-existing columns matched for 9 users, 420 tasks, 280 observations and 239 comments. SQLite integrity and foreign-key checks passed. Eight demo accounts matched all 420 synthetic tasks. The ordinary report contained no eligible observations.

## Sequential performance

The Phase 3 HTTP benchmark used ten measured creation and update pairs per size. Creation used 15 SQL statements. Times below are median / maximum in milliseconds.

| Candidates | Create | Status update |
| ---: | ---: | ---: |
| 10 | 29.76 / 31.07 | 17.64 / 19.63 |
| 50 | 31.11 / 37.92 | 15.92 / 20.46 |
| 100 | 29.63 / 34.67 | 17.07 / 18.11 |
| 500 | 37.99 / 43.23 | 16.62 / 18.65 |

The race and lock tests establish behavior for specific conflicts. They do not establish production capacity. No new 200-user burst was run. See the [Phase 8 results](../phase-8/test_report.md) for the prior latency limits. Employee cleanup scores tasks synchronously and bulk updates bypass save hooks.

## Repeat with disposable data

Use the existing root venv, development settings, installed Chrome and CDN access. Run the standard checks from [AGENTS.md](../../AGENTS.md), then run these commands from the project root.

    foreach ($phase in 3,5,6,8,9) {
        .\venv\Scripts\python.exe "qa/phase-$phase/browser_check.py"
        if ($LASTEXITCODE) { throw "Phase $phase failed" }
    }
    .\venv\Scripts\python.exe qa/phase-3/benchmark.py --http
