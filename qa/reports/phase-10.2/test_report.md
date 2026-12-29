# Phase 10.2 local verification

The approved Queue pilot now extends to the application in light and dark appearances. The browser checks ran in installed Chrome against disposable SQLite databases. The application used local static assets.

## Results

- All 118 pytest tests passed. Dependency, Django system and migration drift checks passed.
- Chrome phases 3, 5, 6, 8 and 9 passed. Coverage included scoring rollback and retry, paginated drag-and-drop, expired sessions, SQLite locks, lost responses, stale changes, comment and delete recovery, and focus after a sorted row moved off the page.
- Phase 10 passed for members, managers and superusers at 1440, 390 and 320 CSS pixels with external requests blocked. Workspace mode passed with eight demo employees and 420 synthetic tasks, including keyboard switching, separate tabs, a read-only summary and a demo status update.
- The [Queue exercise](../../browser/queue_pilot.py) passed at 1366, 1051, 768, 390 and 320 CSS pixels. The 14-task fixture showed 11, 9, 8, 5 and 5 complete rows respectively at 850 px height. It also checked horizontal fit with doubled root font size, filtering, keyboard actions, delayed saves, stale revisions, lost connectivity, reload and retry.
- The [appearance exercise](../../browser/appearances.py) checked light and dark page backgrounds and horizontal fit on 15 signed-in superuser routes at 1366 and 320 px. It also covered sign-in, signup, member profile editing, system preference changes, a manual override across sign-in, keyboard access to contact details, board links and focus on the comments heading. Local screenshots are under `qa/results/phase-10.2/` and are excluded from Git.

## Board performance

Each run discards one warm-up and takes the median of five navigations to the measured animation frame. Both datasets have two populated columns. The first page renders 25 cards per populated column.

| Open tasks | HTML bytes | Cards | Run 1 | Run 2 |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 24,927 | 50 | 100 ms | 98 ms |
| 1,000 | 24,945 | 50 | 131 ms | 87 ms |

The historical [Phase 10](../phase-10/test_report.md) median of 103 ms at 1,000 tasks falls between these two results. These samples do not establish a change in speed. The benchmark excludes production networking and concurrent writes.

## Reproduction

Run sequentially in PowerShell from the repository root with the existing venv.

```powershell
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe -m pytest -q
foreach ($phase in 3, 5, 6, 8, 9, 10) {
    .\venv\Scripts\python.exe "qa/browser/phase_$phase.py"
    if ($LASTEXITCODE -ne 0) { throw "Phase $phase failed" }
}
.\venv\Scripts\python.exe qa/browser/phase_10.py --workspaces
.\venv\Scripts\python.exe qa/browser/phase_10.py --queue
.\venv\Scripts\python.exe qa/browser/phase_10.py --themes
.\venv\Scripts\python.exe qa/browser/phase_10.py --benchmark
```

Physical devices, screen readers, other browser engines and hosted CI remain unverified. Keyboard and viewport checks cover selected interactions and do not constitute a complete accessibility audit.
