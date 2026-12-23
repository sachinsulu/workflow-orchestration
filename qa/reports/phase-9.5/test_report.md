# Phase 9.5 verification

Run the [standard checks](../../../AGENTS.md#verification) with the existing repository-root venv, then the [browser checks](../../../docs/architecture.md#verification). Hosted checks are tracked separately in [GitHub Actions](../../../.github/workflows/ci.yml).

## Local results

- All 100 existing tests and two new tests passed. The new checks compile project templates, resolve literal parent and include paths and verify discovery of referenced CSS and JavaScript.
- Chrome passed phases 3, 5, 6, 8 and 9 with disposable SQLite databases. These cover rollback and retry, pagination, drag and drop, permissions, session expiry, lock recovery, conflicting edits and mobile navigation. An additional Chrome check verified that canceling deletion kept all 26 tasks and confirming removed exactly one.
- Compared full-page screenshots at 375 and 1366 pixels for login, signup, task list, board, creation, editing, profile, password change and user list. Sixteen matched directly. The two profile comparisons matched when rendered against the same last-login timestamp. Both dashboard pages initialized Chart.js. This sample covers a signed-in superuser and anonymous access.
- Dependency checks and Django checks passed. No pending migrations or migration drift. A disposable database migrated from scratch. Production checks loaded both model bundles with the existing HSTS subdomain and preload advisories. All 12 application CSS and JS files matched their collected copies.
- The existing database retained the same user, task, observation and comment counts. No migrations or active model files changed.

## Scoring smoke test

Run the [scoring benchmark](../../benchmarks/scoring.py) from the root with the existing interpreter.

    .\venv\Scripts\python.exe qa/benchmarks/scoring.py --http

| Eligible users | Median create (ms) | Median update (ms) | Create queries |
| ---: | ---: | ---: | ---: |
| 10 | 29.49 | 16.72 | 15 |
| 50 | 30.89 | 17.02 | 15 |
| 100 | 33.17 | 18.10 | 15 |
| 500 | 40.03 | 17.58 | 15 |

These are sequential Django test-client measurements on disposable data. Production performance under concurrent writes remains unverified.
