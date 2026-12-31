# Phase 12 product gap analysis

Reviewed merged commit `cfa353e` on 31 December 2026. This is a workflow audit and implementation proposal. The application still has no real users. Priorities reflect potential data loss, missed work and available workarounds. They are not estimates of how often users encounter these problems.

## What to address first

**A manager can permanently erase a comment posted after the manager opened the task list.** The delete action checks the task revision. Posting a comment leaves that revision unchanged. The confirmation names the task but omits the discussion and history that will be removed. The retired submission key prevents replay. It cannot restore the task.

Start with deletion safeguards. Then record handoffs before building an activity feed. Without those records, a feed would miss changes made by automatic assignment and staff deactivation.

## Scenario evidence

Two local Django client runs used freshly migrated in-memory SQLite databases. One manager and two members worked in Real with six synthetic dated tasks assigned to the first member. The second run added a separate manager session for the final deletion. The table gives the reproduction steps and observed results. No developer records were used.

| Step | Observed result | Interpretation |
|---|---|---|
| Create six invoices with increasing deadlines and sign in as the first member | The sixth appeared in the list and fell outside Home's five earliest deadlines | Home follows its stated ordering. It cannot reliably signal new work. |
| Start the sixth task and post "Waiting on supplier" | The task was In Progress, one comment existed and the manager's task search for supplier returned no match | Search covers title and description. Managers cannot filter for blocked work. |
| Reassign the active task to the second member | Revision 2, still In Progress, zero events. Former owner received 404. New owner could read the comment. | Access transferred correctly. The new owner cannot tell when or why the assignment changed from history. |
| Deactivate the second member with a model save | Revision 3, unassigned To Do, zero events. The manager found it in the unassigned queue. | Recovery works, but the reason for returning to To Do is lost. |
| Restore the first owner, start again and finish | Revisions 4, 5 and 6. The only event was completion. | Completion tracking works. Ownership and start history are absent. |
| Open the list in the manager session, then add a final comment as the member | Two comments, revision still 6 | The manager's existing delete form remains valid. |
| Submit the manager's original delete form with revision 6 | HTTP 302. Database counts for that task were zero tasks, zero comments, zero events and one retired submission key. | Confirmed irreversible loss through the current application flow. |

### Source review

- [Task actions](../../../workflow/templates/workflow/partials/task_row_partial.html), [comments and deletion](../../../workflow/views/tasks.py), [model relationships](../../../workflow/models.py) and [admin deletion](../../../workflow/admin.py) establish the deletion paths. Admin was inspected separately in source. The two-session test exercised the task list.
- [Task service](../../../workflow/services/tasks.py) records deadline and completion changes before automatic assignment finishes. [Account cleanup](../../../workflow/signals.py) releases work through the service. Capture the final owner after scoring to include automatic assignment and retries.
- [Task visibility](../../../workflow/permissions.py), [filters](../../../workflow/views/listing.py) and [Home](../../../accounts/views.py) provide current scoped queues. [Feedback messages](../../../templates/components/alerts.html) confirm actions to the person taking them. There is no persistent recipient inbox or read state in the task models.
- [Status rules](../../../workflow/lifecycle.py) and [scoring](../../../workflow/services/scoring.py) treat To Do and In Progress as open. Adding another status would require changes to scoring, reporting, saved filters and the board. A separate waiting flag preserves those rules.

## Proposed delivery order and acceptance checks

### 12.1 Protect deletion and recent discussion

**Priority 1.** Use a server-rendered confirmation for individual task deletion. Show title, status, comment and event counts and a permanent deletion warning. Offer Cancel and return to the original filtered page. Require an explicit confirmation even without JavaScript.

- Bind the confirmation to the task revision and the discussion reviewed. If the task or discussion changes after confirmation is displayed, reject the stale submission and ask for fresh review. Check the snapshot and delete in the same transaction. Verify both list and Django admin paths.
- Repeat the two-session scenario above. A comment added before confirmation must be reflected in the review. A comment added after review must prevent deletion. A rejected or cancelled delete preserves all rows. Ordinary comments should not create unrelated status-edit conflicts.
- Test manager, superuser, assignee, unrelated user and cross-workspace requests. Keep CSRF, workload updates, retired submission keys and rollback handling intact. Confirm a deliberately approved delete still works.
- This stage prevents accidental deletion. Archive, undo and automatic retention need a separate decision about which records remain visible and count toward analytics.

### 12.2 Record assignment and progress changes

**Priority 2.** Extend the existing paginated history. Record initial assignment, reassignment, release, start and return to To Do. Identify the prior and new owner where applicable, timestamp, actor or system origin and cause when known.

- Cover manual edits, automatic assignment, retry, deactivation, admin, list and board. Record changes inside the save transaction after the final owner is known. Do not invent historical events or double-count completion and reopening.
- Repeat the handoff scenario. The new owner and manager can reconstruct the sequence. The former owner loses access. A failed save, duplicate request or unchanged status creates no extra event.
- Keep older deadline records readable and load ten events per page on demand. Check query counts with 1,000 events.

### 12.3 Make blocked work visible

**Priority 3.** Let an assignee or manager flag an open task as waiting and supply a short reason. Keep its existing status, workload and deadline. Display the flag on cards and rows. Make it available in shared filters, saved views and a manager count that opens the same scoped records.

- Verify that a manager can find the supplier example without searching comments. Show who flagged or cleared it and when. Preserve the flag across reassignment so the next owner sees the blocker.
- Reject unauthorized, stale and cross-workspace updates. Clear the flag on completion and record the change. Reopening starts unflagged. Waiting does not pause overdue calculations.
- Compare filtered counts on the list, board and report. Exercise desktop, keyboard, phone and a 100,000-task fixture.

### 12.4 Surface new work and replies

**Priority 4.** Start with a private in-app list of new assignments, changed deadlines and comments on owned work. Show unread count and a paginated list. Defer email, real-time delivery and manager-wide subscriptions until there is evidence of demand.

- The sixth invoice must surface even if its deadline falls outside Home's first five. Notify the current owner once per committed change. Suppress self-notifications, retries and rollbacks.
- Recheck visibility before rendering counts, content or links. Reassignment, deletion and role changes must not leave private task information in an old recipient's feed. Test Real and Demo separately.
- Opening an item marks it read for that recipient only. Verify independent sessions, bounded queries and keyboard access. Plain page loads are sufficient for the first release.

## Review boundary

Only the deletion sequence demonstrates a concrete loss of data. The remaining recommendations address observed workflow limitations. Validate them with a small pilot before expanding scope. Ask whether managers can reconstruct a handoff, find stalled tasks and notice new assignments without polling every queue. Keep existing accessibility and deployment follow-ups open. Real forecast evaluation stays post-deployment.
