# Monitoring Service: API Design Specification

Status: **approved by Ali on 2026-11-30** (all recommendations: S1 B only, S4 fixed delay,
S5 declared rates). Decisions S1-S9 below are
recorded before any service code is written, as D1-D23 were for the experiments.
This document is the basis of thesis Chapter 10 and Appendix D.

## 1. Purpose

The research code (`src/nadmon/`) evaluates monitoring offline: a script reads a whole
partition, simulates labels and runs the strategies in one go. The service does the same
job **live**: a detector sends its predictions window by window, analysts send labels as
they arrive, and the service answers at any moment whether the detector is healthy,
degraded, or whether there is not enough evidence to say.

It implements the operator guidance of thesis Section 9.2 (Table 9.1), using the tested
functions of the thesis unchanged.

## 2. How it works (one picture)

```
 detector ──POST /windows──►  ┌───────────────────────────────┐
 (predictions per window)     │  store: per-record prediction  │
                              │  per-window counts             │
 analysts ──POST /labels───►  │  labels with their source      │
 (label + how chosen)         └──────────────┬────────────────┘
                                             │ on every label release
                                             ▼
                              nadmon.labels.pool_cohorts     (cohorts + eligibility, D8/D18)
                              nadmon.labels.ipw_cohorts      (weights, D15)
                              nadmon.strategies.b_monitor    (alarm rule, D9)
                                             │
 dashboard ◄──GET /status, /cohorts, /alarms─┘
```

The service keeps **per-window labelled counts** (tp, fp, fn, tn, split by how each
label was chosen). After every release it recomputes all cohorts from these counts with
the thesis functions. Recomputing is cheap (a few hundred windows per day) and
guarantees that the service gives exactly the result an offline run would give.

## 3. Decisions (to approve)

| # | Decision | Reason |
|---|---|---|
| S1 | **Scope of version 1: Strategy B only** (calibrated F1, cohorts, eligibility, weighting, alarm rule), with three cohort outcomes: healthy, degraded, insufficient evidence (with the reason). Strategy A and C are version 2, as optional input hints. | Thesis result: B is the only reliable monitor (RQ2); A is useful only as a hint (RQ1, RQ3). Building B first gives a working product sooner. |
| S2 | **Reuse, do not rewrite.** The service calls `pool_cohorts`, `ipw_cohorts`, `kish_ess` and `b_monitor` from `nadmon`; it adds no new monitoring logic. New code is only storage, the HTTP layer and the explanation of alarms. | The monitoring logic is tested (147 tests) and evaluated in the thesis. Rewriting it would need re-validation. |
| S3 | **Frozen configuration per detector**, read from a TOML file in the same format as `configs/strategies.toml` (reference attack share, reference calibrated F1, n_min, m_min, max_span, drop, consecutive, rearm, window size, label delay) plus the labelling policy (S5). The service never changes these values; `GET /config` shows them. | Thesis protocol: settings come from validation and are frozen (D1). The operator can see what the monitor assumes. |
| S4 | **Label release by fixed delay.** The labels of window w are released (judged) when window w + d arrives, d from the config, exactly as in the experiments. Labels arriving later are stored and shown, but do not change cohorts already judged. An optional `POST /windows/{w}/release` lets an operator release early. | Same timing as the thesis (D7), so delays in the thesis (Section 6.2) hold for the service. Judged cohorts must not change afterwards, or alarms could appear and disappear. |
| S5 | **Labelling policy and weights.** Each label carries its source: `alert` (from triage of a flagged record) or `audit` (random audit of unflagged traffic). The config declares the policy: `random` (no weights, rule B) or `alert_first` with the declared rates p_alert and p_normal (rule B_ipw_ess: inverse-probability weights, eligibility on the Kish effective sample size, D15, D18). | Thesis Chapter 8: without weights, alert-first labels make a healthy detector look broken; B_ipw_ess never false-alarmed. |
| S6 | **Check the declared rates against the observed ones.** The service knows how many records of each window were flagged and unflagged, and how many of each got a label, so it computes the observed labelling rates and shows them. It warns when the observed audit rate is clearly **above** the declared p_normal (the dangerous direction: over-weighting causes false alarms, Section 8.4.4), and when it is below the minimum audit bound m_min / (n_normal x max_span) (Section 8.2.4). | Turns two thesis findings into automatic checks. |
| S7 | **Explain every alarm.** Each alarm returns the cohort's recall and false-positive rate, which of the two caused the drop, and, when labels carry an attack category, the cohort's attack-category mix against the reference mix from validation. | Thesis Section 6.3 and Table 9.1: on UNSW-NB15 most drops come from the attack mix; it is the first thing to check. |
| S8 | **Technology:** Python 3.11+, FastAPI (HTTP layer and automatic OpenAPI documentation at `/docs`), Pydantic (request validation), SQLite (storage, one file, no server), pytest with FastAPI's TestClient. Installed as an optional extra (`pip install -e .[service]`), so the pinned research environment does not change. Code in `src/nadmon_service/`, separate from the research package. | Simple, standard, runs on one laptop; the research package and its results stay untouched. |
| S9 | **Acceptance test before Chapter 10:** replaying the February test stream through the API with all labels and no delay must give B's alarms at windows 49 and 54, exactly as the offline test run (`results/strategies/test/natural_test.csv`). A replay with alert-first labels and the B_ipw_ess rule must match the offline result for the same label draw. | Proves that the service is the thesis method, not an approximation. |

