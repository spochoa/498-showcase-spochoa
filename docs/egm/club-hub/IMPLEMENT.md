# IMPLEMENT: club-hub

feature: club-hub
design_doc_path: docs/designs/club-hub.md
goldfish_path: docs/egm/club-hub/GOLDFISH.md
goldfish_round_used: 1
human_review_gate: passed
start_date: 2026-11-27
status: in-progress

Build order is the Toolkit probe, accounts foundation, events and tasks, drafts, demo seed, and showcase notes. Attendance, photos, and Playwright are excluded.

## Files touched

| Path | Change | Status |
| --- | --- | --- |
| scripts/check_toolkit.py | Standalone Toolkit verification | done |
| tests/test_check_toolkit.py | HTTP transport and import isolation | done |
| backend/settings.py | Toolkit-only configuration loader | in-progress |

## Drift

## Verification

- Step 1: `.venv/bin/python -m pytest -q tests/test_check_toolkit.py` — 3 passed.
- Live check: `.venv/bin/python -m scripts.check_toolkit` reached `https://api.toolkit.umgpt.umich.edu/v1`. The `GET /models` listing worked, but `POST /responses` with the historical Luna candidate returned HTTP 401 and the listed low-cost fallback failed. A bounded supplemental `POST /chat/completions` check returned 401 for listed `gpt-4o-mini`, `gpt-4.1-mini`, and `gpt-4.1-nano`. Low-cost choices came from https://its.umich.edu/computing/ai/pricing. No generation endpoint/model pair verified. Leave runtime model unset and proceed under the approved fallback. Probe requests used synthetic event text. Browser check is inapplicable to the probe.
