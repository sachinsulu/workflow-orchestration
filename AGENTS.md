# Working on Workflow Orchestration

These instructions apply to the entire repository. See [README.md](README.md) for first-time setup.

## Before editing

- Inspect `git status --short` and the relevant code paths. Preserve existing user changes. Keep the diff focused on the requested behavior.
- State assumptions plainly. Challenge claims that conflict with the code or test results. Report concrete failures and anything you could not verify.
- Always use the existing repository-root `venv` for every Python command, including installs, Django, tests, Celery and scripts. Run `.\venv\Scripts\python.exe` directly from the root. Never create another environment or fall back to system Python. If the interpreter is missing or broken, report the blocker.
- Install dependencies with `.\venv\Scripts\python.exe -m pip install -r requirements.txt`. Update `requirements.txt` when direct dependencies change and verify with `.\venv\Scripts\python.exe -m pip check`.
- Keep secrets, local databases, logs and virtual environments out of commits. Use disposable test records. Never reset a developer's database to fix a migration error.

## Where changes belong

- `myproject/settings.py` owns configuration. Update `.env.example` and the README when changing settings. Confirm the setting actually reads the advertised variable.
- `accounts/` owns signup approval, authentication, profiles and groups. Reference `settings.AUTH_USER_MODEL` in model relations. Preserve unique employee IDs and check the first-login password flow when changing account creation.
- `workflow/views.py` handles requests, permissions and rendering. Keep input validation in forms or explicit status checks. Use server-side authorization for direct URLs as well as UI actions.
- `workflow/tasks.py` contains Celery entry points. Pass task IDs, fetch rows in the worker and keep business rules in `workflow/services.py`. If a write is inside a transaction, enqueue after commit. A rendered response can precede worker completion.
- `workflow/ml_utils.py` loads models and builds prediction inputs. Keep inference and training feature names, order and encoders aligned. Never load untrusted joblib files. Both root training scripts overwrite tracked artifacts on execution or import. Avoid running them during setup or routine tests.

## Behavior to check

- Use the shared rules in accounts/permissions.py and workflow/permissions.py. Distinguish `is_superuser` from the `Admin` group. Test superusers, managers, assignees and unrelated users when changing permissions. Check the detail and comment endpoints independently of list filtering.
- Assignment considers active non-superusers outside `Admin`, including managers. Count `todo` and `in_progress` as open. Recalculation excludes the current task. Preserve manual assignment decisions when a delayed job arrives. Keep refresh_priorities consistent with worker scoring. Test no candidates, missing due dates, overdue tasks and model fallbacks when modifying scoring.
- Trace status changes through `update_task_status`, `update_task_status_htmx` and `edit_task`. Keep the shared completion rules in Task.save consistent with Django admin. Check `completed_at` and `was_on_time` on completion and reopening, including the local end-of-day boundary in `Asia/Kathmandu`.
- Keep the task list's `task_row_partial.html` and Kanban's `kanban_task_card_partial.html` responses compatible with their callers. Check normal form submissions, HTMX and Kanban drag-and-drop when changing these paths. Preserve CSRF protection.
- Track reviewed migrations alongside model changes. Verify fresh installs and upgrades on disposable databases. Never regenerate committed migration history for local setup.

## Verification

Run from the root in PowerShell after setup.

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe -m pytest -q
git diff --check
git status --short
```

Add regression tests for changed behavior. Use `pytest.mark.django_db` for database tests. Mock `.delay` in view tests and assert the queued ID. For worker changes, also run the README smoke test with Redis and Celery. Service tests alone cannot verify queue delivery or browser behavior.

Summarize what changed, the actual checks and their results, and any remaining risk. Do not claim a model was used solely because a test returned a valid priority or assignee. Both have fallbacks.
