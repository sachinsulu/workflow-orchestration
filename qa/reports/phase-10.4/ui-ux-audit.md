# Workflow UI and UX audit

Reviewed the local Phase 10.4 implementation on top of b9e1f7e, including the uncommitted editor redesign. The tables preserve the findings from before the fixes. The implementation below is ready for review on the same branch.

## Implementation and verification

| Findings | Local changes |
|---|---|
| 01-05 | Explicit anchored reload actions, unsaved-change prompts, mobile notification placement and scoped board and queue updates. |
| 06-09 | Local sign-in return, reduced setup navigation, board and home return links, lane paging and comment anchors. |
| 10-13 | Keyboard move buttons, permitted drop indicators, locked reasons, invalid-field focus, 404 and 500 pages, and wrapped admin task titles. |
| 14-18 | Named deletion prompts, pending approval confirmation, filtered request paging, no-script status submit and searchable directories with eligibility reasons. |
| 19-24 | Parent navigation, action labels, full due dates, clearer metric and preview scope, role-based empty board guidance and queue filters with browser history. |

A normal status update writes once and reads the scoped page again. Only the board or queue is replaced. A failed read after a confirmed write offers a reload without submitting the write again. Recovery and sign-in can still navigate the document. Draft protection uses the browser's leave-page warning, which requires interaction and does not back up drafts.

**Local results.** All 149 pytest cases passed. Dependency, Django system and migration checks passed. Chrome phases 3, 5, 6, 8, 9 and 10 passed, including the five Phase 10 modes below. The queue checks exercise browser Back and Forward, search, sorting and pagination. The repeat admin checks found zero page-level horizontal overflow at 320px on both task change and delete. Hosted CI has not run for this local work.

Run the following from the repository root using disposable test data.

```powershell
.\venv\Scripts\python.exe -m pytest -q
.\venv\Scripts\python.exe qa/browser/phase_10.py --ui
.\venv\Scripts\python.exe qa/browser/phase_10.py --queue
.\venv\Scripts\python.exe qa/browser/phase_10.py --themes
.\venv\Scripts\python.exe qa/browser/phase_10.py --workspaces
.\venv\Scripts\python.exe qa/browser/phase_10.py --integrity
```

The UI check covers anchored conflicts including the dismissed fallback, keyboard moves, a failed read after a saved move, 320px admin change and delete screens, mobile navigation with validation errors, leaving or keeping a draft, sign-in return, comment positioning and a JavaScript-disabled submission. The in-place checks retain a reference to the original main element and verify that the results change without replacing the document. See the coverage limits below.

## Decision

Start with recovery and continuity. A user can be left with a locked board, leave an unfinished task without warning or lose their place during an ordinary status change. Keep the shared editor design and the existing sidebar. A site-wide visual rewrite would leave these failures intact.

**Browser** means reproduced in local Chrome with disposable data. **Source** means the finding follows from the implementation but was not independently reproduced. **Design** indicates a recommendation to evaluate with users. Priority reflects impact and frequency, not implementation cost.

## 1. High priority

| ID | Evidence and reproduction | Expected behavior and acceptance check |
|---|---|---|
| 01 | **Browser** Open /kanban/#lane-todo, drag a card and simulate a 409 conflict. Click Reload board. No fresh document request occurred and the conflict notice remained. The recovery link targets the current fragment. The board disables dragging before the request and leaves it disabled on conflict. | Provide a real refresh action in both the notice and its dismissed fallback. Test a conflict and a lost response with and without a fragment. A fresh read must succeed before unlocking. Never replay the write automatically. |
| 02 | **Browser** Enter a title on Create task, then choose Demo from Real. Chrome opens /demo/ with no warning. The editor is gone. **Source** The switcher deliberately sends Create task to Home. | Give a leave-or-stay choice when a draft has changed. Staying preserves all fields. Leaving opens a clean destination without moving data between workspaces. Include unsaved edits and comments in review. Do not store passwords. |
| 03 | **Browser** Move To Do to In Progress on the board. The navigation type is reload. **Source** The card is immediately put back before saving, every lane locks, then confirmation reloads the document. | Use a pending state and refresh affected board content after confirmation. Preserve the shell, workspace, lane pages, scroll and keyboard focus. Check counts, priority ordering, newly visible cards and completion history. No document navigation on a normal save. |
| 04 | **Browser** Change the task back to To Do using the inline queue select. Chrome reports reload. **Source** The HTMX row swap is explicitly suppressed. The list already tries to restore focus. | Refresh the current filtered result and totals in place. Test status grouping, search, owner, sort, last row on a page, and a member losing permission to edit a completed row. Restore focus to the task or nearest useful control. |
| 05 | **Browser** At 320 x 710 submit a blank task. Hit-testing the center of Toggle navigation returns Dismiss notification. Focus is on BODY. The first menu tap can dismiss the error instead. | Reserve space below the mobile header for messages or use an inline summary. Keep the menu and first invalid field reachable with errors open. Test several messages, keyboard use and zoom. |

