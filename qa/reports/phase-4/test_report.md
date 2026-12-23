# Phase 4 verification

**Use the fewest open tasks for routing.** Keep predicting task priority. Record assignment model estimates for evaluation only. The current model sees workload, priority and days to deadline. Only workload varies across candidates for the same task.

## Policy comparison

The Phase 3 baseline was reproduced before changing the code. The [comparison script](../../benchmarks/compare.py) also calculates the old ranking from the unchanged v1 artifacts. Both runs used one eligible manager and one eligible member, starting with no tasks, and ten sequential identical tasks due in two days. Each task remained open.

| Method | Assignment order | Final count | Largest gap in open tasks |
| --- | --- | --- | --- |
| Phase 3 probability with workload penalty | M M M M M M B B B B | 6?4 | 6 |
| Least open work, rotating ties | M B M B M B M B M B | 5?5 | 1 |

M denotes the manager and B the member. A separate regression case closes every task immediately and still produces alternating assignments. The recency rule uses the highest task ID still attached to each candidate. Deleting or moving tasks can affect this order. This is a count-based fairness test, with no evidence about task difficulty or completion speed.

## Prediction quality

The fixed v1 assignment model scored 10,000 independent synthetic examples generated with seed 2401. These follow the same type of simulated workload-dependent completion rule as the earlier generator. They are separate from the version training run. The original v1 training records are unavailable for a row-level overlap check.

| Forecast | Mean squared error against binary completion |
| --- | ---: |
| Raw probability | 0.20214 |
| Probability multiplied by the old workload penalty | 0.21056 |

Lower is better. The extra multiplier worsened error on this simulation. It was a ranking adjustment, so this comparison alone does not measure policy quality.

**Real outcomes** ? The local database contained zero tasks at baseline. After migration, `assignment_report` returned zero observations and zero completed cases. No production accuracy or time-saving claim is justified. Revisit the report per model version as dated work closes. Reassignment, changed deadlines, unfinished tasks and missing forecasts limit the sample. Do not train on the same outcomes used for evaluation.

## Verification results

- All 53 pytest tests passed, including [10 assignment quality cases](../../../workflow/tests/test_assignment_quality.py).
- Tested trusted bundle loading, incompatible encoders, failed validation before publication, immutable versions and invalid probabilities.
- Simulated missing models, optional forecast failure and required priority failure. Verified dashboard warnings, workload fallback, recovery and transaction rollback.
- Verified the migration against an isolated Phase 3 database. The old task, assignee, workload and priority survived. No observation was backfilled.
- Headless Chrome confirmed failure rollback, one assigned task after retry, and completion after reload. Django's test client checked the dashboard warnings.

## Performance

The [Phase 3 benchmark](../../benchmarks/scoring.py) ran against temporary SQLite with the Django test client. Each candidate started with 0?11 open tasks. Each size used one warm-up followed by ten sequential task creations and ten status updates. Median and maximum request times exclude browser rendering.

| Eligible users | Create median / max (ms) | Status median / max (ms) | Create SQL |
| ---: | ---: | ---: | ---: |
| 10 | 32.05 / 34.14 | 17.55 / 18.80 | 14 |
| 50 | 29.57 / 32.75 | 15.49 / 18.00 | 14 |
| 100 | 30.53 / 34.13 | 15.32 / 18.38 | 14 |
| 500 | 36.51 / 66.22 | 16.72 / 27.37 | 14 |

Phase 3 used 11 statements per creation. The new observation and nested transaction add three. No concurrent load test was performed.

## Reproduction

From the repository root in PowerShell, with the local configuration and migrations in place, run the following. The comparison and benchmark use disposable data. The final command reads the configured database.

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe qa/benchmarks/compare.py
.\venv\Scripts\python.exe qa/benchmarks/scoring.py --http
.\venv\Scripts\python.exe manage.py assignment_report
```
