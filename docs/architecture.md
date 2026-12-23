# Project structure

Run commands from the repository root with the existing `venv`. See the [README](../README.md) for setup.

## Upgrading from Phase 9

Update any external Django settings references to `config.settings`. Point WSGI servers to `config.wsgi:application` or ASGI servers to `config.asgi:application`. Restart the server. For deployments, run `collectstatic` and serve the collected files at `/static/`. Phase 9.5 requires no new migrations or model training.

## Where changes belong

| Location | Responsibility |
| --- | --- |
| [config](../config/) | Django settings, root URLs, server entry points and shared write recovery |
| [accounts](../accounts/) | Authentication, approvals, user profiles and role rules |
| [workflow/views](../workflow/views/) | Task forms, lists, board updates and dashboard requests |
| [workflow/services](../workflow/services/) | Transactional task writes, conflict detection, assignment and scoring |
| [workflow/ml](../workflow/ml/) | Bundle validation, inference and evaluation |
| [ml_models](../ml_models/) | Versioned runtime bundles |
| [scripts/ml](../scripts/ml/) and [data/synthetic](../data/synthetic/) | Offline experiments and synthetic input |
| [templates](../templates/) | Shared layouts, components and the 403 page |
| [accounts templates](../accounts/templates/accounts/) and [workflow templates](../workflow/templates/workflow/) | Feature pages and HTMX fragments |
| [static](../static/) | Shared and page-specific CSS and JavaScript |

## Task writes

Views check permissions and validate input. The task service saves the change and calls the scoring service within the same transaction. Scoring uses the inference module and persists the result before the caller reports success. The task model owns completion timestamps. The list and Kanban views share ordering rules and return different [fragments](../workflow/templates/workflow/partials/) for inline updates.

## Workspace selection

[Workspace helpers](../accounts/workspaces.py) resolve the Django route namespace and enforce the real-superuser restriction. The default routes use the signed-in account's own dataset. The [demo routes](../config/urls.py) reuse workflow views under the demo namespace. Task querysets, creation, directories and analytics resolve scope on the server. The selected scope is never stored on the account or in a shared session variable. The [combined summary](../workflow/views/workspaces.py) aggregates counts only and accepts GET and HEAD. Account settings and signup approval retain their original routes.

## Notifications

The authenticated and sign-in layouts share [notification markup](../templates/components/alerts.html) and a [browser controller](../static/js/components/notifications.js). Standard redirects use Django messages. For HTMX and board requests, the [status response](../workflow/views/feedback.py) identifies the saved task and its display status after the service returns. An unchanged status has a separate response header. The client carries feedback across a single reload using the current tab's history entry and consumes it immediately. Keep rollback, conflict and unconfirmed outcomes distinct.

## Local frontend assets

The [vendor directory](../static/vendor/) contains versioned npm assets with their licenses. Bootstrap 5.3.8 provides CSS, HTMX 1.9.12 handles inline updates, SortableJS 1.15.6 supports dragging, Inter 5.2.5 supplies the Latin variable font and Lucide Static 0.468.0 supplies the SVG sprite. Charts use SVG and native progress elements. No browser request to a CDN is needed.

When upgrading, verify the npm archive against its published integrity value, update versioned asset paths and retain the licenses. Run the browser checks before deploying the collected static files.

## Verification

Keep regression tests beside the relevant app in [accounts/tests](../accounts/tests/) or [workflow/tests](../workflow/tests/). Follow [AGENTS.md](../AGENTS.md) for the standard checks. Run the [Chrome scripts](../qa/browser/) from PowerShell with Chrome installed.

    foreach ($phase in 3,5,6,8,9,10) {
        .\venv\Scripts\python.exe "qa/browser/phase_$phase.py"
        if ($LASTEXITCODE) { throw "Phase $phase failed" }
    }

Check the superuser switcher separately using a fresh synthetic history. Add --screenshots to save previews under qa/results/.

    .\venv\Scripts\python.exe qa/browser/phase_10.py --workspaces

[Benchmarks](../qa/benchmarks/) use disposable fixtures. The load test writes to ignored `qa/results/` by default. Keep reviewed evidence in [qa/reports](../qa/reports/).
