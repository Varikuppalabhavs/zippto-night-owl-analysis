# M4 — Free-delivery experiment readout

## Randomization and treatment delivery

Assigned users: control **20,902**, free delivery **21,098**. Sample-ratio mismatch (50:50 allocation): chi-square = 0.9147, p = 0.3389.

Baseline balance is measured before assignment. City shares are proportions; SMD is the standardized mean difference (absolute values below 0.1 are a descriptive rule of thumb, not proof of perfect randomization).

| baseline_metric | control | free_delivery | smd |
| --- | --- | --- | --- |
| Pre-launch orders per user | 3.4141 | 3.4076 | -0.0021 |
| Pre-launch GMV per user (INR) | 1972.9106 | 1961.7794 | -0.0061 |
| Signup age at launch (days) | 256.5688 | 253.6172 | -0.0255 |
| Bengaluru share | 0.3406 | 0.3439 | 0.0069 |
| Gurugram share | 0.1817 | 0.1767 | -0.0129 |
| Hyderabad share | 0.1785 | 0.1767 | -0.0048 |
| Mumbai share | 0.2992 | 0.3027 | 0.0077 |

| experiment_group | night_orders | mean_fee | zero_fee_pct |
| --- | --- | --- | --- |
| control | 13589 | 25.00 | 0.00 |
| free_delivery | 15754 | 0.00 | 100.00 |

## Outcomes (28 September–22 November 2026)

| metric | control | free_delivery | difference | relative_lift_pct | ci95_low | ci95_high | p_value |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Night conversion (%) | 21.1750 | 21.5281 | 0.3531 | 1.6675 | -0.4307 | 1.1369 | 0.3773 |
| Night frequency (orders per assigned user) | 0.6501 | 0.7467 | 0.0966 | 14.8550 | 0.0670 | 0.1262 | 1.64e-10 |
| Night AOV (INR per delivered order) | 474.5427 | 475.5359 | 0.9932 | 0.2093 | -4.2065 | 6.1929 | 0.7081 |
| Night variable margin (INR per assigned user) | 40.2984 | 27.8211 | -12.4774 | -30.9625 | -14.1554 | -10.7994 | 4.11e-48 |
| Night variable margin (INR per order) | 61.9853 | 37.2584 | -24.7269 | -39.8916 | -25.8681 | -23.5857 | 1.00e-300 |
| Night loaded margin (INR per assigned user) | -5.4058 | -24.5768 | -19.1711 | — | -20.4999 | -17.8422 | 6.92e-176 |
| Night loaded margin (INR per order) | -8.3149 | -32.9137 | -24.5987 | — | -26.1694 | -23.0281 | 6.34e-207 |

- Treatment minus control is the absolute difference; conversion difference is in percentage points. Frequency and margin per assigned user include all 42,000 assigned users, including non-orderers.
- Normal-approximation 95% confidence intervals and two-sided p-values use a customer as the independent unit. P-values below 1e-300 are reported at that conservative floor. AOV and margin per order use ratio-of-totals estimators with a customer-level delta-method variance.
- Frequency is the main experiment outcome. Other tests and the novelty contrast are exploratory; p-values are nominal, not multiplicity-adjusted.
- Variable margin per assigned user measures incremental operating economics before shared fixed costs. Loaded margin allocates the shared store-night cost by observed orders; its confidence intervals are approximate conditional on that allocation and are not a causal fixed-cost effect.
- AOV and per-order margin are conditional ratio metrics: group differences may also reflect changes in who orders and what they buy.
- Margin uses the cost-sheet formula (22% × (GMV − discount), plus fee, less rider and packaging). Refund-adjusted sensitivity is reported in M2.

## Novelty effect

| week_num | control | free_delivery | difference | relative_lift_pct | ci95_low | ci95_high | p_value |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 9 | 0.0794 | 0.1084 | 0.0290 | 36.5735 | 0.0222 | 0.0358 | 5.44e-17 |
| 10 | 0.0789 | 0.1003 | 0.0214 | 27.1882 | 0.0149 | 0.0280 | 1.29e-10 |
| 11 | 0.0851 | 0.0954 | 0.0103 | 12.0466 | 0.0037 | 0.0169 | 0.0023 |
| 12 | 0.0790 | 0.0904 | 0.0114 | 14.4234 | 0.0051 | 0.0177 | 3.78e-04 |
| 13 | 0.0801 | 0.0883 | 0.0082 | 10.1906 | 0.0019 | 0.0145 | 0.0112 |
| 14 | 0.0815 | 0.0917 | 0.0102 | 12.5093 | 0.0038 | 0.0166 | 0.0017 |
| 15 | 0.0819 | 0.0880 | 0.0061 | 7.4668 | -3.05e-04 | 0.0125 | 0.0619 |
| 16 | 0.0843 | 0.0842 | -2.43e-05 | -0.0289 | -0.0063 | 0.0063 | 0.9940 |

Compare weekly orders per assigned customer in the first two and last two weeks. The difference in within-customer changes tests whether the effect weakened between the periods.

| metric | control | free_delivery | difference | relative_lift_pct | ci95_low | ci95_high | p_value |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Change in weekly orders/user: last 2 weeks minus first 2 | 0.0039 | -0.0183 | -0.0222 | — | -0.0279 | -0.0165 | 2.30e-14 |

Negative treatment-minus-control change indicates a fading lift. This is evidence consistent with novelty, not proof of the mechanism. The experiment covers eight weeks, not long-term retention.