**Implementation boundary for 03 and 04.** The saved task alone cannot describe a re-sorted, paginated view. Use the server's current scoped results for reconciliation, including other tasks whose priorities changed. Keep CSRF, revision checks and permission enforcement. Distinguish a confirmed rollback, a stale revision, an unknown write result and a confirmed write followed by a failed read. Test a second quick input and a late response. A login redirect can still require full navigation. Keep ordinary links and form redirects where they take the user to a new page.

Source pointers for 01-05 include [board interaction](../../../static/js/pages/kanban-board.js), [queue interaction](../../../static/js/pages/task-list.js), [notifications](../../../static/js/components/notifications.js), [toast placement](../../../static/css/components/notifications.css), [workspace routing](../../../accounts/workspaces.py) and [board pagination](../../../workflow/views/kanban.py).

## 2. Medium priority

| ID | Evidence and affected journey | Proposed acceptance check |
|---|---|---|
| 06 | **Browser** Signing in at /login/?next=/tasks/1/ lands on Home. **Source** accounts/views.py always redirects a returning user to Home. | Return to an allowed local destination after authentication. Retain mandatory first login and verify permissions again. Reject external destinations. |
| 07 | **Browser** First-login navigation advertises Home, Overview and My tasks. Visiting Tasks returns to Change password. | On mandatory setup show the setup step, appearance and logout. Restore ordinary links after success. |
| 08 | **Source** Task detail links back to tasks even when entered from the board. Board cards omit lane and pagination context. Edit and status saves route to the list. | Preserve a scoped return path for board, search and home. Test opening a card from page two, canceling and saving. Retain existing list filters and avoid arbitrary return URLs. |
| 09 | **Browser** Post a comment at 320 x 710 on the long-title, long-description fixture. The response returns to the top with Comments about 1,500px down. **Source** Thread pagination also lacks a comments anchor. | After a successful post, reveal the new comment and announce success. Keep thread pagination in context. On failure keep the draft, show the error and focus the relevant field. |
| 10 | **Source** All board cards show a grab cursor. The drop handler silently rejects disallowed columns. The heading suggests Update Status even for locked cards. Mobile stacks lanes and uses the same drag interaction. | Distinguish locked cards and explain why. Show permitted destinations while dragging. Offer a keyboard and touch action on movable cards using the same permission rules. Keep task detail as a fallback. |
| 11 | **Browser** Invalid task submission leaves focus on BODY. **Source** The shared alert says to check highlighted fields without linking to them. | Focus the first invalid field or a linked summary. Test multiple errors, non-field errors and recovery without duplicate announcements. Keep the new field descriptions. |
| 12 | **Browser** /tasks/99999/ returns a bare 404 with no links under production-style error rendering. The custom 403 has a return link. **Source** No matching custom 404 or 500 template. | Supply useful error pages with safe navigation. Do not reveal whether another workspace owns the missing record. Test missing records, denied access and server errors independently. |
| 13 | **Browser** At 320px with a 100-character unbroken title, Django admin task change exceeded the viewport by 664px and delete by 481px. The task list and add view fit. | Wrap titles, breadcrumbs and related object text. Confirm that Save, Confirm deletion and Cancel remain usable without sideways page scrolling. Keep changes scoped to admin. |
| 14 | **Source** Queue and request deletion use generic browser confirmations that omit the task or requester. The admin confirmation includes the object. | Identify the target before deletion. Test similar names, keyboard cancellation and stale records. A native confirmation is sufficient if it is specific. |
| 15 | **Source** Signup success redirects back to a blank signup form with a temporary success notice. Once it fades there is no persistent explanation of what happens next. | Show an approval-pending confirmation with sign-in navigation and accurate instructions for obtaining access. Avoid promising email delivery or a timeline. |
| 16 | **Source** Approving or deleting a request returns to page one. The list paginates at 25 and the review and cancel links omit the page. | Retain the review page and clamp it after deleting its last entry. Confirm that the next request is easy to reach. |
| 17 | **Source** Status selects submit on change, and the row has no explicit submit button. Without the shared script a changed selection can look saved. | Test with scripts blocked. Provide a working explicit submit fallback or direct users to the status editor. Confirm saved state after refresh. |
| 18 | **Design** People shows the eligible total but does not identify every individual exclusion. People and Requests require paging to find an employee. | Show a concise eligibility reason where useful. Evaluate name and employee ID search with more than 25 entries. Preserve role and workspace boundaries. |

