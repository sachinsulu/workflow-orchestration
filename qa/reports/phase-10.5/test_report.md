# Phase 10.5 local review

The [Phase 10.4 audit](../phase-10.4/product-audit.md) lists the original findings. These checks used local Chrome and synthetic records in disposable SQLite databases. Timings include navigation and font readiness. They describe individual runs on this machine. They do not establish production capacity.

## Board and task changes

- A1 to A4 and A6. At 1366 by 768, the [desktop board](evidence/kanban-1366.png) fits in 768 pixels, down from 6,031. [Scrolling To Do by 1,800 pixels](evidence/scrolled-1366.png) leaves the window at zero and all three lane bottoms at 749. Headers and pagination stay visible. Each status has its own page of 25. The interaction run rendered 75 cards across three full lanes, checked drag scrolling in both directions, returned from detail at the previous offset and moved a task by keyboard. A link identifies the moved task even when sorting puts it on another page.
- [Phone at 390 by 844](evidence/kanban-390.png). One selected status replaces the long stack. Two complete To Do cards fit initially, up from one. A touch-emulated tap opened the second Done page. Use move buttons on phones. The page still scrolls through the selected batch. No horizontal document overflow appeared at the seven sampled widths from 320 to 1920.
- A5 and B3 to B5. Board and list share owner, deadline, status, priority and text filters. A saved task links directly to its ID. Inline updates preserve typed searches. A board move took 183 ms and a list change 168 ms in one interaction run with 159 tasks. Both include the follow-up read. Successful changes refresh results in place. The client still fetches a scoped HTML page to reconcile ordering, totals and revisions. Board moves remain serialized.
- B1, B2 and B6. Names include usernames. Search returns up to 25 matches plus a retained selection when needed. Server validation still checks eligibility. The creation form explains when no automatic assignment candidate exists. Tests cover duplicate names, retained manual assignment, cross-workspace isolation and people with no work.

## Daily work and account changes

- C1 to C4. Home links to active work and today's deadlines. Managers can open their personal queue. Analytics adds overdue and unassigned work and the five busiest owners. Metrics link to scoped tasks.
- C5 and C6. Task detail loads deadline and completion events on demand, ten at a time. The regression fixture checks 23 events and authorization. The original 1,000-event stress case was not repeated.
- D1 to D4. Requests show submission dates. Approval explains temporary credentials and first login. Sign-in help directs people to their workspace administrator. Profile shows the username. People links to open work.
- D5 and D6. Compare opens the read-only summary. The switcher warns when changing workspaces opens Home. Password is available under Profile. Direct password URLs and forced first login remain available.

## Scale comparison

[Scale data](evidence/data.json) uses 100,000 To Do tasks, three In Progress, two Done and 1,000 employees for the largest run. Each value below is the median of three visits in milliseconds. Layout samples used 100 To Do tasks and the same two shorter lanes.

| Page | 10.4 | 10.5 |
|---|---:|---:|
| Board | 212 | 253 |
| Board To Do page 4,000 | 615 | 617 |
| Task list | 260 | 206 |
| Task list page 4,000 | 471 | 424 |
| Create task | 168 | 75 |
| Analytics | 119 | 268 |

Analytics now runs an additional workload aggregation. Profile that query and board filtering on representative production data before promising latency targets. Deep pages still use offsets.

[Directory data](evidence/directory.json) uses 100,000 employees, requests and tasks each. Each route was visited once. Option counts include all selects in the main content.

| Page | Options before and after | HTML bytes before and after | Milliseconds before and after |
|---|---:|---:|---:|
| Create task | 100,001 to 26 | 4,584,571 to 8,537 | 7,720 to 124 |
| Task list | 100,056 to 93 | 6,624,706 to 62,518 | 5,751 to 315 |

## Verification and limits

Dependency, Django system and migration drift checks passed. All 153 pytest cases passed. Local Chrome checks covered phases 3, 5, 6, 8, 9 and 10, including roles, workspace separation, themes, inline saves, stale revisions, rollback, locks and lost responses. See the [README](../../../README.md) for the three product audit commands.

Physical touch devices, screen readers, increased text size and hosted CI remain unverified. Review the layouts, new navigation and measured slowdowns before Phase 11.
