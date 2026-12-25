# Zippto Night Owl — Data Analyst (Gen AI)

Round 2 build | Python / Pandas / SQLite / Streamlit / Gemini

## Business decision

Night delivery is not profitable at the observed operating footprint. Since launch (weeks 9–16), 29,343 night delivered orders generated a **₹631,513 contribution loss** (−₹21.52 per order), versus +₹97.17 per day order. Free delivery increased night orders per assigned user by 14.85% but reduced variable contribution by ₹12.48 per assigned user. Lift fades by week 16, and randomized daytime spillover is not significant. Recommend ending the blanket fee waiver and running a targeted, fee-retained pilot with store-level profitability guardrails.

## Deliverables

- [Full report and one-page CFO memo (PDF)](report/zippto_night_owl_report.pdf)
- [12-question answer table](report/answer_table.md) and [machine-readable CSV](report/answer_table.csv)
- [SQL queries and view definitions](sql/business_questions.sql)
- [Experiment readout](report/experiment_readout.md)
- [Bonus readout](report/bonus_readout.md)
- [AI judgment log](report/ai_judgment.md)
- [Three-line submission summary](report/submission_summary.txt)

- [Live Streamlit dashboard (no login required)](https://zippto-night--owl.streamlit.app/)

## Reproduce locally

Use the dataset ZIP supplied in the assignment (Zippto Night Owl v1.1). Extract the original nine files into `data/raw/`; the raw data and full cleaned order file are intentionally excluded from Git.

From the repository root:

```powershell
py -m pip install -r requirements.txt
py src/clean_data.py
py src/analyze_core.py
py src/analyze_experiment.py
py src/prepare_dashboard.py
py src/analyze_bonus.py
py -m streamlit run dashboard/app.py
```

The first command is only necessary if the requirements are not installed. For the deployed app, the generated `dashboard/data/` files are sufficient; the original raw/full cleaned order files are not needed. The data bundle contains aggregate monetary metrics and separate remapped customer order counts, without original order/customer/rider IDs or exact timestamps.

### Optional live AI query planning

Create a Gemini API key in Google AI Studio. Set it in the local terminal before running Streamlit:

```powershell
$env:GEMINI_API_KEY = "YOUR_ACTUAL_KEY"
$env:GEMINI_MODEL = "gemini-3.1-flash-lite"
```

For hosting, configure `GEMINI_API_KEY` and `GEMINI_MODEL = "gemini-3.1-flash-lite"` in Streamlit's secret settings. This model was verified on the public deployment on 25 December 2026. The app's default model is `gemini-helium` if no override is configured. Never commit credentials. The app clearly labels offline fallback if the API is unavailable. The provider receives only the business question and allowed query options; the dashboard computes results using validated plans and verified local data, not generated numbers.

**Live validation:** The question “Which city has the worst night margin?” returned Hyderabad (−₹52.14 per order), labelled `Gemini + verified metric query`, matching Q7.

## Methodology

- Night = 00:00–03:59:59 IST; day = otherwise. Launch = 28 September 2026 at 00:00 IST.
- Cleaned data: 335,647 rows, including 316,981 delivered orders. Removed 3,691 duplicate rows and 911 non-duplicate test rows.
- Refunds are linked to original deliveries by base order ID. Net GMV = gross GMV − linked refunds; AOV = gross GMV / delivered orders.
- Contribution margin uses the supplied cost sheet: 22% × (GMV − discount) + delivery fee − rider cost − packaging − eligible night store costs. A separate refund-adjusted sensitivity is included in the report.
- Fixed overhead = ₹2,300 per enabled store-night, including zero-order store-nights. Group and dashboard slices use overhead allocated before filtering.
- Randomized experiment uses all 42,000 assigned customers (including zero-order users); customer-level normal intervals and ratio-of-totals delta-method variance. Shared fixed-cost comparisons are descriptive.
- Bonus halo comparison separates post-launch adopter cohorts from the causal intention-to-treat comparison of daytime frequency. Four-week demand forecast selects a simple model with rolling-origin one-week-ahead MAE; uncertainty is explicitly limited by only eight historical weeks.

## Project structure

```text
src/             Cleaning, core SQL, experiment, dashboard preparation, bonuses
sql/             Executed SQL and view definitions
data/cleaned/    Audited aggregate tables and cleaning log
dashboard/       Streamlit application and compact generated public data
report/          PDF, answer tables, experiment/bonus readouts, AI judgment
```
