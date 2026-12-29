# Phase 10.3 local verification

## Workflow coverage

- The [service and request tests](../../../workflow/tests/test_workflow_integrity.py) cover creation, rejected direct completion, role restrictions, comments on completed work, deadline changes, rollback, history, reporting, account activation and departure, assignment retries, peer scoring, stale deletion and filtering.
- The full suite passed 141 tests. Dependency checks, Django checks and migration drift checks passed. The [upgrade test](../../../workflow/tests/test_history_upgrade.py) migrated disposable records from workflow 0007 through 0008. It preserved timestamps, revisions and workspace ownership while marking unknown history and undated results appropriately.
- Fresh migrations, production checks with a generated secret and static collection (152 files) passed on temporary paths. Both trusted model bundles loaded. The two existing HSTS subdomain and preload advisories remain. Hosted CI and deployment were outside this local run.
- Chrome phases 3, 5, 6, 8, 9 and 10 passed sequentially. Coverage included failed scoring and retry, legal board moves, reopening, expired sessions, SQLite locks, lost responses, comment and deletion retries, filtered lists, keyboard focus and two simultaneous completions. Separate Queue, appearance and workspace runs passed. The workspace check created 420 synthetic records for eight demo employees and exercised completion, reopening and a second completion without changing the Real tab.
- The [integrity scenario](../../browser/integrity.py) used separate manager and member sessions. The manager extended an overdue deadline. The member started and completed the task and posted a comment. Analytics showed zero of one on time against the original deadline and one of one against the revised deadline. The manager reopened the task and retried automatic assignment for another task. Screenshots in `qa/results/phase-10.3/` are local and ignored by Git.

## Create Task appearance

Loading the Phase 10.1 stylesheet with the dark theme active reproduced dark text on a dark field inside a white panel. Application styles, scripts and icons now use content-versioned URLs. Chrome verified the panel, title, description, due date and assignee foreground and background colors at 1366 and 320 px in both themes. The local server returned the new versioned stylesheet successfully.

## Workload refresh cost

The [isolated benchmark](../../benchmarks/scoring.py) used sequential requests on temporary SQLite databases. Timings in milliseconds exclude one warm-up. The automatic assignment test used ten samples per candidate count. Each candidate started with zero to eleven open tasks.

| Eligible candidates | Median create | Median start | Create SQL statements |
| ---: | ---: | ---: | ---: |
| 10 | 31.19 | 20.36 | 17 |
| 50 | 31.59 | 19.23 | 17 |
| 100 | 31.44 | 19.19 | 17 |
| 500 | 39.40 | 19.74 | 17 |

The second test manually assigned and then deleted one task for the same employee five times per dataset. It verified the saved workload on every affected task after each operation. The existing tasks had seven different deadlines.

| Existing open tasks for one owner | Median create | Median delete |
| ---: | ---: | ---: |
| 10 | 69.89 | 57.24 |
| 50 | 84.10 | 68.34 |
| 100 | 96.37 | 80.26 |
| 500 | 186.88 | 175.13 |

Large individual queues hold the write transaction longer. A wider range of dates may require additional priority predictions. These timings do not measure concurrent writers, production latency or model accuracy.

## Reproduce locally

Run in PowerShell from the repository root. The browser scripts require Chrome. Run them sequentially.

```powershell
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe -m pytest -q
foreach ($phase in 3, 5, 6, 8, 9, 10) {
    .\venv\Scripts\python.exe "qa/browser/phase_$phase.py"
    if ($LASTEXITCODE -ne 0) { throw "Phase $phase failed" }
}
.\venv\Scripts\python.exe qa/browser/phase_10.py --queue
.\venv\Scripts\python.exe qa/browser/phase_10.py --themes
.\venv\Scripts\python.exe qa/browser/phase_10.py --workspaces
.\venv\Scripts\python.exe qa/browser/phase_10.py --integrity
.\venv\Scripts\python.exe qa/benchmarks/scoring.py --http
.\venv\Scripts\python.exe qa/benchmarks/scoring.py --peers
```
