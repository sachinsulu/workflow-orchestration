# Phase 10.1 workspace verification

## Access and data boundaries

A real superuser can switch between Real and Demo. All is a separate read-only summary. It exposes counts only. Non-superusers keep their existing workspace access. The nine new [Django regression cases](../../../workflow/tests/test_workspaces.py) cover anonymous access, role restrictions, direct URLs, CSRF, independent tabs, persisted assignment and priority, the read-only summary, demo comments and status updates.

## Local verification

- All 114 pytest tests passed. Dependency and Django checks passed with no migration drift. Fresh migrations and 21 collected project files were verified on disposable paths. Both model bundles loaded. The two existing HSTS advisories remain.
- All six existing Chrome scripts passed. The initial concurrent run encountered an OpenBLAS memory allocation error and a Chrome crash. The full rerun ran sequentially with numerical library threads limited to one.
- The [workspace check](../../browser/phase_10.py) used a disposable database with one real superuser, eight demo employees and 420 synthetic tasks. Chrome showed zero real employees and zero real tasks. Demo showed eight people. All showed the same totals as the combined datasets.
- At 1440, 390 and 320 CSS pixels, Chrome switched with Enter, checked each current selection and verified at least 44 × 44 CSS pixels per segment. The summary fit without horizontal page overflow at 200% root font size. The switcher uses opaque surfaces and no motion.
- A second tab opened the real task list while a demo creation form was open. The new task and subsequent inline status change remained in Demo. Real remained empty.

## Design checks

The segmented navigation, active outline, scope text and empty-state guidance are project design choices informed by the supplied Apple Design skill. Its companion reference pages were unavailable. No Apple page text was independently verified.

Computed sRGB contrast for normal text exceeds the 4.5 to 1 threshold from the supplied skill. Selected text (#4938BB on white) measures 8.18 to 1, unselected text (#3F4960 on #E6E8F0) 7.36 to 1 and the scope label (#465069 on #F6F7FB) 7.51 to 1. The selection outline against the segmented background measures 6.69 to 1.

## Repeat

Run the [standard checks](../../../AGENTS.md#verification) and [Chrome suite](../../../docs/architecture.md#verification) from the repository root in PowerShell. For workspace screenshots in the ignored qa/results folder, run the following.

    .\venv\Scripts\python.exe qa/browser/phase_10.py --workspaces --screenshots

These checks use headless Chrome and disposable fixtures. Physical devices, assistive technology and hosted CI require separate verification.
