# Phase 10.2 design review

Open [concepts.html](concepts.html) locally in a browser. The top strip controls the comparison. It would be removed from the application. All three designs use the same 14 fictional tasks on Wednesday, December 23, 2026. Switch themes, search by owner or title, open a task and try changing its status. Changes stay in the preview until reset or reload.

## Decision

**A · Queue was selected for the task-list pilot.** It prioritizes scanning work by status while keeping ownership, priority and deadline together. It showed the most complete tasks on phones and came within one task of Dispatch on desktop. The pilot labels overdue work and lets authorized users update status directly in the row.

| Concept | Starting question | Signature | Tradeoff | Complete tasks at 1366 / 390 / 320 px |
| --- | --- | --- | --- | --- |
| A · Queue | What is moving and what is waiting? | One status marker and count per group. A compact owner index filters the ledger. | The deadline is secondary. Opening a task to change status adds a step. | 11 / 5 / 5 |
| B · Agenda | What needs attention today? | A dated desk calendar with overdue work first and undated work explicitly grouped. | Lower density. A closed task moves to Completed regardless of its date. | 7 / 3 / 3 |
| C · Dispatch | Who has open work? | Each employee has a column of work slips. A highlighted rule marks an owner with overdue work. | The phone stacks owners, making direct comparisons slower. Counts alone cannot measure effort. | 12 / 2 / 2 |

Counts are from Chrome at 850 px height, including the comparison strip. The current superuser list showed six full rows at 1366 and one at 320, with different data and full application navigation. The prototypes omit production navigation, creation, edit and delete actions, workspace controls, pagination and the backend. These figures measure layout density only. Retest the chosen layout with those requirements restored.

## Current screen audit

Reviewed 21 first-viewport captures at each of 1366 and 320 px from the Phase 10.1 merge `09a130e`. The local screenshots are in `qa/results/phase-10.2/`. The fixtures include real-workspace test users, a simulated failed deletion and a denied member request. These are design judgments. The supplied Apple Design skill informed the accessibility checks. Its reference pages were unavailable, so no Apple wording or current platform requirements were independently verified.

| Capture | Screen | What to change |
| --- | --- | --- |
| 1–2 | Login, signup | The split-screen slogan takes half the desktop and competes with the form. Keep the identity, credentials and approval explanation together. |
| 3 | Home | The illustration occupies prime space while the next work sits below. Lead with overdue and upcoming work. |
| 4–5 | Overview, team analytics | Both repeat the same counts. Stacked mobile metrics push the breakdown below the fold. Use a single status summary and let managers drill into the affected tasks. |
| 6, 21 | Manager and member task lists | Remove the repeated destructive buttons from the scan path. Keep status editable by keyboard. Reserve one action menu for less frequent commands, with delete confirmed separately. |
| 7 | Kanban | The priority badge competes with the title on every card. Keep the task title first and use a short deadline label for exceptions. Preserve column links and full counts. |
| 8–9, 11 | Create, edit, update status | The same navigation and workspace controls crowd a focused form. Show scope in the heading and keep the primary action reachable. Preserve conflict recovery and draft values. |
| 10 | Detail and comments | The title and update action separate at phone width. Keep status next to the title, then description, ownership and a visible comment count. |
| 12 | People | The mobile directory gives every field a line, including absent values. Start with name, role and department. Expand contact details on demand. |
| 13–14 | Requests, create user | Make the approval decision explicit and keep the employee ID visible during review. Separate removal from the approval action. |
| 15–16, 19 | Profile, password, edit profile | Department breaks mid-word on a narrow profile. Stack labels above values. Use consistent action placement and preserve first-login instructions. |
| 17 | All workspaces | Scope, heading and sidebar repeat the destination. Retain a visible read-only label and separate synthetic counts. |
| 18, 20 | Failed deletion, access denied | Preserve the specific reason and recovery action. A temporary notification should never be the only way to understand a failed operation. |

## Design system candidates

The colors and sizes below are proposed web values. The ratio column gives the lower computed sRGB contrast against either surface for ink, muted text, accent and signal respectively, relative to 1. All four exceed 4.5 on both surfaces. Active states also use text, shape or weight.

