# Workflow Orchestration roadmap

**Phase 10.1 merged. Phase 10.2 is implemented locally and ready for review. Phase 11 remains proposed.** Check GitHub Actions for the release result on the exact commit. Real completion evidence for item 17 is still pending. Keep the developer database intact.

Numbers in parentheses identify findings from the local project review. Check an item only after its regression tests pass and its acceptance criteria are verified. Record the change, checks and remaining limitations in the matching pull request or commit.

## Phase 1 — Database setup, permissions and accounts

- [x] (04) Reconcile local migration histories, stop ignoring migrations and commit reviewed migrations for both apps. Verify that plain `migrate` creates the application tables in an empty database.
- [x] (21) Document permissions and assignment eligibility for superusers, Admin, Manager, Member and users in multiple groups. Centralize these rules and resolve the misleading Admin option.
- [x] (01) Apply task visibility rules to detail, comments and Kanban responses. Verify that unrelated members receive no task content and cannot post comments.
- [x] (05) Enforce the initial password change, use Django password validators and require the current password for subsequent changes.
- [x] (23) Validate approval forms and roles, make approval atomic and collect employee IDs in admin and superuser creation. Test duplicate approvals.
- [x] (06) Align settings with `.env.example`. Require explicit production secrets and disable debug mode outside development.

**Exit check** — A clean database starts successfully, an existing database upgrades without data loss, and role and password tests pass.

**Verification**

All 19 tests passed. Django checks, migration drift and dependency checks passed. A disposable SQLite database built from revision `3fb8142` retained its user, membership, pending signup, task and comment after migration. Role checks used the Django client with queue dispatch mocked.

## Phase 2 — Task lifecycle and data integrity

- [x] (07) Share status transition logic across create, edit, admin, list and Kanban. Record completion once and clear both completion fields on reopening.
- [x] (08) Exclude the current task from workload counts. Repeating the same assignment must preserve the assignee and workload.
- [x] (09) Show unassigned tasks explicitly, avoid counting other unassigned tasks as workload and provide authorized manual assignment and reassignment.
- [x] (10) Allow title edits on overdue tasks while preventing newly selected past dates. Verify in a browser.
- [x] (11) Use Kathmandu local dates consistently. Define when priorities refresh and test midnight, missing deadlines and workload changes.
- [x] (02) Limit writes to the intended fields and reject or recompute stale scores. Verify that concurrent edits survive recalculation.

**Exit check** — Run the same create, complete, repeat, reopen and reassign scenarios through each applicable entry point. Compare persisted values after refresh.

**Verification**

All 35 tests passed. A disposable Phase 1 database upgraded successfully. Headless Chrome persisted an overdue title edit without changing its date. A Celery worker assigned a task with an in-memory broker. Production broker delivery and the drag gesture itself remain unverified. The full refresh command is manual.

## Phase 3 — Decide how assignment runs

- [x] (03) Measure synchronous assignment time on representative data. Prefer direct service calls if they meet the agreed response-time target without a broker.
- [x] Implement the chosen design. For synchronous execution, remove unused Celery wiring and dependencies. If a worker is needed, persist pending work with the task and support safe retries.
- [x] Simulate processing failure and retry. Show an accurate result to the user and prevent duplicate tasks. Update requirements, setup instructions and agent guidance.

**Exit check** — A fresh local setup can create and update tasks with the documented services. Failed processing is visible and recoverable.

**Verification**

All 43 tests passed. Headless Chrome verified failure, retry and completion against a fresh SQLite database. At 500 eligible users, the median create request took 38.87 ms in the local Django test client. See the [QA report](qa/reports/phase-3/test_report.md) for the sequential benchmark and limits.

## Phase 4 — Assignment quality and model reliability

