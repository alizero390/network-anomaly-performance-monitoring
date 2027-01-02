# Service acceptance test (S9)

February test stream, 87 windows; 11 replays through the HTTP API. Result: **PASSED** (11 of 11 identical).

| Condition | Rule | Expected (source) | Service | Match | Labelling warnings |
|---|---|---|---|---|---|
| d0_p100 | B | 49 54 (natural_test.csv) | 49 54 | yes |  |
| d0_p50 | B | 45 54 (natural_test.csv) | 45 54 | yes |  |
| d0_p20 | B | 48 (natural_test.csv) | 48 | yes |  |
| d5_p100 | B | 49 54 (natural_test.csv) | 49 54 | yes |  |
| d5_p50 | B | 49 (natural_test.csv) | 49 | yes |  |
| d5_p20 | B | 48 (natural_test.csv) | 48 | yes |  |
| d10_p100 | B | 49 54 (natural_test.csv) | 49 54 | yes |  |
| d10_p50 | B | 49 54 (natural_test.csv) | 49 54 | yes |  |
| d10_p20 | B | 49 (natural_test.csv) | 49 | yes |  |
| d5_alert_first | B | 6 46 58 (natural_test.csv) | 6 46 58 | yes | labels_look_alert_first |
| d5_alert_first | B_ipw_ess | 46 (offline pipeline) | 46 | yes |  |
