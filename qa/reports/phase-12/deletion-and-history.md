# Phase 12.1 and 12.2 local verification

## Repeating the original failure

The [audit](product-gaps.md) found that a second comment could disappear after a manager opened the task list. The repeat used a freshly migrated in-memory SQLite database, a manager and two members. The manager reviewed deletion before the second comment arrived and submitted the original confirmation afterward.

| Result | Before | After |
|---|---|---|
| Task revision before and after the comment | 6 and 6 | 6 and 6 |
| Delete response | 302 | 409 |
| Remaining tasks for the reviewed ID | 0 | 1 |
| Remaining comments | 0 | 2 |
| Remaining history entries | 0 | 8 |
| Retired submission keys for that task | 1 | 0 |

The eight entries were assignment, start, reassignment, release on deactivation, return to To Do, manual assignment, start and completion. The former owner received 404 and the new owner could read the discussion. Home still showed only five upcoming tasks. Searching by a reason written in a comment still returned no match. Those limitations remain for the later proposals.

## Implementation and verification

- The list and Django admin show a server-rendered confirmation with the task title, status, comment count, event count and permanent deletion warning. A signed review identifies the user, path, task and versions. The transactional delete checks both versions in its conditional write. A retry after a database lock retains the original token.
- A separate discussion revision tracks comment creation, editing, moving between tasks and removal through model saves and deletes. Normal task edits use the existing task revision. Direct SQL, bulk creation and queryset updates bypass model hooks and must be avoided for comment writes.
- Handoff events record the final owner after scoring inside the existing transaction. Earlier handoffs are not reconstructed. History pages show ten entries. The query count was unchanged between the first ten events and page 100 of a 1,000-event fixture.
- All 169 pytest cases passed. Chrome phases 3, 5, 6, 8, 9 and 10 passed including UI, integrity, queue and workspaces. Tests covered separate sessions, role and workspace boundaries, admin comment changes, rollback, safe retry, and keyboard review and cancellation with JavaScript disabled at 320px.
- Dependency, Django system and migration drift checks passed. Fresh test databases and a populated migration upgrade passed. Migration 0011 was applied to the project SQLite database after checking the target and migration plan. Task, comment and event counts were unchanged and foreign key checks passed.
- The disposable scoring benchmark with --peers measured median create and confirmed delete POST times in milliseconds. With 10, 50, 100 and 500 open peers, the pairs were 81/71, 78/70, 92/83 and 197/178. The deletion timings exclude opening the review. These local samples do not establish production capacity.

Confirmed deletion remains permanent. Hosted CI, real devices and production database concurrency were not verified.
