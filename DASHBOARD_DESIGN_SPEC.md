# Monitoring Service: Dashboard Design Specification

Status: **proposal, waiting for approval** (2026-11-30). Build step M6 of
`API_DESIGN_SPEC.md`. Decisions DS1-DS8 are recorded before any dashboard code is
written. Basis of thesis Chapter 10 (screenshots, worked example) and Appendix D.

## 1. Purpose

One screen on which an analyst sees, at a glance, whether the monitored detector is
healthy, and if not, why. It shows what the API already computes; it computes nothing
itself.

## 2. Decisions (to approve)

| # | Decision | Reason |
|---|---|---|
| DS1 | **Served by the same service** at `http://127.0.0.1:8000/dashboard`: one process, one command to start, no extra server. | Simple to run and to explain; no cross-origin set-up. |
| DS2 | **Read-only.** The dashboard uses only the `GET` endpoints (`/detectors`, `/config`, `/status`, `/cohorts`, `/alarms`). It never sends data and never needs the API key. | The key stays out of the browser; the dashboard cannot change the monitor. |
| DS3 | **No frameworks, no build step, no internet:** one HTML file, one JavaScript file and one CSS file in `src/nadmon_service/dashboard/`. The chart is drawn as SVG by a few dozen lines of our own JavaScript (no chart library, no CDN). | Works on an isolated security network, adds no dependency to pin, and every line can be read and explained. |
| DS4 | **Content, top to bottom:** (1) detector selector and status badge (healthy / alarm / insufficient evidence); (2) four numbers: last calibrated F1, reference, threshold, observed labelling rates; (3) labelling warnings from the service (S6), if any; (4) chart of calibrated F1 per judged cohort over the window number, with the threshold line, degraded cohorts in red, insufficient-evidence cohorts as grey gaps (never drawn as healthy), and alarm markers; (5) alarms list, newest first, each with its one-line explanation and the attack-category table (S7); (6) cohort table (folded by default). | Follows the operator guidance of thesis Table 9.1: show silence as silence, explain every alarm, check the attack mix first. |
| DS5 | **Refresh every 10 seconds** (and a refresh button); the page shows when it was last updated and says so plainly if the service cannot be reached. | Near-live without load on the service. |
| DS6 | **Light and dark mode** from the browser setting; colours carry meaning only together with a label or icon (healthy, degraded, alarm are also written), so the page stays readable for colour-blind users and in print. | Accessibility. |
| DS7 | **Demo database for the thesis:** `scripts/demo_dashboard.py` fills `service_data/demo.db` by replaying the February test stream (M5) under two detectors: `feb_rf_random_20` (20% random labels, delay 5) and `feb_rf_alert_first` (alert-first labels, weighted). Starting the service on it shows a real alarm with its explanation and a real labelling setting, for the screenshots and the worked example of Chapter 10. | Real data, the thesis's own event (windows 43-57), reproducible. |
| DS8 | **Tests:** the dashboard files are served (TestClient); the JavaScript's data handling (turning `/cohorts` into chart points and gaps) is a small pure function tested with Node's built-in test runner if Node is available, otherwise checked by hand; final check by looking at screenshots of the demo database in light and dark mode. | The display logic that could mislead (gaps, thresholds) is tested; the rest is checked visually. |

## 3. Layout

```
┌────────────────────────────────────────────────────────────────────────┐
│ Detector [feb_rf_alert_first ▾]                 ● Alarm since window 51 │
├──────────────┬──────────────┬──────────────┬──────────────────────────┤
│ Last cal. F1 │ Reference    │ Threshold    │ Labelling (observed)      │
│ 0.861        │ 0.973        │ 0.923        │ alerts 90%, audit 10.1%   │
├──────────────┴──────────────┴──────────────┴──────────────────────────┤
│ ⚠ Labelling warnings (if any), with the service's message              │
├────────────────────────────────────────────────────────────────────────┤
│ Calibrated F1 per cohort                                                │
│ 0.97 ─●──●──●──●──●──●──●─           ●──●──●─      reference           │
│ 0.92 ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄    threshold           │
│                          ●  ●▲  ●                  ● degraded ▲ alarm   │
│        ░░░ (grey: insufficient evidence)                                │
│ window 1 ………………………………………………………………………………………… 87                              │
├────────────────────────────────────────────────────────────────────────┤
│ Alarms                                                                  │
│ Window 51 · cohorts 45-46 · missed attacks                              │
│   "Missed attacks: recall 0.81 (validation 0.97) … Most missed attacks │
│    are Fuzzers: 28% of attacks (validation 7%), recall 0.42 (0.58)."    │
│   Category | share | validation | recall | validation                   │
├────────────────────────────────────────────────────────────────────────┤
│ ▸ All cohorts (table)                                                   │
└────────────────────────────────────────────────────────────────────────┘
```

## 4. Build plan (on branch `service-dev`)

| Step | What |
|---|---|
| M6.1 | Static files served at `/dashboard`; page skeleton with detector selector, status and numbers |
| M6.2 | SVG chart with threshold, degraded points, grey gaps and alarm markers |
| M6.3 | Alarms with explanations and category tables; labelling warnings; cohort table |
| M6.4 | `scripts/demo_dashboard.py` (DS7); screenshots in light and dark mode |

Then Chapter 10 and Appendix D are written from the finished product, and `service-dev`
is merged into `main` as version v1.0.0.

## 5. Out of scope (version 1)

Changing settings from the dashboard; user accounts; several detectors on one chart;
exporting reports; notifications.
