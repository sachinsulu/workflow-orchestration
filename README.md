# Workflow Orchestration

A Django application for teams to manage employee signup requests, assign work and track tasks on a list or Kanban board. Managers create tasks with an optional due date. Django balances open work, assigns the task and calculates priority before confirming the save.

See the [project structure](docs/architecture.md) for code locations, request flow and instructions for upgrading an existing checkout.

## Appearance

Choose **System**, **Light** or **Dark** on the sign-in page or in the navigation menu. System follows the device setting. The browser remembers the choice for this site across sign-ins when local storage is available.

## Local setup

Run these commands in **PowerShell from the repository root**. Use the existing Python 3.14 environment in `venv`. Frontend assets are served locally. Use development settings with DEBUG=True for Django's local static file server.

### 1. Install dependencies

Install the application, machine learning and test dependencies from [requirements.txt](requirements.txt). The scikit-learn version matches the saved runtime models. Start from a trusted checkout because Django loads joblib files during startup.

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Set `SECRET_KEY` in `.env` to a unique value. Django refuses to start with an empty key or the old placeholder. Generate a value locally with this command.

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(64))"
```

[Settings](config/settings.py) enable debug mode only with `DJANGO_ENV=development` and `DEBUG=True`. The default environment is production. In production, set `DJANGO_ENV=production`, provide a separate secret and configure `DJANGO_ALLOWED_HOSTS`. Keep the local `.env` out of deployments. `DATABASE_URL` overrides the default local SQLite file `db.sqlite3`.

### 2. Initialize a fresh database

Both apps ship initial migrations. Run them directly. For a database created before these were tracked, back it up and compare its migration history and schema with the committed files before upgrading. Stop on a mismatch.

The superuser prompt requires a unique employee ID and name. First login requires a new password. Subsequent password changes require the current password.

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py createsuperuser
```

### 3. Start Django

```powershell
.\venv\Scripts\python.exe manage.py runserver
```

