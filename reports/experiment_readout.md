# M4 Experiment Readout — `free_delivery` vs. `control`

**Experiment Window:** Weeks 9–16 (`2026-09-28 00:00:00` to `2026-11-22 23:59:59 IST`, 56 nights)  
**Treatment:** Night delivery fee waived (`INR 0` vs. `INR 25` control) for `free_delivery` users (`n = 21,098`) vs. `control` (`n = 20,902`).  
**Source:** [04_experiment.sql](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/sql/04_experiment.sql) & [run_duckdb.py](file:///c:/Users/tusha/Downloads/Tushar%20Accio%20Project/india-ai-open-zippto-night-owl/src/run_duckdb.py)

---

## 1. Randomisation & Pre-Launch Balance Checks

| Check | Control (`n = 20,902`) | Free Delivery (`n = 21,098`) | Test Statistic | p-value | Verdict |
| :--- | ---: | ---: | :--- | ---: | :--- |
| **Sample Ratio Mismatch (50/50 split)** | 49.77% | 50.23% | $\chi^2 = 0.91$ | `0.3389` | **Balanced (Pass)** |
| **City Balance (Bengaluru/Mumbai/Gurugram/Hyderabad)** | 4 cities | 4 cities | $\chi^2 = 2.41$ | `0.4925` | **Balanced (Pass)** |
| **Pre-Launch Orders / User (Weeks 1–8)** | 3.414 | 3.408 | Welch $t = -0.22$ (95% CI: `[-0.065, +0.052]`) | `0.8257` | **Balanced (Pass)** |
| **Pre-Launch AOV (Weeks 1–8)** | INR 577.87 | INR 575.71 | Welch $t = -1.48$ (95% CI: `[-5.01, +0.69]`) | `0.1381` | **Balanced (Pass)** |
| **Pre-Launch GMV / User (Weeks 1–8)** | INR 1,972.91 | INR 1,961.78 | Welch $t = -0.62$ (95% CI: `[-46.19, +23.93]`) | `0.5337` | **Balanced (Pass)** |

City split (`free_delivery` share): Bengaluru `50.48%`, Gurugram `49.54%`, Hyderabad `49.97%`, Mumbai `50.53%`. Randomisation is clean with no sample ratio mismatch or pre-treatment bias.

---

## 2. Treatment Effects (Conversion, Frequency, AOV, Margin & Spillover)

| Metric | Control | Free Delivery | Absolute Diff (95% CI) | Relative Lift | p-value |
| :--- | ---: | ---: | :--- | ---: | ---: |
| **Night Conversion Rate** (`≥1` night order) | `21.18%` | `21.53%` | `+0.35 pp` (`[-0.43 pp, +1.14 pp]`) | `+1.67%` | `0.3773` (NS) |
| **Night Frequency (All Assigned Users)** | `0.6501` | `0.7467` | `+0.0966` (`[+0.0670, +0.1262]`) | **`+14.86%`** | `1.66e-10` |
| **Night Frequency (Night Buyers Only)** | `3.0703` | `3.4685` | `+0.3982` (`[+0.3291, +0.4674]`) | `+12.97%` | `2.17e-29` |
| **Night AOV (GMV / Night Order)** | `INR 474.54` | `INR 475.54` | `+INR 0.99` (`[-4.19, +6.18]`) | `+0.21%` | `0.7072` (NS) |
| **Variable Margin / Night Order** | `INR 61.99` | `INR 37.26` | `-INR 24.73` (`[-25.86, -23.59]`) | **`-39.89%`** | `< 1e-300` |
| **Night Variable Margin / Assigned User** | `INR 40.30` | `INR 27.82` | `-INR 12.48` (`[-14.16, -10.80]`) | **`-30.96%`** | `5.50e-48` |
| **Daytime Orders / User (Spillover)** | `3.4213` | `3.4539` | `+0.0326` (`[-0.0260, +0.0912]`) | `+0.95%` | `0.2752` (NS) |

- **Conversion & AOV:** Free delivery did **not** meaningfully recruit new night buyers (`p = 0.377`) and did **not** lift basket size (`+INR 0.99`, `p = 0.707`).
- **Margin Destruction:** Because waiving the `INR 25` delivery fee slashed variable margin per night order by **-39.89%** (`INR 61.99` → `INR 37.26`), total night variable contribution fell by **-INR 255,349** (`INR 586,969` vs. `INR 842,318`).

---

## 3. Weekly Novelty Effect Check (Weeks 9–16)

| Week Starting | Control Orders/User | Free-Delivery Orders/User | Weekly Lift % | Control Conv % | Free-Delivery Conv % | Control AOV | Free-Delivery AOV |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `2026-09-28` (W9) | `0.0794` | `0.1084` | **+36.57%** | `6.61%` | `8.57%` | INR 463.49 | INR 472.90 |
| `2026-10-05` (W10) | `0.0789` | `0.1003` | **+27.19%** | `6.75%` | `8.14%` | INR 481.89 | INR 479.88 |
| `2026-10-12` (W11) | `0.0851` | `0.0954` | **+12.05%** | `7.09%` | `7.67%` | INR 475.05 | INR 472.81 |
| `2026-10-19` (W12) | `0.0790` | `0.0904` | **+14.42%** | `6.75%` | `7.48%` | INR 472.08 | INR 475.26 |
| `2026-10-26` (W13) | `0.0801` | `0.0883` | **+10.19%** | `6.78%` | `7.31%` | INR 474.59 | INR 476.59 |
| `2026-11-02` (W14) | `0.0815` | `0.0917` | **+12.51%** | `6.89%` | `7.54%` | INR 476.86 | INR 478.64 |
| `2026-11-09` (W15) | `0.0819` | `0.0880` | **+7.47%** | `6.77%` | `7.19%` | INR 473.59 | INR 472.20 |
| `2026-11-16` (W16) | `0.0843` | `0.0842` | **-0.03%** | `7.17%` | `6.92%` | INR 478.51 | INR 476.13 |

- **Strong Novelty Decay:** Lift averaged **+31.88%** in Weeks 9–10, fell to **+3.72%** in Weeks 15–16, and vanished completely by Week 16 (**-0.03%**; linear slope `-4.26 pp/week`, $r = -0.90$, $p = 0.0022$).
- **Decision Implication:** Terminating `free_delivery` sacrifices virtually **zero** steady-state order demand while recovering ~INR 25/order immediately.
