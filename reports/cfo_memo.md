# CFO Decision Memo — Zippto Night Owl (`00:00–04:00 IST`)

**To:** Chief Financial Officer, Zippto  
**From:** Data Analytics (Gen AI)  
**Date:** December 27, 2026  
**Subject:** Night Owl Unit Economics Review, Free-Delivery A/B Readout & Margin Recovery Plan  

---

## Decision

**Keep Night Owl open in Bengaluru and Mumbai, immediately terminate the `free_delivery` promo (restore the INR 25 night fee), and pause or consolidate night-enabled stores in Hyderabad and Gurugram.**  
Across Weeks 9–16 (`2026-09-28` to `2026-11-22`, 56 nights), Night Owl delivered **29,343 orders** (`16.89%` share) with **85.72%** repeat buying and **80.31%** on-time delivery, yet lost **-INR 631,513 (-INR 21.52/order)** vs. **+INR 14.03M (+INR 97.17/order)** in Day operations. Both margin drains are fixable without shutting down healthy cities.

---

## Three Pieces of Evidence

1. **Night Unit Economics Fail Only Because Fixed Store Costs & Rider Surge Outweigh Discounted Margin:**
   - Night orders earn **INR 113.71** net revenue (`INR 475.08` AOV vs. `INR 575.30` Day), pay **INR 58.00** rider cost (vs. `INR 34.00` Day Peak `06-22` and `INR 42.00` Late Evening `22-24`) + **INR 7.00** packaging = **+INR 48.71** variable CM/order.
   - Spreading `INR 2,300/store-night` across `896` store-nights adds **INR 70.23/order**, pulling total CM to **-INR 21.52/order**.

2. **Paid Delivery Already Clears Breakeven in Bengaluru & Mumbai, While Hyderabad & Gurugram Drive 83.8% of Losses:**
   - With the `INR 25` delivery fee (`control`), variable CM is **INR 61.99/order**, setting breakeven at **37.1 orders/store-night** (vs. `47.2` blended).
   - **Bengaluru** (`45.0` orders/store-night, `-INR 1.77/order`) and **Mumbai** (`40.1` orders/store-night, `-INR 9.41/order`) both clear paid-delivery breakeven once `free_delivery` ends (`~+INR 115K` projected 8-week net profit).
   - **Hyderabad** (`-INR 52.14/order`, `22.6` orders/store-night) and **Gurugram** (`-INR 50.65/order`, `23.4` orders/store-night) account for **-INR 529,276** (`83.8%`) of total night losses.

3. **`free_delivery` Destroyed INR 255K in Margin and Its Volume Lift Decayed to Zero by Week 16:**
   - Clean 50/50 randomisation (`SRM p = 0.339`, pre-launch A/A `p = 0.826`) shows `free_delivery` lifted average frequency by **+14.86%** (`95% CI: [+10.3%, +19.4%]`, `p = 1.66e-10`) with no conversion lift (`p = 0.377`) and no AOV lift (`+INR 0.99`, `p = 0.707`), while slashing variable margin per order by **-39.89%** (`INR 61.99` → `INR 37.26`, `-INR 255,349` total).
   - Crucially, the lift exhibited a sharp **novelty decay**: **+36.57%** in Week 9 fell by `-4.26 pp/week` ($p = 0.0022$) to **-0.03%** by Week 16 — proving there is zero lasting volume upside left to lose by restoring the `INR 25` fee.

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
| :--- | :--- | :--- |
| **Customer pushback / churn from ending `free_delivery`** | Short-term dip among repeat night buyers | Lift already decayed to `-0.03%` by Week 16; offer a minimum-cart free-delivery threshold (e.g., orders `≥ INR 699`) rather than blanket `INR 0` delivery so unit economics stay protected. |
| **SLA degradation if consolidating Hyderabad & Gurugram stores** | Longer rider distances could drop on-time % below `80%` | Either pause Hyderabad/Gurugram `00-04` operations outright (saving `-INR 529K` immediately) or pilot a single 2-hub consolidation with a strict `>= 38` orders/night and `>= 75%` on-time gate. |
| **Elevated Night Refund Rate (`2.72%` vs. `1.81%` Day)** | Leaks `INR 379K` gross GMV over 8 weeks | Audit top-refunded night SKUs and dark-store picking accuracy to close the `0.91 pp` gap with daytime operations. |
