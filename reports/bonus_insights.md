# Bonus Analysis Report — Daytime Spillover, 4-Week Forecast & Ask the Data

All three bonus analyses are powered by the single-source-of-truth DuckDB layer ([06_bonus_analysis.sql](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/sql/06_bonus_analysis.sql)), [forecast_demand.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/src/forecast_demand.py), and [ask_data.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/src/ask_data.py), and are interactive inside Tabs 5 & 6 of [app.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/app.py).

---

## 1. Do Night Users Order More During the Day Too?

**Answer: No.** Night adopters (`n = 8,968`) and Day-only users (`n = 33,032`) shop almost identically during daytime hours (`04:00–24:00 IST`), both before and after Night Owl launched.

| User Segment | Users | Pre-Launch Day Orders/User (W1–W8) | Post-Launch Day Orders/User (W9–W16) | Change (Post − Pre) | Post-Launch Day AOV | Post-Launch Day Active % |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Night Adopter** | 8,968 | 3.454 | 3.439 | -0.015 | INR 574.72 | 86.31% |
| **Day-Only User** | 33,032 | 3.399 | 3.437 | +0.038 | INR 575.46 | 86.62% |

- **Cross-sectional post-launch difference:** `+0.0018` day orders/user (`95% CI: [-0.069, +0.073]`, `p = 0.960`).
- **Pre- vs. Post-launch Difference-in-Differences (DiD):** `-0.053` day orders/user (`95% CI: [-0.114, +0.008]`, `p = 0.089`), `-INR 31.69` day GMV/user (`p = 0.110`).
- **Conclusion:** Night delivery neither creates a daytime spillover halo nor cannibalizes daytime shopping—it must be evaluated strictly on its own stand-alone unit economics.

---

## 2. 4-Week Night Demand Forecast (Weeks 17–20: `2026-11-23` to `2026-12-20`)

Fitted an OLS day-of-week + linear trend model per city over the 56 post-launch nights (`2026-09-28` to `2026-11-22`) with exact 95% prediction intervals:

| City | Last 4w Actual | Next 4w Forecast | 95% Prediction Range | Orders / Night | 4w Store Cost | 4w Profit (Current Mix) | 4w Profit (INR 25 Fee) |
| :--- | ---: | ---: | :---: | ---: | ---: | ---: | ---: |
| **Bengaluru** | 4,844 | **4,442** | `4,268 – 4,616` | 158.6 | INR 257,600 | -INR 38,205 | **+INR 17,043** |
| **Mumbai** | 4,418 | **4,240** | `4,068 – 4,412` | 151.4 | INR 257,600 | -INR 54,048 | **+INR 4,989** |
| **Gurugram** | 2,567 | **2,503** | `2,414 – 2,592` | 89.4 | INR 257,600 | -INR 138,235 | -INR 104,708 |
| **Hyderabad** | 2,451 | **2,248** | `2,130 – 2,365` | 80.3 | INR 257,600 | -INR 145,979 | -INR 115,356 |
| **Total (All 4)** | **14,280** | **13,433** | — | **479.7** | **INR 1,030,400** | **-INR 376,467** | **-INR 198,032** |

- Keeping **only Bengaluru + Mumbai** open with the `INR 25` delivery fee is projected to generate **`+INR 22,032`** net profit over the next 4 weeks while avoiding **`-INR 220,064`** in losses from Gurugram and Hyderabad.

---

## 3. "Ask the Data" Chat Assistant

Implemented in [ask_data.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/src/ask_data.py) and Tab 6 of [app.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/app.py):
- Zero external API keys required; runs 100% locally against DuckDB views (`sql/01`–`06`).
- Supports natural-language business questions (city sales/profit, hour bands, store IDs like `SBEN00`, refunds, repeat rate, experiment/novelty, daytime spillover, 4-week forecast, data cleaning) **plus** guarded read-only `SELECT`/`WITH` SQL queries (blocking `DROP`/`DELETE`/`INSERT`/`UPDATE`/DDL).
