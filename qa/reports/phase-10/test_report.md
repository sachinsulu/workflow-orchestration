# Phase 10 UI verification

## Workload and method

The baseline used the Phase 9.5 merge (`af3cab5`). Both runs used local headless Chrome at 1440 × 900, a disposable SQLite database and a signed-in superuser. Each dataset split open tasks evenly between To Do and In Progress, with the same short titles, descriptions, assignee and priority sequence. The board had no completed tasks. Each run discarded one warm-up and measured five navigations through the load event and two animation frames. HTML bytes exclude static resources. The redesign also moves previously external dependencies to the local static directory.

| Open tasks | HTML before | HTML after | Cards before | Cards after | Median before | Median after |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 126,005 B | 23,213 B | 100 | 50 | 317 ms | 96 ms |
| 1,000 | 1,205,110 B | 23,231 B | 1,000 | 50 | 1,113 ms | 103 ms |

The initial view shows up to 25 cards per column. Remaining work requires paging. The 1,000-task case sent 98% less HTML and reached the measured frame about 91% sooner. This comparison combines pagination, markup and asset changes. It does not measure cold production loads, real devices, concurrent writers or the cost of browsing every page.

## Regression coverage

- 105 pytest tests passed. New cases cover permission-scoped counts, independent board paging, paged comments, employees and requests, plus filtered navigation across comments and status changes.
- The Phase 10 Chrome check blocks nonlocal requests, signs in as a member, manager and superuser, and checks the relevant routes at 1440, 320 and 390 pixels. It covers a 95-character name, long unbroken content, an empty search, keyboard navigation and posting a comment.
- Existing Chrome checks exercise rollback and retry, delayed and failed drags, inline editing, lost responses, SQLite locks, session expiry and stale edits.
- Dependency and Django checks passed. No migration drift. Fresh migrations and static collection passed on disposable paths. Both model bundles loaded. The production check retained the existing HSTS subdomain and preload advisories.

## Repeat locally

Use the [standard verification commands](../../../AGENTS.md#verification) and [Chrome checks](../../../docs/architecture.md#verification). Run the following from the repository root in PowerShell for the current board measurements.

    .\venv\Scripts\python.exe qa/browser/phase_10.py --benchmark

The command prints the number of open tasks, HTML bytes, rendered card count, six timings in milliseconds including warm-up, and the median of the final five. Verify hosted CI separately on the published commit.