| Variant | Surface | Ink | Muted | Accent | Signal | Secondary surface | Minimum contrast by role |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Queue light | `#FFFFFF` | `#161B24` | `#555F70` | `#2550BD` | `#B03326` | `#F3F5F8` | 15.81 / 5.90 / 6.49 / 5.74 |
| Queue dark | `#171A20` | `#F2F5FC` | `#B1BBCB` | `#94B6FF` | `#FF9A86` | `#21262E` | 13.93 / 7.85 / 7.52 / 7.40 |
| Agenda light | `#FAF8F1` | `#222D24` | `#566359` | `#206047` | `#9B3420` | `#EEEEE4` | 12.24 / 5.41 / 6.37 / 6.19 |
| Agenda dark | `#161E19` | `#FAF8EE` | `#B5C1B8` | `#91D9B2` | `#FFA289` | `#222E27` | 13.26 / 7.58 / 8.58 / 7.24 |
| Dispatch light | `#F3F3EF` | `#20221F` | `#555B53` | `#913709` | `#AD2230` | `#FFFFFF` | 14.41 / 6.28 / 6.85 / 6.19 |
| Dispatch dark | `#191B18` | `#F5F5F2` | `#BEC3BB` | `#FFAD73` | `#FF9CA2` | `#272A26` | 13.30 / 8.10 / 7.94 / 7.28 |

Use the existing local Inter variable font for controls and body copy at 14–16 px. Use 12 px monospace for references, 13 px for metadata and a 4 px spacing rhythm with 6 px half-steps around compact controls. Queue uses a 27 px heading and 48 px minimum desktop rows. Agenda uses Georgia for its 42–77 px date and 24–30 px day labels. Dispatch uses a 32–61 px bold heading and 17 px task titles. Use native filter controls and a modal dialog with Escape and Cancel. No ornamental motion or translucent overlays are needed.

```text
              Regular width                        Compact width
Queue         Owner index | Status / title / due   Filters
              Everyone    | Owner / priority       Group / title / owner + due

Agenda        Date / filters                       Date / filters
              Day         | Task / status / owner  Day / title / status + owner

Dispatch      Filters / team                       Owner filter
              Owner A | Owner B | Owner C          Owner A / work slips
              Slips   | Slips   | Slips            Owner B / work slips
```

## Verification and next gate

Chrome exercised all three concepts at 320, 390, 768, 1051 and 1366 px in both appearances with reduced motion. At default and 200% root font size the document stayed within the viewport horizontally. Search, empty results, owner and status filters, keyboard opening, changing a sample status and reset passed. Physical touch devices and screen readers remain untested.

### Working task list

Queue groups the full filtered result by status before pagination. Each heading counts the rows on that page. Priority, due date and status remain available as separate list sorts. Managers and superusers filter by owner beside search so the existing navigation can stay in place.

Run `.\venv\Scripts\python.exe qa/browser/phase_10.py --queue` from the repository root. The disposable manager fixture reuses the 14 prototype records. Deadlines are evaluated against the current local date. At 850 px tall, Chrome showed 11, 9, 8, 5 and 5 complete rows at widths of 1366, 1051, 768, 390 and 320 px respectively. Screenshots are saved locally under `qa/results/phase-10.2/queue-live-*.png`.

The pilot check covers keyboard actions, filtering, delayed saves, stale revisions across tabs, network failure, reload and retry. Phase 8 covers a real SQLite lock. Physical devices and screen readers remain unverified. The user approved the task-list pilot before the rollout.

### Application rollout

The navigation menu and sign-in pages share the appearance control. The selected Queue palette applies to the existing employee-facing and manager-facing pages, including the superuser workspace switcher and account requests. Django administration keeps its own styling.

Home shows the first five open tasks in deadline order. Status totals link to the corresponding board columns. People keeps identity and role visible with contact details available on demand. See [local verification](../../qa/reports/phase-10.2/test_report.md) for phone and desktop coverage.
