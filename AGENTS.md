# Working on Workflow Orchestration

These instructions apply to the entire repository. See [README.md](README.md) for first-time setup.

## Before editing

- Inspect `git status --short` and the relevant code paths. Preserve existing user changes. Keep the diff focused on the requested behavior.
- State assumptions plainly. Challenge claims that conflict with the code or test results. Report concrete failures and anything you could not verify.
- Always use the existing repository-root `venv` for every Python command, including installs, Django, tests and scripts. Run `.\venv\Scripts\python.exe` directly from the root. Never create another environment or fall back to system Python. If the interpreter is missing or broken, report the blocker.
- Install dependencies with `.\venv\Scripts\python.exe -m pip install -r requirements.txt`. Update `requirements.txt` when direct dependencies change and verify with `.\venv\Scripts\python.exe -m pip check`.
- Keep secrets, local databases, logs and virtual environments out of commits. Use disposable test records. Never reset a developer's database to fix a migration error.

## Where changes belong

- `config/settings.py` owns configuration. Update `.env.example` and the README when changing settings. Confirm the setting actually reads the advertised variable.
- Keep shared layouts and components in `templates/`, feature templates under each app and application styles and scripts in `static/`. See [project structure](docs/architecture.md).
- `accounts/` owns signup approval, authentication, profiles and groups. Reference `settings.AUTH_USER_MODEL` in model relations. Preserve unique employee IDs and check the first-login password flow when changing account creation.
- `workflow/views/` handles requests, permissions and rendering. Keep input validation in forms or explicit status checks. Use server-side authorization for direct URLs as well as UI actions.
- Route task creation, editing and status changes through `workflow.services.save_and_score`. Keep the task and score in the same transaction. Report failure only after rollback and preserve submitted values where possible.
- `workflow/ml/inference.py` loads models and builds prediction inputs. Keep inference and training feature names, order and encoders aligned. Never load untrusted joblib files. Keep training scripts in scripts/ml/ import-safe. Use temporary data and inactive versions in tests. Never overwrite an active bundle.

## Behavior to check

- Use the shared rules in accounts/permissions.py and workflow/permissions.py. Distinguish `is_superuser` from the `Admin` group. Test superusers, managers, assignees and unrelated users when changing permissions. Check the detail and comment endpoints independently of list filtering.
- Assignment considers active non-superusers outside `Admin`, including managers. Choose the lightest open workload and rotate ties by oldest latest task ID. Keep the assignment forecast observational. Exclude undated tasks from model evaluation. Count `todo` and `in_progress` as open. Recalculation excludes the current task. Preserve manual assignments on repeated scoring. Keep refresh_priorities consistent with request-time scoring. Test no candidates, missing due dates, overdue tasks and model fallbacks when modifying scoring.
- Trace status changes through `update_task_status`, `update_task_status_htmx` and `edit_task`. Keep the shared completion rules in Task.save consistent with Django admin. Check `completed_at` and `was_on_time` on completion and reopening, including the local end-of-day boundary in `Asia/Kathmandu`.
- Keep the task list's `task_row_partial.html` and Kanban's `kanban_task_card_partial.html` responses compatible with their callers. Check normal form submissions, HTMX and Kanban drag-and-drop when changing these paths. Preserve CSRF protection.
- Send the original expected_revision for task edits and status updates. Protect changes through the service revision check. Reopen a completed task to change its deadline. Keep demo accounts, assignees and reports separate. Use model saves for deactivation so task cleanup runs.
- Include a fresh submission_key UUID on task creation and reuse it only for retries. Retain retired UUIDs after task deletion. Exercise the lock and lost-response checks in qa/browser/phase_8.py. Preserve the distinction between a confirmed rollback and an unknown save result.
- Use accounts/workspaces.py for the workspace scope. Use the workspace_link template tag and workspace_url for task navigation and redirects. Restrict /demo/ and the read-only /workspaces/ summary to real superusers. Keep assignments, comments and evaluation scoped to the task. Run the Phase 10 browser script with --workspaces as well as its standard mode when changing the switcher.
- Track reviewed migrations alongside model changes. Verify fresh installs and upgrades on disposable databases. Never regenerate committed migration history for local setup.

## Verification

Run from the root in PowerShell after setup. Keep local HTTP tests in development mode. For browser or scoring changes, run the applicable Chrome checks in `qa/browser/` (phases 3, 5, 6, 8, 9 and 10) with the existing root interpreter. These use temporary databases. The hosted CI checkout is disposable and has its own single root venv.

For release changes, verify manage.py check_release with isolated production settings and a generated test key. Confirm static collection and fresh migrations on disposable paths. Keep production secrets and developer data out of CI. Report the hosted run separately from local checks.

```powershell
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe -m pytest -q
git diff --check
git status --short
```

Add regression tests for changed behavior. Use `pytest.mark.django_db` for database tests. Test persisted assignment and priority before returning success. Simulate a scoring failure and verify rollback and retry. For changes to scoring performance, use the isolated benchmark in qa/benchmarks/scoring.py and record dataset sizes and timings.

Summarize what changed, the actual checks and their results, and any remaining risk. Do not claim a model was used solely because a test returned a valid priority or assignee. Both have fallbacks.