## 4. API (version 1)

All paths are under `/detectors/{detector_id}`. Requests and responses are JSON.
A simple API key in the header `X-API-Key` protects write requests (S8; real
authentication is out of scope).

| Method and path | Purpose |
|---|---|
| `POST /detectors` | Register a detector with its frozen config (TOML file content or JSON) |
| `GET /detectors/{id}/config` | The frozen settings in use |
| `POST /detectors/{id}/windows` | Send one window of predictions |
| `POST /detectors/{id}/labels` | Send labels (any window, any time) |
| `POST /detectors/{id}/windows/{w}/release` | Optional: release window w's labels early (S4) |
| `GET /detectors/{id}/status` | Current state: alarm on or off, last judged cohort, label coverage, warnings |
| `GET /detectors/{id}/cohorts` | All judged cohorts with value and outcome |
| `GET /detectors/{id}/alarms` | Alarms with their explanation (S7) |
| `GET /health` | Service is running |

### Send a window

```json
POST /detectors/feb_rf/windows
{
  "window": 49,
  "records": [
    {"id": "f-245001", "prediction": 1},
    {"id": "f-245002", "prediction": 0}
  ]
}
```
Reply: `{"window": 49, "records": 5000, "flagged": 312, "released": [44]}`, where
`released` lists the windows whose labels became due (S4: window 49 - delay 5 = 44).

### Send labels

```json
POST /detectors/feb_rf/labels
{
  "labels": [
    {"id": "f-245001", "label": 1, "source": "alert", "category": "Fuzzers"},
    {"id": "f-245377", "label": 0, "source": "audit"}
  ]
}
```
Reply: `{"accepted": 2, "unknown_ids": 0, "late": 0}` (`late` = labels for windows already
judged, stored but not used, S4).

### Status

```json
GET /detectors/feb_rf/status
{
  "in_alarm": true,
  "alarm_since_window": 54,
  "last_cohort": {"first": 48, "last": 49, "value": 0.881, "outcome": "degraded"},
  "reference": 0.9728, "threshold": 0.9228,
  "windows_received": 56, "windows_released": 51,
  "labelling": {"policy": "alert_first", "declared": {"p_alert": 0.9, "p_normal": 0.1},
                "observed": {"p_alert": 0.903, "p_normal": 0.097}},
  "warnings": []
}
```

### Cohorts and alarms

With a label delay of 5, the cohorts of windows 48 and 49 are judged when windows 53 and 54
arrive, so the alarm is raised at window 54 (`raised_at`), about the traffic of windows 48-49.


```json
GET /detectors/feb_rf/cohorts
[
  {"first": 47, "last": 47, "value": 0.953, "outcome": "healthy"},
  {"first": 48, "last": 48, "value": 0.861, "outcome": "degraded"},
  {"first": 23, "last": 27, "value": null, "outcome": "insufficient_evidence",
   "reason": "too few labelled attacks (41 of 68)"}
]

GET /detectors/feb_rf/alarms
[
  {"raised_at": 54, "cohorts": [[48, 48], [49, 49]],
   "recall": 0.81, "fpr": 0.014, "cause": "missed attacks",
   "category_mix": {"Fuzzers": {"cohort": 0.28, "reference": 0.05},
                    "Generic": {"cohort": 0.08, "reference": 0.69}}}
]
```

## 5. Storage (SQLite)

| Table | Content |
|---|---|
| detectors | id, config (TOML text), registered_at |
| windows | detector, window, records, flagged, received_at, released (bool) |
| records | detector, record id, window, prediction |
| labels | detector, record id, label, source, category, received_at, late (bool) |

Per-window counts (tp, fp, fn, tn by source) are computed from `records` and `labels`
at release time and kept in a `window_counts` table, so cohorts never depend on labels
that arrived after release (S4).

## 6. Build plan

| Step | What | Test |
|---|---|---|
| M1 | Core engine without HTTP: a `Monitor` class (add window, add labels, release, cohorts, status) calling the nadmon functions | Same cohorts and alarms as the offline functions on synthetic streams |
| M2 | Storage in SQLite; state survives a restart | Restart test |
| M3 | FastAPI layer, API key, OpenAPI docs | TestClient tests of every endpoint and error case |
| M4 | Alarm explanation and rate checks (S6, S7) | Unit tests with known mixes |
| M5 | Replay script: February test stream through the API (Ali runs it locally) | Acceptance test S9 |
| M6 | Dashboard (separate design, after M5) | Visual check, then Chapter 10 and Appendix D |

Each step is a separate commit with its tests, explained step by step.

## 7. Out of scope (version 1)

Strategy A and C (version 2); user accounts and roles; streaming protocols (Kafka and
similar); several service instances; alerting to e-mail or chat; retraining the detector.
