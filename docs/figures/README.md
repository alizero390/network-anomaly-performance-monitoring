# Dashboard screenshots (thesis Chapter 10)

Taken by Ali on 2026-11-30 from `service_data/demo.db` (built by `scripts/demo_dashboard.py`
from the February test stream, same label draws as the thesis), dark mode.

| File | Detector | Shows |
|---|---|---|
| dashboard_all_labels.png | feb_rf_all_labels (d0_p100) | Alarms at windows 49 and 54; degraded points on the 11 degraded windows of the D23 attribution |
| dashboard_all_labels_second_alarm.png | feb_rf_all_labels | Explanation of the alarm at window 49 (Fuzzers 31% of attacks, validation 7%) |
| dashboard_random_20.png | feb_rf_random_20 (d5_p20) | Alarm raised at window 53 about data window 48 (label delay 5); pooled cohort 46-47 |
| dashboard_alert_first.png | feb_rf_alert_first (d5, weighted) | Alarm raised at window 51 about data window 46; observed labelling 90% / 9.9% |
