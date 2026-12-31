# Phase 11.3 saved views review

[Desktop task list](saved-list.png) and [320px dark phone board](saved-phone.png) show a synthetic account managing the same private view.

## Behavior

Select filters or a list order and open Saved views. Save the applied settings, then open the named link from either surface. Each view starts on page one and uses live results. A saved list sort leaves the board's lane order unchanged. The optional default applies to the bare board and list URLs. Explicit filters, All tasks and dashboard totals take precedence. Removing a view leaves tasks intact.

Each account has independent Real and Demo settings. The database enforces unique names within a scope and one default. Filters are validated on save. Current role and workspace rules govern task reads. Revoking manager access disables owner-specific links. A missing owner produces an empty result with a visible unavailable selection.

## Local results

- All 164 pytest cases passed, including fresh database setup and a populated upgrade to the latest migrations. New cases cover separate users and sessions, defaults, invalid renames, deletion, revoked access, owner removal, member search, workspace boundaries and CSRF.
- Dependency, system and migration drift checks passed. The developer SQLite database received migrations 0009 and 0010 without resetting data. Browser tests used disposable databases.
- Chrome phases 3, 5, 6, 8, 9 and 10 passed, including workspace switching, themes, UI, queue and integrity checks. Product interactions passed for lane scrolling, keyboard moves, drafts, mobile paging and session isolation.
- The saved views Chrome scenario saved a filter from page two, applied it as default, reopened it on a 320px touch-emulated board in another browser context, renamed it, bypassed it, verified separation from Demo and deleted it. The contexts shared a session cookie. Django tests verified independent sessions for the same account.
- [Scale samples](saved_views.json) used 100,000 To Do tasks, three In Progress, two Done and 1,000 employees. The saved Open and High priority filter returned 25 items on page one. Median Chrome navigation after one warm-up and three measured visits was 217 ms for the list and 167 ms for the board, including the default redirect. This measured one saved view on a large task dataset. Many saved views, concurrent traffic, real device usability and hosted CI remain unverified.

Run these commands separately from the repository root with Chrome installed.

```powershell
.\venv\Scripts\python.exe qa/browser/product_audit.py --views --scale
.\venv\Scripts\python.exe qa/browser/product_audit.py --interactions
```
