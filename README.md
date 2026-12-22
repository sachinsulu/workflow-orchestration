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

Set `SECRET_KEY` in `.env` to a unique value. Generate one locally with the following command.

```powershell
.\venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

[Settings](myproject/settings.py) also read `DEBUG` and `DJANGO_ALLOWED_HOSTS`. Keep debug mode local. Django uses `db.sqlite3` in the project root and ignores `DATABASE_URL`.

### 2. Initialize a fresh database

Git ignores `migrations/`. Generate both apps' migrations **before the first migrate** so Django can resolve the custom user model. For an existing database, check its migration history before generating replacements.

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations accounts workflow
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

Superusers approve signups. Superusers and members of the `Manager` group can manage tasks and see the [manager dashboard](http://127.0.0.1:8000/manager-dashboard/). The `Admin` group does **not** confer superuser privileges. Managers are eligible for assignment. Superusers, inactive users and `Admin` group members are excluded.

**Access limitation:** The list and board filter ordinary users' tasks by assignee. The detail and comment view checks login only. An authenticated user can access another user's task by ID. Address this before relying on task privacy.

## How assignment works

[Views](workflow/views.py) save the task and enqueue its ID. [Celery tasks](workflow/tasks.py) reload the row and call [workflow services](workflow/services.py). The worker predicts initial priority, scores candidates using time until due, workload and priority, then recalculates priority for the selected user. Open work includes `todo` and `in_progress`. Edits and status updates queue priority recalculation.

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

The [service tests](workflow/tests/test_services.py) exercise assignment and workload recalculation directly. They run without a broker or worker. Use the manual workflow above to check queue delivery and browser behavior. See [AGENTS.md](AGENTS.md) for change and verification guidelines.