Open [the local site](http://127.0.0.1:8000/). Press Ctrl+C to stop the server.

## Try the workflow

Only the Django server and its configured database are needed for this workflow.

1. Submit a request at [Signup](http://127.0.0.1:8000/signup/) using a unique alphanumeric employee ID.
2. [Log in](http://127.0.0.1:8000/login/) as the superuser. Follow the first-login password prompt. Open [Pending requests](http://127.0.0.1:8000/pending-requests/) and create a **Member** from the request.
3. Sign in as the member in a private window and change the temporary password to become eligible for assignment.
4. [Create a task](http://127.0.0.1:8000/tasks/create/) as the superuser. Check the [task list](http://127.0.0.1:8000/tasks/) after the redirect. On a fresh database with one eligible member, that member should be assigned.
5. In the member window, open [Kanban](http://127.0.0.1:8000/kanban/), move the card to In Progress and refresh to confirm the change persisted. Open the task to add a comment.

## Access and assignment

| Account | Can view, comment and update status | Can manage tasks and view users | Can approve signups | Eligible for automatic assignment |
| --- | --- | --- | --- | --- |
| Superuser | All tasks | Yes | Yes | No |
| Manager | All tasks | Yes | No | Yes |
| Member or no group | Assigned tasks | No | No | Yes |
| Legacy Admin only | Assigned tasks | No | No | No |
| Manager and Admin | All tasks | Yes | No | No |

The table applies within the signed-in account's workspace. Normal and demo accounts see separate task lists, dashboards and directories. A real superuser can switch workspaces without signing in as a demo employee. Signed-in users without the required role receive an access denied page.

Real employees must be active and complete the first password change before receiving work. Non-login Demo identities with unusable passwords can receive synthetic work without changing their login flags. Manager permissions apply across multiple groups, while Admin membership always excludes assignment. Approval offers Member and Manager. Existing Admin memberships are preserved. Django admin site access uses separate staff permissions.

## Superuser workspace switcher

Use the selector above the page title on Home, People, task pages or dashboards. Real is the default for non-demo superusers.

| Selection | What you can do |
| --- | --- |
| [Real](http://127.0.0.1:8000/users/) | Manage real tasks and review signup requests. People excludes superusers, so a new installation can show zero employees. |
| [Demo](http://127.0.0.1:8000/demo/users/) | View synthetic employees and manage demo work. Task changes persist in the demo dataset. Comments by a real superuser display as **Workspace administrator**. |
| [All](http://127.0.0.1:8000/workspaces/) | Compare read-only people and task totals. The combined count includes synthetic data. |

The URL selects the workspace for each tab. Switching from People, the board, the list or a dashboard opens the corresponding page. From a task detail or edit page the other workspace opens its task list. Save edits before leaving a form. Profile and password links always open your own account. Signup approvals and Django admin are outside the switcher.

## Workspace and board

Home and Overview show team tasks for managers and superusers. Members see their own assignments. Analytics includes team status, priority and employee totals. The People page lists non-superusers in the current workspace. Only superusers can review account requests.

The board loads 25 cards per column. Each count covers the entire visible column. Page through one column while keeping your place in the others. Open tasks are ordered by priority, then due date with missing deadlines last. The status sort follows To Do, In Progress and Done. Unavailable owner filters show an empty list until cleared. Completed tasks show the latest completions first. On narrow screens, use the column links to jump between lists. Comments, people and requests also show up to 25 entries per page.

Drag a card, use a move button or open its title and choose **Update status**. While saving, the board marks the card as pending and keeps the last confirmed position. After a successful move the app reads the current workspace URL and replaces the board content in place. This updates priority order, lane pages and counts without navigating away. If a move cannot be confirmed, refresh before retrying to check whether the server saved it. See the [Phase 6 browser checks](qa/reports/phase-6/test_report.md).

Successful board moves and inline changes show the confirmed status in the current page. Success notifications close after four seconds unless you hover over them, focus them or leave the tab. Use the close button to dismiss other messages. An unconfirmed save means the server may have already applied the change. Reload and check the current status before trying again.

See the [Phase 5 report](qa/reports/phase-5/test_report.md) for the query budgets, performance measurements and browser checks.

## Task completion and assignment

New tasks start in **To Do**, including tasks created through Django admin. Managers and superusers can select an eligible owner or leave **Assign automatically** selected. If no candidate is available, open the task later and choose **Retry automatic assignment**. To remove an owner, return the task to To Do and choose **Unassigned** in Edit. Reassignment and automatic retries respect workspace and first-login eligibility.

The assignee, a manager or a superuser can move assigned work from **To Do** to **In Progress**, then to **Done**. In Progress work can return to To Do. Save deadline or owner changes separately before completing a task. Only a manager or superuser can reopen a completed task, always to To Do. Save the reopening before changing its title, description, owner or deadline. Comments stay available on completed work.

**Task history** shows ten events at a time. It records assignment, reassignment, release, starts, returns to To Do, deadline changes, completion and reopening. Ownership events include the cause and the previous and new usernames where available. Automatic assignment records the final owner after scoring. Account cleanup appears as System. Migration 0011 adds this tracking for new changes. Existing tasks keep their recorded events without invented handoffs.

The original deadline stays fixed. Analytics counts each currently completed task once and compares its latest completion with the original deadline and the deadline in effect at completion. Each rate excludes unknown or missing dates. The full deadline day counts in Kathmandu. Reopening clears the current outcome and keeps prior completion events.

Migration `0008_lifecycle_history` preserves the current deadlines and recorded completion timestamps of existing tasks. Earlier owners, original deadlines and prior changes cannot be inferred. They remain unknown. New completions retain an owner username snapshot after account deletion. Deleting a task also deletes its history and comments.

### Concurrent edits and employee departures

Task edits, status changes, assignment retries and deletion send the original hidden `expected_revision`. Custom clients must return this value. After a conflict, review the current record. For individual task deletion, open the confirmation page first. The list and Django admin show status and the number of comments and history entries that will be permanently removed. Submit the original `review_token` and `expected_revision` with `post=yes` and the CSRF token. A changed task or discussion requires a fresh review. Comment changes invalidate deletion confirmations independently of ordinary task edits. Each comment form supplies its own `submission_key`. Reuse it only for retries of the same comment by the same author on the same task. A stale edit preserves the submitted values and asks you to review the current task before reapplying changes. A repeated completion keeps the original timestamp. Inline status saves refresh the current results in place and return focus to the task or a nearby row. Queue search, owner, sort and paging are reflected in the URL for sharing and browser history.

Deactivate employees through Django admin. Their open tasks return to unassigned To Do and are rescored. Completed tasks retain the historical owner until reopening or account deletion. On deletion, remaining tasks become unassigned and comments show Former employee. These updates are synchronous. Avoid bulk updates that skip model save hooks.

## How assignment works

[Views](workflow/views/) and Django admin use [save_and_score](workflow/services/tasks.py) to save the task and score it in one database transaction. Automatic assignment chooses the eligible user with the fewest open tasks. Ties go first to users without tasks, then to the person whose newest assigned task has the lowest ID. A final tie uses user ID. This rotates ties for sequential new tasks, even when earlier tasks close immediately. Counts ignore effort, skill and availability outside the app.

The assignment model estimates on-time completion for comparison only. Its inputs cannot distinguish people with equal workloads. The priority model still sets priority for dated tasks. An undated task receives Medium and contributes no forecast or completion evidence. A priority prediction exception rolls back the write. An optional assignment prediction failure leaves workload balancing available.

Open work includes `todo` and `in_progress`. Edits and status changes recalculate the changed task immediately. Workload counts the assignee's other open tasks. When a save or deletion changes an owner's open count, the same transaction updates affected open tasks and their priorities. The work grows with the owner's queue size. Unassigned tasks have zero workload.

To refresh all open tasks as dates or other workloads change, run this command from the project root. No schedule is installed. For daily refreshes, run it after midnight in Kathmandu.

```powershell
.\venv\Scripts\python.exe manage.py refresh_priorities
```

| Symptom | What to check |
| --- | --- |
| Task changes were not saved | Check the application logs for scoring errors. Retry after correcting the cause. |
| A new task stays unassigned | Confirm at least one eligible account exists. A superuser alone is insufficient. |
| Dated tasks always get Medium priority | Check the manager dashboard and application logs. A missing priority model triggers this fallback. |
| Assignment predictions unavailable | Review the versioned bundle and restart after correcting it. The dashboard shows the serving process's latest model health. |

## Synthetic history for local QA

Use an empty development SQLite database after migrating. The following command creates 420 fictional tasks across 26 weeks, eight users, review comments and simulated outcomes. It runs once and leaves existing work intact. Only an existing superuser is permitted before seeding.

```powershell
.\venv\Scripts\python.exe manage.py seed_demo_history
.\venv\Scripts\python.exe manage.py assignment_report --demo
```

The seed creates no usable passwords. Real superusers can open [Demo analytics](http://127.0.0.1:8000/demo/manager-dashboard/) directly. To test the demo manager account itself, set a password with `.\venv\Scripts\python.exe manage.py changepassword demo.manager` to inspect [the manager dashboard](http://127.0.0.1:8000/manager-dashboard/). First login requires choosing a different password. The dashboard includes demo tasks and labels their completion counts. Detail pages show creation and completion timestamps in Kathmandu time.

The default assignment report excludes demo tasks and demo assignees. Demo accounts create and receive synthetic work only. The upgrade identifies the original eight seeded accounts by their username and employee ID pairs. Review renamed seed accounts before relying on reports. Keep demonstrations in a separate development database. The generated workload, deadlines, delays and completion times are synthetic. Never present them as evidence of team performance.

## Measuring assignment quality

Run `.\venv\Scripts\python.exe manage.py assignment_report` to compare stored forecasts with eligible completed tasks. Open, automatically assigned tasks with deadlines capture the original forecast, workload, days to deadline, initial priority and model version. The rolling workload on the task can change without rewriting the observation. Reassignment or a deadline change discards the observation. Reopened tasks stay out of the comparison until completed again. Existing tasks receive no invented history.

The report compares squared error before and after the old workload penalty. Lower is better. Completed work alone cannot tell us what would have happened under another policy. See the [Phase 4 report](qa/reports/phase-4/test_report.md) for the separate synthetic experiment.

## Training and model versions

**Skip training during setup.** The active assignment and priority bundles are in `ml_models/assignment/v1` and `ml_models/priority/v1`. [Artifact validation](workflow/ml/artifacts.py) checks the input columns, encoders and sample predictions at startup. Use only trusted joblib files. The repository includes no original priority training pipeline.

To experiment with a new assignment model, use an unused CSV filename and version. These commands generate synthetic data and train an inactive version.

```powershell
.\venv\Scripts\python.exe -m scripts.ml.generate_assignment_data .\venv\assignment-experiment.csv --seed 42
.\venv\Scripts\python.exe -m scripts.ml.train_assignment_model .\venv\assignment-experiment.csv --version v2
```

The trainer uses `days_to_due`, `workload`, `priority` and binary `was_on_time`. It ignores user identifiers. It validates the staged bundle before publishing its directory and refuses to replace an existing version. Review results on independent data before changing `ASSIGNMENT_VERSION`, commit the reviewed model and encoder together, and restart Django. To roll back, restore the previous version constant and restart.

## Release checks and recovery

[GitHub Actions](.github/workflows/ci.yml) checks dependencies, fresh migrations, production configuration, static assets, regression tests and six Chrome scripts. Local browser checks require installed Google Chrome. See the [Phase 10.3 test report](qa/reports/phase-10.3/test_report.md) for the baseline checks. Run `.\venv\Scripts\python.exe qa/browser/phase_10.py --ui` for [Phase 10.4 interaction checks](qa/reports/phase-10.4/ui-ux-audit.md). Scoring runs synchronously in Django.

The board shows up to 25 tasks per status at a time. Scroll each desktop column separately. At 800px wide or less, choose a status and use the move buttons. The board and list share task filters. Managers can search for an assignee by name, username or employee ID. Search results show up to 25 people and keep the current selection available. Change your password from Profile. Superusers can use Compare for a read-only workspace summary.

### Saved views

Apply filters on Task list or Board, open **Saved views**, enter a name and select **Save view**. Submit typed searches before saving. A view stores the applied filters and list order. It opens on page one with current results. Relative deadlines such as Due today update each day. The board keeps its own lane ordering.

Choose **Manage** beside a view to rename, delete or set it as the default for both pages. **All tasks** bypasses that default once. Use **Remove default** to stop applying it. Views are private to your account and workspace and follow you across devices. If a manager loses access, owner-specific views are disabled. A deleted owner produces an empty result with an unavailable owner label.

Migration 0010 adds the saved views table. Run `.\venv\Scripts\python.exe qa/browser/product_audit.py --views` to exercise the interface on disposable data. Add `--scale` to repeat the [100,000-task check](qa/reports/phase-11/saved-views.md).

### Browser audit checks

Run the [Phase 10.5 checks](qa/reports/phase-10.5/test_report.md) on disposable SQLite data with Chrome installed. The two scale runs create large temporary datasets.

```powershell
.\venv\Scripts\python.exe qa/browser/product_audit.py --interactions
.\venv\Scripts\python.exe qa/browser/product_audit.py
.\venv\Scripts\python.exe qa/browser/product_audit.py --directory
```

Before deploying, provision a production WSGI server, a persistent database and HTTPS. Set DJANGO_ENV=production, a unique random SECRET_KEY, explicit DJANGO_ALLOWED_HOSTS and the intended DATABASE_URL. Wildcard host lists are rejected. Confirm the WSGI server reports HTTPS correctly behind any proxy or redirects can loop. Production enables secure cookies, HTTPS redirects and a short HSTS lifetime (DJANGO_HSTS_SECONDS defaults to 300). Review the [Django deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/) before increasing it.

From a trusted release checkout with production variables set, run the following after backing up the database and verifying the restore procedure.

    .\venv\Scripts\python.exe manage.py check_release
    .\venv\Scripts\python.exe manage.py migrate --plan
    .\venv\Scripts\python.exe manage.py migrate --noinput
    .\venv\Scripts\python.exe manage.py migrate --check
    .\venv\Scripts\python.exe manage.py collectstatic --noinput

Review the plan before applying it. Serve staticfiles/ at /static/. Restart the application and verify login, task creation and completion over HTTPS. The release check requires both trusted model bundles and treats deployment warnings as failures except the two printed advisories about HSTS for subdomains and preload. Those are separate domain-owner decisions.

### Retrying a task save

Run migrations before using the updated forms and reopen any creation forms left open across the upgrade. Migration 0006 adds a nullable unique submission ID. Each new task form, including Django admin, supplies a fresh hidden submission_key. Custom clients posting task creation must include a UUID and retain it for retries. Edit and status requests do not need the key.

- Signup, profile edits, comments and task deletion also handle SQLite write locks. A confirmed rollback preserves form input or presents a retry button.
- If the page says **Database busy**, the transaction rolled back. Wait briefly and retry the same form. Inline status changes restore the saved value. Kanban enables dragging again after a confirmed rollback.
- If the response was lost, check the task list first. Resubmitting the original creation form with the same key cannot create another copy. Deletions after migration 0007 retain only the submission UUID indefinitely to prevent delayed replays. Keys from earlier deletions cannot be recovered. A replay does not apply changed fields. Use Edit for corrections.
- For a separate task, open a fresh creation form. Titles can repeat. Repeated lock warnings in the logs indicate write contention. See the [Phase 8 measurements](qa/reports/phase-8/test_report.md).

### Recovering a failed assignment

1. Capture the time, operation and task ID if known. Check production stderr or the local django_app.log for "Scoring failed for task". Configure the host to retain logs, restrict access and alert on repeated failures or HTTP 5xx responses. Inline forms may show an error even with HTTP 200.
2. Reload the list before retrying. A scoring exception rolls back the transaction. A logged ID for a new task may have no database row. A lost browser response can also mean the save succeeded. Check the current assignment and status first.
3. Check the manager dashboard for model warnings. Restore a trusted working bundle if necessary, run check_release in the release environment and restart affected processes. Resolve database errors before retrying. Retry a missing creation once or resubmit the failed edit. Confirm the saved owner, priority and status after reload.
4. For a saved unassigned task, confirm eligibility and use Edit to choose a person. Manual clearing and an empty candidate pool can both leave work unassigned. The refresh_priorities command refreshes open scores only. It cannot assign people or recreate rolled-back tasks.

## Tests

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

The [service tests](workflow/tests/test_services.py) and [lifecycle tests](workflow/tests/test_lifecycle.py) cover assignment, scoring, forms, admin and status changes. See the [Phase 3 QA report](qa/reports/phase-3/test_report.md) for rollback tests, browser checks and benchmark commands. See [AGENTS.md](AGENTS.md) for change and verification guidelines.
