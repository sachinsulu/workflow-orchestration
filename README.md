# Workflow Orchestration

A Django application for teams to manage employee signup requests, assign work and track tasks on a list or Kanban board. Managers create tasks with an optional due date. A Celery worker scores eligible users, assigns the task and estimates its priority.

## Local setup

Run these commands in **PowerShell from the repository root**. Use the existing Python 3.14 environment in `venv`. The browser loads Bootstrap, HTMX and SortableJS from CDNs.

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

[Settings](myproject/settings.py) enable debug mode only with `DJANGO_ENV=development` and `DEBUG=True`. The default environment is production. In production, set `DJANGO_ENV=production`, provide a separate secret and configure `DJANGO_ALLOWED_HOSTS`. Keep the local `.env` out of deployments. `DATABASE_URL` overrides the default local SQLite file `db.sqlite3`. See [.env.example](.env.example) for the optional Celery broker and result backend override.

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

You can complete steps 1 and 2 with Django alone. Steps 3 and 4 require a working Celery broker and worker. The current views save task changes before sending jobs, so a queue error can occur after the database has already changed.

1. Submit a request at [Signup](http://127.0.0.1:8000/signup/) using a unique alphanumeric employee ID.
2. [Log in](http://127.0.0.1:8000/login/) as the superuser. Follow the first-login password prompt. Open [Pending requests](http://127.0.0.1:8000/pending-requests/) and create a **Member** from the request.
3. [Create a task](http://127.0.0.1:8000/tasks/create/) as the superuser. Wait for the worker to finish and refresh the [task list](http://127.0.0.1:8000/tasks/). On a fresh database with one eligible member, that member should be assigned.
4. Sign in as the member in a private window. Change the initial password, open [Kanban](http://127.0.0.1:8000/kanban/), move the card to In Progress and refresh to confirm the change persisted. Open the task to add a comment.

## Access and assignment

| Account | Can view, comment and update status | Can manage tasks and view users | Can approve signups | Eligible for automatic assignment |
| --- | --- | --- | --- | --- |
| Superuser | All tasks | Yes | Yes | No |
| Manager | All tasks | Yes | No | Yes |
| Member or no group | Assigned tasks | No | No | Yes |
| Legacy Admin only | Assigned tasks | No | No | No |
| Manager and Admin | All tasks | Yes | No | No |

Only active accounts are eligible. Manager permissions apply across multiple groups, while Admin membership always excludes assignment. Approval offers Member and Manager. Existing Admin memberships are preserved. Django admin site access uses separate staff permissions.

## Task completion and assignment

Managers and superusers can choose an eligible assignee on creation or leave **Assign automatically** selected. In Edit, choose a different person to reassign or **Unassigned** to clear the assignment. A delayed automatic job cannot override that change. If no candidate is available, the task stays unassigned. Use Edit once a candidate is available.

Moving a task to Done records one completion time. The entire due date counts as on time in Kathmandu. Tasks without a deadline count as on time. Reopening clears both completion fields. Completing the task again records a new result.

## How assignment works

[Views](workflow/views.py) save the task and enqueue its ID. [Celery tasks](workflow/tasks.py) reload the row and call [workflow services](workflow/services.py). The worker predicts initial priority, scores candidates using time until due, workload and priority, then recalculates priority for the selected user. Open work includes `todo` and `in_progress`. Edits and status changes queue recalculation for the changed task. Workload is a snapshot of the assignee's other open tasks. Unassigned tasks have zero workload.

To refresh all open tasks as dates or other workloads change, run this command from the project root. It runs directly without a broker. No schedule is installed. For daily refreshes, run it after midnight in Kathmandu.

```powershell
.\venv\Scripts\python.exe manage.py refresh_priorities
```

| Symptom | What to check |
| --- | --- |
| Task submission fails while queuing a job | Inspect the task list before retrying. The row may already have been saved. |
| A new task stays unassigned | Check worker output and confirm at least one eligible account exists. A superuser alone is insufficient. |
| Tasks always get Medium priority or the first eligible user | Check startup and worker logs. These are the fallbacks when the corresponding models fail to load. |

The tracked models are ready for local use. **Skip training during setup.** `generate_assignment_data.py` trains on synthetic data and overwrites the assignment model and priority encoder. `train_assignment_model.py` reads `assignment_data.csv` and overwrites the same files with a model requiring an extra `user_enc` feature that [runtime inference](workflow/ml_utils.py) does not supply.

## Tests

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

The [service tests](workflow/tests/test_services.py) and [lifecycle tests](workflow/tests/test_lifecycle.py) cover assignment, scoring, forms, admin and status changes. They run without a broker or worker. Use the manual workflow above to check queue delivery and browser behavior. See [AGENTS.md](AGENTS.md) for change and verification guidelines.