- [x] (15) Consolidate training around the runtime feature set. Prevent training on import, version model and encoder files together and validate predictions before replacement.
- [x] (16) Compare the model against least-open-work assignment with rotating ties. Repeat the two-user, ten-task scenario and record the distribution.
- [x] (17) Record assignment-time forecasts, exclude undated tasks and evaluate the workload penalty on independent synthetic data.
- [ ] (17) Evaluate real completion outcomes when enough dated work has finished. Report sample size and limitations separately from synthetic results.
- [x] (18) Test model loading, prediction failures and fallback behavior separately. Expose degraded operation and avoid logging individual candidate scores.

**Exit check** — Document the chosen assignment policy, measured trade-offs and fallback. Keep synthetic results separate from real-world performance claims.

**Verification**

All 53 tests passed. In the two-user scenario the previous model assigned six consecutive tasks to one person. The new policy alternated ten tasks evenly. The [Phase 4 report](qa/reports/phase-4/test_report.md) records synthetic errors, performance and the absence of local completion history.

## Phase 5 — Performance

- [x] (19) Compute permissions once per request and optimize group lookups in the user directory. Compare 1 and 25 tasks. Target 10 or fewer queries for the 25-row manager list, down from 83.
- [x] (20) Aggregate candidate workloads, batch predictions, combine dashboard counts and limit completed-card history. Use query plans to justify any new indexes.

**Exit check** — Record before-and-after query counts and response times on matching fixtures. Add regression tests for query growth.

**Verification**

The manager task list used five queries for both one and 25 rows. Manager analytics dropped from 15 to five queries. Chrome verified history navigation, dragging into and out of Done, and inline status changes. See the [Phase 5 QA report](qa/reports/phase-5/test_report.md) for matching fixtures, timings and query plans.

## Phase 6 — Browser behavior and usability

- [x] (12) Restore or reload Kanban cards and counts after failed moves. Handle expired sessions, rapid moves and delayed scoring.
- [x] (13) Use High, Medium, Low ordering across views and add deterministic tie-breakers for pagination.
- [x] (14) Preserve filters and searches containing `&`, `+` and `#` across pages.
- [x] (22) Show managers the appropriate status controls and hide unavailable actions from members.
- [x] (24) Correct signup labels, display field errors, standardize display names and implement or remove inactive login controls.
- [x] Check shared components, keyboard navigation and mobile layouts across signup, task list, details and Kanban.

**Exit check** — Verify the main flows in a browser as a manager and member. Confirm saved state after reload.

[Phase 6 verification and limitations](qa/reports/phase-6/test_report.md)

## Phase 7 — Automated checks and release readiness

- [x] (25) Add GitHub Actions checks for dependency consistency, Django configuration, migrations, regression tests and browser smoke tests. Include a real worker integration check if the worker stays.
- [x] Verify production configuration, error reporting and recovery procedures. Document how to identify and recover failed assignments.
- [x] Review the README, agent instructions and outstanding findings against the implemented behavior.

**Exit check** — A clean CI run passes and the release notes identify any remaining limitations.

[Release checks and limitations](qa/reports/phase-7/test_report.md)

## Architecture review after Phase 7

- [x] Repeat the [Phase 3 benchmark](qa/benchmarks/scoring.py) with the final models and representative workloads. Measure request latency, error rates and database contention with 50 and 100 concurrent users and up to 500 candidates. Revisit background processing only if measurements justify it.

[Concurrency results](qa/reports/architecture/test_report.md) show slow writes and a SQLite lock failure under burst load. Keep synchronous scoring for now. Compare a server database and bounded request concurrency before choosing a queue or cache.

## Phase 8 — Reliability and user experience

The [200-user load test](qa/reports/architecture/test_report.md) produced one HTTP 500 when SQLite locked during task creation. Keep SQLite and synchronous scoring for this phase. PostgreSQL, Redis and Celery remain deferred.

### High priority

- [x] Handle SQLite lock failures during task creation, editing and status changes. Confirm rollback before reporting a failed save. Log the operation and keep unrelated database errors distinguishable.
- [x] Prevent duplicate tasks when a user submits twice or retries after losing a response. Verify that two intentional submissions with the same title still work.
- [x] Preserve form input after a failed save. Tell users when they can retry safely and when to reload to confirm the result. Verify recovery in regular forms, inline status updates, Kanban and Django admin.

