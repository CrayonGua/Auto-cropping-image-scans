# Team Collaboration Work Log

Project 17 — Auto Cropping of Image Scans.

This log records how the group split the work, how we reviewed each other's code, and what was decided in each sync. It is kept in the repository so that the contribution of every member is traceable alongside the commit history.

## Team

| Member | GitHub | Main responsibility |
| --- | --- | --- |
| Ethan | `Ethan-1207` | Export pipeline (`app/exporter.py`), evaluation tooling (`tools/`), documentation and release checks |
| Fang | `fyy-11` | Backend API (`app/main.py`, `app/config.py`, `app/storage.py`), frontend interaction, English localisation branch |
| Gua | `CrayonGua` | Detection algorithm (`app/detector.py`), manual-correction canvas, version 2.1 iteration branch |

## Working agreements

- One branch per member for feature work (`HYX`, `english`, `version_2.1`), merged into `main` after review.
- Every algorithm change must be re-checked with `tools/eval.py` (IoU) and `tools/smoke_test.py` (HTTP pipeline).
- Detection thresholds are changed in `config.json` only, never hard-coded in modules.
- Frontend and backend stay decoupled through the four `/api/*` endpoints described in the README, so either side can be reworked independently.
- Weekly sync every Thursday: demo of the current build, issue triage, next-week task assignment.

## Timeline

| Date | Work item | Owner | Outcome |
| --- | --- | --- | --- |
| 2026-11-02 | Repository bootstrap, initial scaffold | Gua | `main` initialised, folder layout agreed |
| 2026-11-06 | FastAPI skeleton, upload/detect/crop/export routes, frontend shell | Fang | End-to-end click-through working locally |
| 2026-11-09 | Algorithm v2.1: background-difference + Canny + gradient fallback, candidate de-duplication | Gua | Detection stable on all six synthetic samples |
| 2026-11-09 | Full English translation of UI text, comments and docs (branch `english`) | Fang | English branch ready for review, not yet merged |
| 2026-11-12 | README rewritten in English, terminology aligned with the UI | Ethan | README is now the single English reference for the report |
| 2026-11-14 | This work log added; role split and review rules written down | Ethan | Contribution of each member is documented |
| 2026-11-18 | Step-by-step comments added to the detection module | Ethan | Detector readable without prior OpenCV context |
| 2026-11-21 | Module docstrings for export, persistence and configuration | Fang | Export behaviour documented next to the code |
| 2026-11-24 | Frontend structure comments added to `app/static/app.js` | Gua | Canvas/drag/export flow explained inline |
| 2026-11-27 | API route and validation comments added | Ethan | Request contract clarified for future maintainers |

## Review notes

- 2026-11-09 — Gua reviewed the upload size guard in `app/main.py`: the chunked read aborts as soon as the limit is exceeded, so oversized files never reach disk.
- 2026-11-19 — Fang reviewed the detection de-duplication rule. `bbox_iou > 0.6` was kept because strategy A and B often return the same card with slightly different corners.
- 2026-11-23 — Ethan reviewed the export naming logic: invalid filesystem characters are replaced, duplicate stems get a `_2`, `_3` suffix, and sidecar JSON keeps the original quad for traceability.
- 2026-11-29 — Gua re-ran `tools/eval.py` after the comment-only pass to confirm no behavioural change: average IoU 0.9879, smoke test 11/11 PASS.
- 2026-12-01 — Fang checked watermark and filename-template combinations on both JPG and PNG output; no regressions found.
- 2026-12-03 — Final handover check: README, work log and code comments are consistent; `config.json` remains the only place for tunable parameters.

## Open items

- Merge the `english` branch into `main` once the report is finalised.
- Replace synthetic evaluation with a small real annotated set before submission.
- Prepare the demo script for the final presentation (upload → detect → manual fix → export).
