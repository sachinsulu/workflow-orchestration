# Phase 7 release notes

The release candidate uses synchronous task scoring. No worker integration is required. Check the [hosted runs](https://github.com/sachinsulu/workflow-orchestration/actions/workflows/ci.yml) for the exact commit before merging.

## Local verification on 23 December 2026

- Python 3.14 in the existing root venv passed pip check and all 74 pytest cases. Django checks, migration drift detection, migration of a fresh SQLite database and the unapplied migration check passed.
- Production settings with a temporary key and test hostname passed check_release. Both model bundles loaded and 127 static files were collected into a disposable directory. The HTTPS redirect, HSTS response, secure cookies, host restrictions and logging configuration have regression coverage.
- The scoring failure test verifies a logged exception, a safe user message, rollback and a successful retry. Log delivery to an external alert service remains a deployment responsibility.
- All three headless Chrome scripts passed. The simulated exception in Phase 3 is intentional. Phase 5 covers history, drag and inline updates. Phase 6 covers role controls, mobile width, session expiry, pagination and delayed or failed moves. The local test server returned favicon 404s.

Run from the repository root in development mode with Google Chrome installed.

    .\venv\Scripts\python.exe qa/phase-3/browser_check.py
    .\venv\Scripts\python.exe qa/phase-5/browser_check.py
    .\venv\Scripts\python.exe qa/phase-6/browser_check.py

## Remaining release decisions

- Review the [deployment and recovery procedure](../../README.md#release-checks-and-recovery) against the actual host. TLS termination, static serving, database restore, external alerting and production traffic have not been tested. The check prints Django W005 and W021 because HSTS on all subdomains and browser preload require an explicit domain policy.
- Browser checks depend on CDN delivery and installed Chrome. They do not cover physical touch devices or every browser.
- The assignment comparison still needs real outcomes. Synthetic records cannot establish model accuracy on actual users. The original priority training pipeline remains unavailable.
- Sequential measurements do not settle concurrency. Measure latency, errors and database contention at 50 and 100 concurrent users before deciding whether to bring back background processing.