### Medium priority

- [x] Show a saving indicator during slow operations, block repeated submissions while a save is pending and restore controls after a confirmed failure.
- [x] Check manager and member dashboards at phone widths. Fix clipped counts, overlapping controls and navigation problems found during testing.

**Exit check** — Reproduce a lock on a disposable database and confirm a clear recovery message, no partial writes and exactly one saved task after retry. Test a lost response in the browser. Repeat the 50-, 100- and 200-user bursts and report lock failures, HTTP errors and latency separately.

[Phase 8 verification and remaining latency](qa/reports/phase-8/test_report.md)

## Phase 9 — Data integrity and reliability

Audit numbers below refer to the post-Phase 8 review of commit `d04e3fd`. Keep SQLite and synchronous scoring for now. Revisit infrastructure if the expected workload justifies it.

### High priority

- [x] **Audit 1.** Prevent stale edits from overwriting a newer completion, reassignment or deadline change. Keep the submitted edits available on conflict. Two concurrent completions must preserve the first timestamp.
- [x] **Audit 2.** Handle SQLite lock failures during signup, profile updates, comments and task deletion. Confirm rollback before recommending a retry. Verify that retrying produces exactly one intended change.

### Data consistency and recovery

- [x] **Audit 3.** Limit profile saves to intended fields. Verify a concurrent employee ID update survives a profile edit.
- [x] **Audit 4.** Require reopening a completed task before changing its deadline. Keep the displayed deadline and on-time outcome consistent for late, undated and reopened tasks.
- [x] **Audit 5.** Separate demo accounts and tasks from ordinary assignment and reporting. Verify demo activity cannot enter the real evaluation sample.
- [x] **Audit 6.** Release open work on deactivation and remaining ownership on deletion. Verify ownership, workload, priority and historical comment attribution after deactivation or deletion.
- [x] **Audit 7.** Refresh sorted results after inline changes. Preserve search, sorting, a valid page and keyboard focus. Compare row order and page membership with a full reload.
- [x] **Audit 8.** Keep deleted submission UUIDs indefinitely. Test delayed retries against the agreed policy and allow intentional same-title tasks with new keys.
- [x] **Audit 10.** Return row-level validation errors for inline status changes. Explain denied access to signed-in users and handle expired sessions separately.

**Exit check** — Reproduce stale saves with two sessions and lock failures with a second database connection. Verify persisted results after reload, run the regression and browser suites, and record the policy decisions before starting the redesign.

[Phase 9 decisions and verification](qa/reports/phase-9/test_report.md)

## Phase 9.5 — Project restructuring

Keep the current design, routes, database schema and scoring behavior. Reserve visual changes for Phase 10.

- [x] 9.5.1 Organize ML utilities and synthetic data outside the root. Preserve active model versions.
- [x] 9.5.2 Establish shared layouts and reusable navigation, messages and pagination.
- [x] 9.5.3 Extract application CSS and JavaScript into static files. Verify discovery and collection.
- [x] 9.5.4 Group application templates by feature and retain HTMX partial contracts.
- [x] 9.5.5 Standardize test packages and separate browser checks, benchmarks and QA reports.
- [x] 9.5.6 Separate backend responsibilities where useful. Preserve transaction and permission boundaries.
- [x] 9.5.7 Update imports, settings, documentation and CI paths.
- [x] 9.5.8 Run the regression suite, browser checks and release verification.

**Local verification** — All 100 existing tests, two new template and asset tests and five Chrome scripts passed. Both bundles loaded. Fresh migrations and static collection passed without migration drift. [Phase 9.5 report](qa/reports/phase-9.5/test_report.md)

**Exit check** — Confirm GitHub Actions passes on the exact published commit before merging.

## Phase 10 — UI/UX redesign

