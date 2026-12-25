# Bonus analyses — halo effect and night demand

## Daytime halo

All 42,000 assigned users, including users with zero orders. Pre-period: weeks 1–8; post-period: weeks 9–16. Adopters are customers with at least one delivered night order in the post-period.

| cohort | assigned_users | pre_day_orders_per_user | post_day_orders_per_user | change_in_day_orders_per_user |
| --- | --- | --- | --- | --- |
| Night adopters | 8968 | 3.4539 | 3.4391 | -0.0148 |
| No night orders | 33032 | 3.3991 | 3.4373 | 0.0382 |

Post-period daytime frequency gap (adopters minus non-adopters): +0.0018. Pre-period gap: +0.0548. These cohorts are defined by post-launch behaviour, so differences can reflect selection, existing habits or unmeasured factors; they do not establish that night ordering causes daytime ordering.

### Randomized spillover: free delivery versus control

| metric | control | free_delivery | difference | relative_lift_pct | ci95_low | ci95_high | p_value |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Post-launch day orders per assigned user | 3.4213 | 3.4539 | 0.0326 | 0.9537 | -0.0260 | 0.0912 | 0.2752 |
| Change in day orders/user vs pre-launch | 0.0072 | 0.0464 | 0.0392 | — | -0.0109 | 0.0893 | 0.1252 |

This intention-to-treat comparison estimates the effect of assignment to free night delivery on daytime frequency. It does not estimate the causal effect of choosing to order at night. The pre/post change comparison is a supporting check.

## Four-week night demand forecast

| model | backtest_mae | backtest_max_error | n_test_weeks |
| --- | --- | --- | --- |
| Last week | 55.0000 | 99.0000 | 4 |
| Trailing 4-week average | 89.1250 | 227.7500 | 4 |
| Linear trend | 118.1417 | 223.4000 | 4 |

Chosen model: **Last week** (lowest rolling one-week-ahead MAE). Training uses only the eight observed post-launch weeks. The backtest starts with four weeks of training, predicts the next week and expands the training window.

| week_num | week_start | type | night_orders |
| --- | --- | --- | --- |
| 17 | 2026-11-23 | Forecast | 3538 |
| 18 | 2026-11-30 | Forecast | 3538 |
| 19 | 2026-12-07 | Forecast | 3538 |
| 20 | 2026-12-14 | Forecast | 3538 |

Forecast four-week total: **14,152 delivered night orders**. These are forecasts from the dataset cutoff, not measured December results. The backtest has only four one-step errors; it cannot calibrate a reliable four-week prediction interval. Treat the forecast as a short-term planning baseline rather than a precise projection; holidays, pricing, and operational changes can shift demand.