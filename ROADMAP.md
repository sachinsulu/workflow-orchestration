# Workflow Orchestration roadmap

**Phase 10.3 merged in [PR #15](https://github.com/sachinsulu/workflow-orchestration/pull/15). Phase 10.4 merged in [PR #16](https://github.com/sachinsulu/workflow-orchestration/pull/16). Phase 10.5 merged in [PR #17](https://github.com/sachinsulu/workflow-orchestration/pull/17). Phases 11.1 and 11.2 merged in [PR #18](https://github.com/sachinsulu/workflow-orchestration/pull/18). Phase 11.3 merged in [PR #19](https://github.com/sachinsulu/workflow-orchestration/pull/19). Phases 12.1 and 12.2 are ready for local review.** Check GitHub Actions for the release result on the exact commit. Real completion evidence for item 17 is still pending. Keep the developer database intact.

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
- [ ] (17) Evaluate real completion outcomes after deployment when enough dated work has finished. Report sample size and limitations separately from synthetic results.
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

## Phase 10.3 — Business logic and workflow integrity

Work in stage order. Within each stage, address **High** items first to protect ownership, completion history and saved work. **Medium** covers workflow consistency and recovery. **Low** covers feedback and navigation. All priorities count toward completion.

### Stage 1 — Task lifecycle and status transitions

- [x] **High** Start every new operational task in To Do. Remove the status selector from creation and enforce the initial state on the server, including Django admin. Preserve existing records and synthetic history imports.
- [x] **High** Require an eligible owner and enforce To Do → In Progress → Done. Reject direct completion from To Do. Allow the assignee, managers and superusers to advance work or return In Progress to To Do. Keep repeated submissions of the current status harmless.
- [x] **High** Only managers and superusers can reopen Done tasks, returning them to To Do. Lock the title, description, owner and deadline while Done. Keep comments available to authorized users. Verify the role checks and preserve the previous completion before clearing the current completion fields.
- [x] **High** Apply one transition policy to task editing, the status form, Queue, Kanban and Django admin. Test allowed and rejected changes through direct requests as well as the UI. A rejected move must leave the task, score and revision unchanged.

### Stage 2 — Deadlines and completion history

- [x] **High** Preserve the original deadline, including an initially missing deadline. Record each deadline change with its previous and new values, actor and time. Reject a deadline change combined with completion. Test an overdue task extended and completed in separate saves.
- [x] **High** Record each completion and reopening in the task transaction. Preserve the owner at completion, timestamp, deadline in effect and outcome. Verify reopening, reassignment and a second completion leave the first result intact. Retries must not duplicate events.
- [x] **High** Report performance against the original and revised deadlines separately. Exclude undated outcomes from punctuality rates and model evaluation. Store an undated completion with a completion time and a null on-time result. Test the Kathmandu end-of-day boundary and prevent double counting after reopening.
- [x] **High** Verify fresh migrations and upgrades on disposable databases. Preserve known historical values, mark unavailable history as unknown and never invent past deadlines or owners. Check that rollback leaves no partial history.
- [x] **Medium** Align the date picker and server validation. Allow retaining an existing overdue date or choosing today or later. Reject a different past date and preserve submitted edits on validation failure.

### Stage 3 — Assignment and employee eligibility

- [x] **High** Release open work to unassigned To Do when its owner is deactivated or deleted. Rescore it, preserve completed history and verify the former owner cannot continue updating released work.
- [x] **Medium** Require the first password change before a new employee can receive manual or automatic assignments. Preserve existing assignments. Test active managers, inactive users, Admin group membership, superusers and separate Real and Demo candidate pools.
- [x] **Medium** Let managers and superusers explicitly retry automatic assignment for unassigned work. Preserve manual choices, workload balancing and tie rotation. If no candidate qualifies, explain why the task remains unassigned.
- [x] **Medium** Define when other open tasks are rescored after assignment, reassignment, completion, reopening or deletion. Verify the affected employees' workloads and priorities against a full refresh. Benchmark the chosen refresh strategy before rollout.
- [x] **Medium** Label inactive employees in People and distinguish directory counts from eligible assignee counts.

### Stage 4 — Permissions, data integrity and consistency

- [x] **High** Protect deletion and retry with the original task revision. Reject a stale delete after another user edits, reassigns or completes the task. Preserve the newer task, comments and history.
- [x] **Medium** Make profile editing consistent for superusers. Expose the same self-service fields through the UI and direct route while keeping roles and identity fields protected.
- [x] **Medium** Prevent duplicate comments on double submission and lost-response retries. Allow an intentional new comment with identical text. Verify author, task and workspace scope.
- [x] **Medium** Put missing deadlines last for date ordering and priority ties across Queue and Kanban. Sort statuses in workflow order. Verify stable pagination for ties.
- [x] **Medium** When an owner filter becomes invalid or unavailable, show an explicit empty state with a way to clear it. Never silently broaden the results or reveal another workspace's owners.
- [x] **Low** Show an unchanged result when an edit saves no changes. Preserve search, owner, sort, workspace and page after deletion or retry. Fall back to the last valid page when necessary.

[Local verification report](qa/reports/phase-10.3/test_report.md) covers the upgrade, deadline reporting, browser scenarios and refresh costs. Hosted CI was not checked during the UI audit.

**Exit check** — Verify all four stages with regression tests and applicable Chrome checks. Exercise a full task lifecycle across roles in both workspaces, including failed saves, stale submissions, retries and reopening. Update the README and record migration, performance and reporting evidence before starting Phase 11.

## Phase 10.4 — UI consistency and design review

**Local implementation ready for visual review.** The shared editor layout covers task forms, account approval, profile and password screens. The queue, permissions, workspace rules and save behavior are unchanged.

### 1. High priority — Field guidance and validation

- [x] Connect visible help to both new-password fields and the username on Review account request. Chrome found three missing targets for `aria-describedby`. Give each help block the ID Django references and keep error IDs intact. Check the shared task form with an overdue date for the same pattern.
- [x] Use “Current password”, “New password” and “Confirm new password”. Remove the ambiguous “same password as before” hint. Keep the configured rules visible under the new password, with readable spacing. Test mismatch, wrong current password and mandatory first login without a Cancel action.
- [x] Make the required fields clear before submission. Create Task requires only Title. Edit profile requires Name. Explain that tasks start in To Do and leaving assignment on automatic lets the system choose an eligible person. Keep status off the creation form.

### 2. Medium priority — Single-form layout

- [x] At 1920px the task form starts at x=282 and ends at x=952. Account cards end at x=902. The workspace selector stretches far beyond the form. Center a bounded column in the space beside the sidebar and align the workspace controls with its edges. Keep list, board and reporting layouts wide.
- [x] Use a shared heading, spacing and action pattern across task creation, editing, status updates, profile editing, password changes and account approval. Keep the primary action next to a quieter Cancel link. Use sentence case consistently. Show Due date and Assigned to side by side where both values fit, stacking on narrow screens.
- [x] On Profile, place the role beside the identity, group contact details together and separate last login from editable information. Use “Not provided” for missing contact data. Keep Edit profile prominent and group Change password with account security. Preserve the employee ID visibility rules.

### 3. Verification before rollout

- [x] Compare Create Task, Profile and Change Password at 1920, 1366, 1051, 1050, 768, 390 and 320px in both themes. Include a 710px-high window, long names, empty profiles and validation errors. Confirm actions remain reachable by scrolling and keyboard.
- [x] Check light, dark and system appearance on native dates, selects, autofill, focus and errors. The earlier dark fields on a light page did not reproduce in the current Chrome theme check. Keep the versioned stylesheet regression test.
- [x] Repeat role and workspace checks, first login, task save recovery and mobile menu focus return. Add browser assertions that each help and error reference resolves to a visible element.

Run `.\venv\Scripts\python.exe qa/browser/phase_10.py --themes` to regenerate 42 local screenshots in `qa/results/phase-10.4/`. The editor checks cover the seven widths above at 710px height, workspace alignment, field descriptions, password errors and keyboard navigation. A separate Chrome autofill check used synthetic name and email values in Edit profile. Password manager autofill and screen readers remain unverified.

### 4. Interaction and navigation review

The [UI and UX audit](qa/reports/phase-10.4/ui-ux-audit.md) records the original findings and local checks. Changes are on the same Phase 10.4 branch.

- [x] Protect task, profile and comment drafts. Keep recovery usable on anchored board URLs and error messages clear of mobile navigation.
- [x] Refresh the board and task queue in place after saves. Preserve scoped URLs, ordering, counts, keyboard controls and rollback recovery.
- [x] Restore local sign-in destinations, parent navigation, board context and thread location. Clarify first login and signup approval.
- [x] Improve error pages, admin wrapping, directory search, eligibility explanations, confirmation prompts and request paging.
- [x] Align labels, dates, dashboard scope and empty states. Keep filtering, sorting and paging shareable.
- [x] Phase 10.4 merged in PR #16.

**Baseline at `b9e1f7e`** — Local Chrome with disposable data passed both `qa/browser/phase_10.py` and its `--themes` mode. Coverage included member, manager and superuser navigation, sign-in, signup, home, overview, analytics, task list, detail, forms, board, people, requests, account approval, workspace summary and account pages. The role run covered 1440, 390 and 320px. The theme run covered the main signed-in screens at 1366 and 320px. A separate superuser layout check found no page-level horizontal overflow on 16 signed-in routes at 1920, 1051, 1050, 768 and 390px. These checks do not establish contrast compliance, screen-reader behavior or support in other browsers. Failure-only pages and Django admin were outside this visual review.

## Phase 10.5 — Product usability and scale

The [second product audit](qa/reports/phase-10.4/product-audit.md) documents 24 findings, including nine rated high or high at scale. The [local review report](qa/reports/phase-10.5/test_report.md) records implementation, measurements and remaining checks on `phase-10.5/product-usability`.

- [x] **10.5.1 Board navigation (A1, A2, A3, A4, A6)**. Keep server pagination. Give desktop lanes independent scrolling, visible counts and pagers, and drag edge scrolling. Preserve position and focus across moves and returns. Expose the moved task when it sorts off-page. Compare mobile lane tabs with stacked lanes.
- [x] **10.5.2 Finding and updating tasks (A5, B3, B4, B5)**. Share filters across board and list, preserve unfinished searches, link to newly saved tasks and measure the cost of refreshing results.
- [x] **10.5.3 Assignment (B1, B2, B6)**. Distinguish namesakes, bound employee search results on the server and explain when no eligible owner exists. Preserve role, workspace and assignment rules.
- [x] **10.5.4 Daily work and reporting (C1, C2, C3, C4)**. Surface active work and due-today tasks, add a personal view for managers and connect scoped metrics to the relevant records.
- [x] **10.5.5 History and administration (C5, C6, D1, D2, D3, D4, D5, D6)**. Bound history loading, clarify event coverage, expose request age and improve account setup and identity cues. Review support, workspace and account navigation proposals with users before changing them.
- [x] **10.5.6 Verification**. Repeat the [scale and directory runs](qa/browser/product_audit.py) and compare with the audit baseline. Check uneven and full lanes, deep pages, duplicate names, keyboard and touch workflows, both themes, role boundaries and save recovery. Record remaining limitations.
- [x] Phase 10.5 merged in PR #17.
- [ ] Follow up on physical touch, larger text and screen reader checks from the [review report](qa/reports/phase-10.5/test_report.md).

## Phase 11 — Feature enhancements

The [Phase 11 measurements](qa/reports/phase-11/performance.md) cover the regressions from the [Phase 10.5 report](qa/reports/phase-10.5/test_report.md) and the cost of status refreshes.

- [x] **11.1 Board and Analytics performance.** Repeat the 100,000-task benchmark with 1,000 employees on the merged baseline. Separate SQL, rendering and browser time. Investigate the first board page (212 to 253 ms) and Analytics (119 to 268 ms). Compare at least three paired runs on identical fixtures, including page 4,000. Keep workload rankings, counts, workspace boundaries and page membership identical. Publish the timings and retain only improvements that repeat across runs.
- [x] **11.2 Smaller updates after status changes.** Request just the board or queue results after a confirmed save. Verify that a successful move causes no document navigation or full-page HTML fetch. Compare response bytes and elapsed time on the same fixtures. Preserve filters, drafts, lane positions, focus and the moved-task link. Check page boundaries, conflicts, confirmed rollback and lost responses without replaying writes.
### 11.3 Private saved task views

- [x] **11.3.1 Storage and permissions.** Scope each view to the signed-in user and the current workspace. Validate saved filters and check permissions on every read and change.
- [x] **11.3.2 Management.** Save applied filters, reopen, rename and delete views from the existing toolbar. Keep names unique within each user's workspace.
- [x] **11.3.3 Board and list.** Open on page one with live task data. Retain list ordering on the task list and lane ordering on the board. Keep missing owners visible and prevent role changes from granting access.
- [x] **11.3.4 Defaults.** Support one optional default per user and workspace. Explicit filters and All tasks bypass it. Share preferences across browser sessions.
- [x] **11.3.5 Verification.** Test with disposable users, duplicate names, changed roles, deleted owners, separate browser contexts, phone and desktop layouts, and 100,000 To Do tasks. See [local results](qa/reports/phase-11/saved-views.md).
- [x] Saved views reviewed and merged in PR #19.

**Phase exit check** — Demonstrate the selected features with disposable scenarios and record performance and permission results. Validate usefulness with real users once available.

## Phase 12 — Product gaps and team workflows

The [workflow audit and acceptance checks](qa/reports/phase-12/product-gaps.md) trace a six-task handoff and a two-session deletion on disposable data. The [implementation report](qa/reports/phase-12/deletion-and-history.md) compares the original scenario with the new behavior. Stages 12.3 and 12.4 remain proposed.

- [x] Trace assignment, active work, comments, reassignment, deactivation, recovery, completion and deletion.
- [x] **12.1 Deletion safeguards.** Show what will be lost and reject confirmation if a newer comment or task change arrived. Cover the task list and admin.
- [x] **12.2 Handoff history.** Record ownership and progress changes, including automatic assignment, retries and account deactivation. Preserve current access rules.
- [ ] **12.3 Blocked work.** Add a waiting flag and reason to open tasks. Include it in filters, saved views and workload reporting without changing scoring.
- [ ] **12.4 Personal updates.** Surface new assignments, deadline changes and comments in a scoped in-app list. Recheck access and avoid duplicate notices.

**Exit check** — Repeat the audit scenario and verify concurrent edits, rollback, role changes, workspace separation, keyboard access and large queues. Review each stage independently.

## Deployment readiness

- [ ] **Audit 11 continued.** Before deployment, verify HTTPS termination, static delivery, alerting and database restore on the intended host. Confirm CI passed for the exact release commit. Repeat load tests if the expected traffic warrants them.

## Post-deployment milestone — Real-world ML evaluation

- [ ] Continue Phase 4 item 17 after real usage begins. Confirm that eligible automatic assignments with deadlines capture observations. Evaluate completed outcomes by model version and report sample size, forecast error and limitations separately from synthetic checks. Leave conclusions pending when evidence is insufficient.

The development workspace had zero real tasks, observations and eligible completions on 31 December 2026. Synthetic fixtures support feature and performance testing. They cannot establish real-world model accuracy. This milestone does not block Phase 11.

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