- [x] Review the proposed layouts and navigation for members, managers and superusers. Clarify which dashboard counts cover personal work and which cover the team.
- [x] Establish shared typography, colors, spacing, form controls and feedback for loading, empty results, success, conflicts, failed saves and uncertain outcomes.
- [x] Redesign the landing and authentication pages, dashboards, employee management, profiles and settings.
- [x] Redesign task creation, editing, details, comments, list and Kanban. Keep primary actions accessible on phones and preserve filtered navigation and keyboard alternatives to dragging.
- [x] **Audit 9.** Measure and reduce the cost of large open boards. Review long comment threads, user lists and pending requests. Keep counts accurate when loading subsets.
- [x] **Audit 11.** Pin frontend dependencies, resolve the missing favicon and verify essential navigation and forms when CDN assets are unavailable.

**Local verification** — 105 pytest tests and six Chrome scripts passed. Checked members, managers and superusers at 1440, 320 and 390 px with external requests blocked. At 1,000 open tasks, the board sent 23,231 bytes of HTML and reached the measured frame in a median 103 ms, down from 1,205,110 bytes and 1,113 ms. Each column now shows 25 cards per page with full counts. See the [Phase 10 report](qa/reports/phase-10/test_report.md) for the 100-task comparison, methodology and limitations.

**Before merging** — Review the layouts and confirm GitHub Actions passes on the published commit.

## Phase 10.1 — Superuser workspace management

- [x] Show Real, Demo and All to real superusers. Explain empty employee lists and keep approvals in Real.
- [x] Keep workspace selection in each tab's URL. Scope task writes, comments, assignment, dashboards, the board and People to that workspace.
- [x] Compare real and synthetic people and task counts in a read-only administrative overview. Preserve separate evaluation data.
- [x] Verify direct access, independent tabs, keyboard navigation and desktop and phone layouts with a disposable 420-task history.
- [x] Show shared notifications for saved changes, warnings and failures. Check confirmed status after Kanban and list reloads, persistent errors, dismissal and expired sessions.

[Phase 10.1 verification](qa/reports/phase-10.1/test_report.md). Check GitHub Actions on the published commit before merging.

## Phase 10.2 — Product design overhaul

- [x] Audit existing application screens at desktop and phone widths.
- [x] Define design tokens and compare three task list concepts using identical work.
- [x] Select **A · Queue** for daily scanning by status, owner, priority and deadline.
- [x] Implement Queue on the task list first. Keep overdue dates visible and status changes inline. Review it with real permissions, long content, keyboard navigation and slow or failed saves.
- [x] Apply the approved system to the remaining screens, including light and dark appearances.
- [x] Repeat visual, accessibility, performance and functional regression checks.

[Compare the three concepts](docs/phase-10.2/concepts.html) and review the [decision, audit and design tokens](docs/phase-10.2/README.md). The task-list pilot was approved. See the [local verification report](qa/reports/phase-10.2/test_report.md) for rollout results and limitations.

## Phase 11 — Feature enhancements and real-world ML evaluation

- [ ] Prioritize feature requests after reviewing the redesigned workflows. Define acceptance criteria for each selected feature before implementation.
- [ ] Continue Phase 4 item 17 when enough eligible real tasks have finished. Report sample size, model version, forecast error and limitations separately from synthetic results. Keep the sample pending if evidence is insufficient.
- [ ] **Audit 11 continued.** Before deployment, verify HTTPS termination, static delivery, alerting and database restore on the intended host. Confirm CI passed for the exact release commit. Repeat load tests if the expected traffic warrants them.

**Exit check** — Demonstrate the selected features, record deployment checks and state what the real completion data supports. Keep unverified items open.

## Verification for every phase

Write regression tests alongside each fix. Run these checks in PowerShell from the repository root using the existing `venv` only.

```powershell
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe -m pytest -q
git diff --check
git status --short
```

Use disposable databases for migration and failure tests. Record browser and worker checks separately from unit test results.
