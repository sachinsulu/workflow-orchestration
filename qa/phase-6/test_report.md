# Phase 6 browser and usability checks

Verified on 23 December 2026 with the repository venv. Django checks, migration drift checks and pip check passed. Pytest passed 67 tests, including seven new cases covering priority, pagination, special characters, role controls, signup and display names.

## Browser evidence

Both scripts passed in headless Chrome with disposable SQLite databases. Run from the repository root in PowerShell with Chrome, Python Playwright and access to the CDN assets.

    .\venv\Scripts\python.exe qa/phase-6/browser_check.py
    .\venv\Scripts\python.exe qa/phase-5/browser_check.py

| Scenario | Observed result |
| --- | --- |
| Manager at 1440 by 900 | Search for R&D + C# and status sort survived navigation to the final matching row on page two. |
| Delayed drag | Playwright held the first POST. A second drag produced no additional request. The original card and count stayed in place. |
| Simulated HTTP 503 | Refresh recovered the board. A real retry moved the member's task to In Progress and persisted after reload. |
| Member at 360 by 800 | Signup showed both field errors after keyboard input. Signup, Kanban, details and list fit the viewport. The member opened a card, used Update Status and verified To Do after reload. New Task and Delete were absent. |
| Expired login | Removing the session cookie before a drag or inline status change returned the browser to login. The task stayed To Do. |
| Phase 5 regression | History navigation, completing and reopening a paginated card, and inline status edits passed. |

The manager detail link and member action restrictions already existed. Regression tests now cover them. The board reloads after each successful move, adding one GET to keep scoring, ordering and history consistent. The 30-second timeout was not timed directly. A timeout cannot guarantee rollback, so refresh before retrying. The browser runs used desktop Chrome with a narrow viewport for mobile checks. Physical touch devices, other browsers and concurrent sessions editing the same card were not tested. The isolated server returned 404 for favicon requests.
