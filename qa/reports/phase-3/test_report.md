# Phase 3 verification

**Decision** ? Keep assignment and priority calculation in the Django request. The batched version met the proposed one-second creation and 500 ms status-update targets at every size measured. Repeat under concurrent load after Phase 7 before drawing production capacity conclusions.

## Test results

Windows, Python 3.14.7, Django 5.2.20, temporary SQLite databases and the two checked-in runtime models. All 43 pytest cases passed. Dependency checks, Django checks and migration drift checks passed.

| ID | Steps and expected behavior | Observed result |
| --- | --- | --- |
| P3-01 | Submit a new task from the application and admin. Force a prediction error, then retry. Expect no partial save and exactly one assigned task after retry. | Passed on both paths. The browser also confirmed zero rows after failure and one after retry. |
| P3-02 | Fail scoring during edit, status form, inline list, Kanban and admin changes. Expect the original task to remain intact. | Passed on all five paths. The successful retry persisted Done, completion time and the test priority. |
| P3-03 | Score 12 people with 0?11 open tasks and one closed control. Compare the batch with individual predictions. | Passed. All scores and the selected candidate matched. One workload query and one model call served the batch. |
| P3-04 | Block imports of the former queue dependencies. Start a fresh site, sign in, create a task, mark it Done and reload in headless Chrome. | Passed. The list showed the eligible member on redirect. Done and completion metadata persisted. |
| P3-05 | Exercise assignment eligibility, manual choices, no candidates, repeated saves, model fallback and deadline boundaries. | Existing role and lifecycle regression tests passed without queue mocks. |

See [processing tests](../../../workflow/tests/test_processing.py), [lifecycle tests](../../../workflow/tests/test_lifecycle.py) and [browser check](../../browser/phase_3.py).

## Performance evidence

Each size had one warm-up followed by ten sequential creations and ten status updates. Candidates started with 0?11 open tasks each, cycling by user index. The benchmark deleted its new task after every sample. Both models were loaded. The deadline was two days away.

### Direct transaction timing

The baseline used Phase 2 scoring in a synchronous transaction, excluding queue transport. The second run used the same harness after batching workload counts and predictions. SQL counts include transaction statements.

| Candidates | Baseline median / max (ms) | Batched median / max (ms) | SQL before / after |
| ---: | ---: | ---: | ---: |
| 10 | 37.10 / 40.93 | 25.61 / 28.45 | 18 / 9 |
| 50 | 91.91 / 113.37 | 26.33 / 30.06 | 58 / 9 |
| 100 | 169.07 / 183.19 | 27.11 / 43.22 | 108 / 9 |
| 500 | 748.17 / 1955.20 | 37.65 / 45.00 | 508 / 9 |

### Django test client

These times include authenticated POST processing up to the redirect. Network latency, loading the destination list and rendering in the browser are excluded.

| Candidates | Create median / max (ms) | Update median / max (ms) | Create SQL |
| ---: | ---: | ---: | ---: |
| 10 | 28.60 / 32.55 | 17.46 / 20.75 | 11 |
| 50 | 30.16 / 35.05 | 16.19 / 22.12 | 11 |
| 100 | 30.55 / 33.35 | 16.45 / 19.27 | 11 |
| 500 | 38.87 / 41.93 | 15.57 / 19.58 | 11 |

## Reproduction

Run in PowerShell from the repository root with the existing environment configured per the [README](../../../README.md). The two benchmark commands measure the current checkout. The browser script also requires locally installed Chrome and Playwright for Python. It deliberately simulates one scoring exception and HTTP 503 before retrying.

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe qa/benchmarks/scoring.py
.\venv\Scripts\python.exe qa/benchmarks/scoring.py --http
.\venv\Scripts\python.exe -m pip install playwright==1.66.1
.\venv\Scripts\python.exe qa/browser/phase_3.py
```

## Limits

- The fixtures are synthetic. No concurrent load, production traffic or real team outcomes were measured. SQLite holds a write transaction during scoring.
- The browser blocked external resources. HTMX and Kanban responses were tested with the Django client. The drag gesture and CDN scripts were outside this check.
- Rollback protects retries after a scoring failure. Replaying an already successful create request can still create another task.
- The Phase 7 review should include database contention, error rates and tail latency with 50 and 100 concurrent users.
