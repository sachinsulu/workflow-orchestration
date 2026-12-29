# Phase 10.4 product audit

**Planning decision.** Publish Phase 10.4 for review and schedule these 24 findings in [Phase 10.5](../../../ROADMAP.md#phase-105--product-usability-and-scale). Start with finding work, keeping your place on the board and identifying the right employee. These are problems even when a save succeeds. The findings below describe the local Phase 10.4 implementation after the first audit fixes. No proposed change in this report has been applied to the application.

## Evidence at a glance

[Board at the top](evidence/kanban-1366.png) | [Same board after scrolling](evidence/scrolled-1366.png) | [Phone board](evidence/kanban-390.png) | [Phone queue](evidence/tasks-390.png)

At 1366 x 768, two complete To Do cards fit beside three In Progress and two Done cards. After 1,800px of scrolling, the bottoms of the other lanes were already 1,028px and 1,198px above the screen. There was no visible drop target in either lane. The page was 6,031px tall even with pagination.

**Board recommendation.** Keep server paging. Give desktop lanes their own scrolling card areas inside a viewport-height board. Keep lane titles, counts and page controls outside those scroll areas. Do not put three nested vertical scroll areas on a phone. Compare a single selected lane with persistent status tabs against the current stacked design.

### Complete items visible before scrolling

Superuser in Real with 100 To Do, three In Progress and two Done. Each To Do card has a short title, description, owner, deadline, priority and move action. People and Requests each have 100 entries. Counts include only fully visible items in the measured viewport. Board counts refer to To Do only.

| Viewport | Board | Task list | People | Requests |
|---|---:|---:|---:|---:|
| 1920 x 1080 | 3 | 15 | 11 | 14 |
| 1366 x 768 | 2 | 9 | 7 | 9 |
| 1024 x 768 | 1 | 7 | 5 | 7 |
| 800 x 900 | 2 | 8 | 8 | 10 |
| 768 x 1024 | 2 | 11 | 10 | 12 |
| 390 x 844 | 1 | 3 | 3 | 4 |
| 320 x 710 | 0 | 2 | 1 | 2 |

The four screens had no page-level horizontal overflow in these 28 checks. That result misses the vertical navigation cost.

## Findings in review order

**Observed** means reproduced in Chrome on synthetic records. **Source** means verified in the implementation. **Design** marks a proposal requiring user feedback. Priority reflects how easily someone can lose track of work, act on the wrong record or get blocked. These are not counts of failed automated tests.

### A. Keep work visible and findable

| ID | Priority and evidence | Problem | Proposed change and acceptance check |
|---|---|---|---|
| A1 | High, observed | Longer lanes push shorter drop targets and all counts out of view. There are no lane-local scroll containers. | Scroll only cards on desktop. With 25/3/2 cards, move card 25 without scrolling the whole window. Keep headers and pagers visible. Check both edge directions during drag, wheel, keyboard and touch. Existing global drag auto-scroll was not independently verified. |
| A2 | High, observed | At 390 x 844 with 30 tasks per status, the Done jump worked. Next opened /kanban/?done_page=2 at scroll Y 0. Done started 9,037px below the viewport. | Preserve the selected lane on paging and Back. At 390px confirm that the first result of the requested page is visible and focus stays in Done. Use a lane anchor as the ordinary-link fallback. |
| A3 | High, observed | With 30 tasks in each status, 75 cards rendered. Moving a low-priority To Do succeeded, then its card vanished from the rendered board. It was on In Progress page two. Focus landed on the lane and the notice had no task link. | Name the task in the confirmation. Provide a durable way to locate it even when sorted onto another page. Do not force it to the top or override server ordering. |
| A4 | High, observed | A member clicked the last visible page-one move button at scroll Y 4,675. Once focus settled the document had jumped to Y 158. Back to board from the last card on page two restored the page number but landed near the lane start at Y 137. | Preserve each lane position per tab, workspace and filter. Keep the next source card reachable for repeated work. Make following the moved task an explicit option. Verify after detail, edit, cancel and a save. |
| A5 | High, observed and source | 100,000 To Do tasks produce 4,000 pages with only sequential lane links. There is no board search. In the 50 To Do member scenario the first queue page contained only To Do, even with active work. Sorting by status and the default queue use the same ordering. | Add shared search and explicit filters for status, owner where authorized, overdue, due today and priority. Preserve scope in links and counts. Find an active task without paging through To Do. Replace redundant sorting with a clear grouping control. |
| A6 | Medium, observed | The phone board at 390px uses over 500px before the first To Do card. The 320px sample shows no complete To Do card. A tablet at 800px stacks lanes, while the 1024px layout shows only one complete To Do card. | Shorten repeated instructions and compress secondary metadata. Test a compact card with optional description. Keep owner, status action, priority and overdue state readable. Test around the 800px breakpoint and at increased text size. |

### B. Make assignment and updates reliable

| ID | Priority and evidence | Problem | Proposed change and acceptance check |
|---|---|---|---|
| B1 | High, observed | The queue owner picker presented two identical Sam Lee labels for two different people. Create task shows usernames while cards use display names. [People](evidence/users-390.png) shows more identity information than the place where assignment happens. | Use display name plus a unique permitted identifier in assignment, filtering and review. Verify two namesakes can be selected, confirmed and distinguished after reload. Keep employees from other workspaces out of results. |
| B2 | High at scale, observed | Native pickers include every eligible person or distinct task owner. At 100,000 employees, Create task returned 100,001 options. A queue with 25 rows returned 100,056 select options across all controls. | Use server-side search with bounded results, keyboard selection, current value and Automatic/Unassigned options. Test by employee ID and name. Ensure authorization, eligibility and manually retained owners still work on submission. |
| B3 | High, observed | A manager created New assignment with a deadline-free task in a busy queue. The success message identified the username. The task was absent from page one and the notice had no link. Searching by title found it. | Link to the saved record by ID or open detail with a return path. Verify two tasks with identical titles and a task sorted off page one. Preserve safe retries. |
| B4 | Medium, observed | A manager typed an unsubmitted search, then changed a row status. Replacing the queue erased the search text. | Preserve the typed value separately from the applied URL, including cursor state when editing. Never silently apply an unfinished search. Test delayed saves and refreshing another row. |
| B5 | Medium, source | Normal moves avoid document navigation but still fetch and parse the whole scoped HTML page. A board save locks all lanes. The queue redraws tools even for a single row change. | Measure write plus refresh before optimizing. Prefer a scoped results fragment and avoid re-fetching an unbounded directory. Preserve totals, revisions, duplicate protection and truthful failure messages. Do not enable concurrent moves without ordering and conflict checks. |
| B6 | Medium, source | Automatic assignment is available on creation even when there are no eligible people. A manager can discover the limitation only after submitting. Edit uses Unassigned for a different operation. | Explain zero eligible owners before submission and distinguish leaving a task unassigned from retrying automatic assignment. Confirm an unassigned result has a clear next step. |

### C. Help people decide what to do next

| ID | Priority and evidence | Problem | Proposed change and acceptance check |
|---|---|---|---|
| C1 | High, observed | [Member Home](evidence/member-home.png) showed five overdue tasks but omitted the in-progress Critical delivery due today. The preview uses the same icon for all open states. | Show active work and due-today counts alongside the deadline preview. Let a member resume current work directly. Verify when five or more older overdue tasks exist. |
| C2 | Medium, observed and source | The manager sees team work by default and can also be assigned tasks. Finding personal work means opening the list and locating their name in the owner selector. | Add a role-aware Assigned to me shortcut and a clear way back to the team. Test managers with no tasks as well as mixed assignments. |
| C3 | Medium, observed | [Analytics](evidence/manager-manager-dashboard.png) repeats Overview totals and completion graphics. In the 61-task scenario it showed zero percent completed but did not identify which owner had most open tasks or what was overdue. | Use Overview for navigation and Analytics for actionable workload and deadline exceptions. Start with counts and drill-downs. Validate demand for trends before building more charts. Keep original versus final deadline metrics distinct. |
| C4 | Medium, source | Home, dashboard totals, board and list provide different ways into work. A metric takes users to a lane anchor, while priority breakdown sends them to a general list. | Carry the selected metric into the destination. Compare counts under identical workspace and role scopes. Retain both board and list because their useful densities and workflows differ. |
| C5 | Medium, observed | A synthetic detail with 1,000 comments and 1,000 history events rendered 25 comments and all 1,000 events while history was collapsed. The HTML was 237,741 bytes. At 390px expanding history pushed Comments from Y 761 to Y 92,136. | Load recent history on demand, paginate older events and preserve thread position. Stress case, not a claim about typical usage. |
| C6 | Medium, source | History records deadline changes, completion and reopening. The label Task history can imply it also explains assignment or movement into In Progress. | Label its actual coverage. Decide whether assignment history is needed before adding new stored events. Never infer missing historical changes. |

### D. Reduce onboarding and administration friction

| ID | Priority and evidence | Problem | Proposed change and acceptance check |
|---|---|---|---|
| D1 | Medium, observed and source | [Requests](evidence/pending-requests-390.png) lists name and employee ID without request age. A reviewer cannot judge how long people have waited. | Show submitted date or age from the existing creation timestamp. Keep oldest-first review, search and page retention. Test a backlog of differently aged requests. |
| D2 | Medium, observed | Review account request labels the temporary credential Password and presents no visible password guidance before validation. The username area repeats Required. | Explain the temporary credential and mandatory first login, show configured rules once and clarify the handoff. Never echo the password in a notice or log. |
| D3 | Medium, source | Signup confirmation tells applicants to contact an administrator. The sign-in screen offers no recovery guidance and the app does not identify a support route. | Provide an agreed help route or instructions only after confirming the organization's process. No invented email delivery or automated reset promise. |
| D4 | Medium, source | Profiles expose contact data and role. Username is easiest to find in Edit profile. Directory eligibility is visible, but managers must leave People to see an employee's workload. | Show the sign-in identifier on Profile. Link eligible People entries to the scoped owner queue. Confirm phone, email and employee ID remain limited to authorized viewers. |
| D5 | Lower, source | The Real/Demo/All control looks like three equivalent scopes. All is read-only and exiting it opens Home. A create-page switch also opens Home. | Label All as Compare, explain scope changes before navigation and test a manager versus a real superuser. Keep workspace boundaries and draft warnings intact. |
| D6 | Lower, design | Profile and Password have separate navigation entries plus another password action on Profile. Account settings are low-frequency relative to daily task work. | Test consolidating account actions if sidebar space is needed. Keep first-login setup and direct links. Do not remove discoverable actions without user feedback. |

## Scale results

Local headless Chrome with Django's local WSGI server and disposable SQLite. Time starts just before navigation and ends after document load and font readiness. Each number in the first table is the median of three sequential loads with a warm browser. These are directional observations, not a capacity guarantee or a measurement of scoring latency.

| 100,000 To Do, 3 In Progress, 2 Done, 1,000 employees | Median ms | HTML bytes |
|---|---:|---:|
| Board first page | 212 | 29,169 |
| Board To Do page 4,000 | 615 | 28,817 |
| Queue first page | 260 | 119,698 |
| Queue page 4,000 | 471 | 120,466 |
| Queue search for one invoice | 231 | 70,382 |
| Create task | 168 | 48,565 |
| Home | 210 | 7,356 |
| Overview | 106 | 6,089 |
| Team analytics | 119 | 7,101 |

The board rendered 30 cards on both measured pages. Deep paging took longer but did not grow the visible card count. The single-result queue still returned more than 70 KB. The owner selector remained populated.

| Separate stress run with 100,000 employees, requests and To Do tasks, one task per employee | Single load ms | HTML bytes |
|---|---:|---:|
| People page 4,000 | 347 | 19,657 |
| Requests page 4,000 | 137 | 23,313 |
| People search by employee ID | 169 | 6,237 |
| Create task | 7,720 | 4,584,571 |
| Queue first page | 5,751 | 6,624,706 |

This second run deliberately exaggerates directory size. It shows why task pagination alone cannot bound the size of forms and filters. A company with 100,000 tasks does not necessarily have 100,000 employees.

## Reproduction and limitations

[Scale and layout data](evidence/data.json) | [Directory data](evidence/directory.json) | [Measurement script](../../browser/product_audit.py)

Run from the repository root. The harness creates a temporary database and writes only local results under qa/results/product-audit. The directory run is heavier and optional.

```powershell
.\venv\Scripts\python.exe qa/browser/product_audit.py
.\venv\Scripts\python.exe qa/browser/product_audit.py --directory
```

The default run grows To Do through 0, 1, 10, 100, 1,000 and 100,000. Five other tasks are added at 100. The JSON tasks field counts To Do only. The first density fixture is skewed on purpose. Timing fixtures bypass scoring using bulk inserts. The separate role journeys, 30/30/30 lane test and long history probe were interactive Chrome checks using additional disposable fixtures, outside the two commands. The screenshots capture synthetic identities only.

This review included member, manager and real superuser sessions. It sampled role-specific journeys and reviewed templates for the remaining recommendations. The earlier [interaction audit](ui-ux-audit.md) covers first login, role restrictions, admin wrapping, recovery, error pages and themes. Those checks were not all repeated here. No production workload, concurrent-user load, real touch hardware, assistive technology, external browser engines or user interviews were tested. Validate compact cards and mobile lane selection with representative users before treating them as settled design choices.
