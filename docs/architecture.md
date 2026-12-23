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

## Verification

Keep regression tests beside the relevant app in [accounts/tests](../accounts/tests/) or [workflow/tests](../workflow/tests/). Follow [AGENTS.md](../AGENTS.md) for the standard checks. Run the [Chrome scripts](../qa/browser/) from PowerShell with Chrome installed and CDN access.

    foreach ($phase in 3,5,6,8,9) {
        .\venv\Scripts\python.exe "qa/browser/phase_$phase.py"
        if ($LASTEXITCODE) { throw "Phase $phase failed" }
    }

[Benchmarks](../qa/benchmarks/) use disposable fixtures. The load test writes to ignored `qa/results/` by default. Keep reviewed evidence in [qa/reports](../qa/reports/).