## 3. Lower priority and design review

| ID | Observation | Recommendation |
|---|---|---|
| 19 | **Browser** No current sidebar item on task detail, edit, status, profile edit or account review. **Source** Navigation matches exact route names. | Keep the parent section visually active and use appropriate current-location semantics on nested screens. |
| 20 | **Source** Home and queue say New Task, the sidebar says Create task, detail uses Update Status and Post Comment, while editors use sentence case. Task list opens Team queue for managers. | Standardize action labels and sentence case. Preserve useful role distinctions. |
| 21 | **Source** Home and board omit the due year. The queue includes it. Undated cards omit the date while other screens use different labels. | Show the year outside the current year and use one consistent missing-date treatment. Test December and January together. |
| 22 | **Design** Home, Overview and Analytics all present task counts. Home shows up to five open tasks ordered by deadline, Overview links to lanes and Analytics adds deadline outcomes. | Clarify the purpose of each destination. Label the five-item preview and make the scope of metrics clear. Keep the two deadline definitions distinct. |
| 23 | **Design** A completely empty board shows three identical No tasks here messages. The existing empty People screen for real superusers is more actionable. | Add one role-appropriate board-level next step when all totals are zero. Keep individual empty lanes as drop targets when other lanes have work. |
| 24 | **Source** Search, sort, owner and pagination use ordinary GET navigation. Those navigations are distinct from the forced reloads in 03 and 04. | Keep shareable URLs and browser history. Prioritize faster filtering only if repeated navigation is disruptive. Clear filters should have an explicit decision about retaining sort. |

## Coverage and limits

- Chrome with a temporary SQLite database, synthetic accounts and the existing Phase 10 server harness. No developer records were modified. The navigation and error probes were ad hoc. This report is the evidence record, not a new automated test suite.
- Checked 23 route or state combinations at 1440, 1051, 768, 390 and 320px wide with a 710px viewport height. These included login, signup, Home, Overview, Analytics, task list and no results, create, detail, edit, status, board, People, Requests, account approval, profile, edit profile, password, workspace summary, demo Home, demo task list, demo board and a missing task. No page-level horizontal overflow or unresolved aria-describedby references appeared in that sample. This does not prove all controls are unobscured.
- Additional 390px checks covered member and manager task access, People, denied requests and demo access, and the mandatory first-login redirect. Seven 320px admin checks covered the index, task list, add, change, delete, users and signup requests.
- Earlier Phase 10.4 checks covered both themes and system appearance, password validation, keyboard focus, menu Escape, editor centering, workspace navigation and save recovery. The 42 local screenshots in qa/results/phase-10.4 cover the three redesigned screens only.
- Reviewed shared templates, application scripts, account and workflow routing, task lifecycle controls, error and retry templates, workspace switching, dashboards and admin overrides. The dedicated retry screens and all combinations of conflict, expiration and server failure were not re-exercised in this pass.
- No real-device touch tests, screen-reader sessions, password-manager testing, full contrast or zoom audit, Firefox or Safari coverage, or user research. No accessibility conformance claim. Validate the proposed changes with those checks before release.

## Original review order

1. Reproduce 01, 02 and 05 first. These can block recovery or interrupt work.
2. Address 03 and 04 together. Make the existing Chrome tests assert a stable document and correct persisted data instead of waiting for navigation.
3. Review 06-18 by journey, then decide which 19-24 refinements justify their cost. Keep Phase 11 separate.
