# Bitset-MN-LAHC: a client-side modular CSP solver for ergonomics-aware dynamic university course timetabling

**Anwar Rohmadi**, **Muhammad Thoriq Yusron Muttaqiin**, **Muhammad Rasyid Arrafi**, **Naufal Ajwa Nurfarros**, **Ravelino Bagas Pratama**, **Wildan Nadiyah Ahsan**  
*Data Science Study Program, Faculty of Science and Technology, Universitas Islam Negeri Raden Mas Said, Sukoharjo, Central Java, Indonesia*

Live anonymized JUTI browser workbench (isolated deployment): [https://bitset-mn-lahc-demo.pages.dev](https://bitset-mn-lahc-demo.pages.dev) (with dedicated Worker `bitset-mn-lahc-api` and D1 `bitset-mn-lahc-db`)

---

## Overview

This repository contains the official client-side TypeScript solver (`Bitset-MN-LAHC`), anonymized institutional dataset (280 weekly sessions, 36 atomic classes, 45 anonymized lecturers, 25 rooms), five standard ITC-2007 CB-CTT benchmark files, exact HiGHS 1.16.0 MILP models, Google OR-Tools CP-SAT 9.15 models, and raw JSON experimental outputs supporting our JUTI manuscript:

> **Bitset-MN-LAHC: a client-side modular CSP solver for ergonomics-aware dynamic university course timetabling** (JUTI Revision, 2027)

![Client-side Bitset-MN-LAHC Architecture](assets/fig1_architecture.png)

---

## Four Experimental Tracks

1. **Experiment 1: Scalability Analysis of Classical CSP Solvers (`benchmarks/exp1_classical_csp_scaling.py`, `results/pilar1_classical_csp_scaling.json`)**
   - Scales textbook `Basic BT`, `BT+MRV+LCV`, and `BT+MAC/AC-3` from a 6-course reference prototype to institutional sub-instances (`N = 10, 20, 30, 50, 100, 280`, 15 s limit).
   - Shows that `BT+MRV+LCV` and `BT+MAC` time out (`> 15 s`) starting at `N = 50` (`37,731` AC-3 revisions at `N = 280` with only `15/280` placed).
2. **Experiment 2: Incremental Component Ablation Study (`V0` to `V6`, `benchmarks/exp4_one_by_one_ablation.mjs`, `results/pilar4_one_by_one_ablation.json`, `results/paketA_ablation_30seeds.json`)**
   - 200,000-query feasibility parity test (`175,940` identical hits): 160-bit SWAR bitset runs at `2.01M checks/s` (`99.5 ms`) versus `0.77M checks/s` (`260.5 ms`) for linear scanning (`2.62x` speedup).
   - Incremental build-up across 30 paired seeds raises feasibility-gated quality `H_gated` from `68.1` (`V0: DSATUR`) and `68.5` (`V1: Linear-Scan LAHC`) to `76.9` (`V2: Bitset SA 2N`), `77.2` (`V3: Bitset SA 4N`), `86.5` (`V4: Bitset MN-LAHC 6N`, `+9.32`, `p_holm = 2.51e-15`), `86.3` (`V5: +Equity Weight`, `LecIso = 18.3`), and **`89.3 +/- 1.8`** (`V6: Objective-Aligned Bitset-MN-LAHC`, `H_bal,0.6 = 78.1`, `10.56 s`).
3. **Experiment 3: Exact Solver Benchmarks and Online Minimal-Perturbation Repair (`benchmarks/exp2_cpsat_industry_baseline.py`, `benchmarks/exp2b_cpsat_warm_and_dynamic.py`, `benchmarks/exp5_revision_checks.mjs`, `results/pilar2_cpsat_fst_results.json`, `results/milp_fair_a2_results.json`, `results/pilar5_revision_checks.json`)**
   - Offline (280 sessions): native 8-thread Google OR-Tools CP-SAT 9.15 returns `UNKNOWN` at `10.6 s` and `60 s` and reaches `H_gated = 55.4` (`H_bal,0.6 = 27.2`, `98.6%` gap) at `180 s`; HiGHS 1.16.0 MILP (`600 s`) reaches `67.7` (`H_bal,0.6 = 50.9`, `30.8%` gap). Under active policy Mode A (`07:00-18:00`, 47 room-days, `n = 5` seeds), `Bitset-MN-LAHC` achieves 5/5 (100%) feasibility in `4.36 s` (`H_gated = 92.08 +/- 0.94`, `H_bal,0.6 = 87.16`, `LecIso = 8.2`).
   - Online dynamic repair (`N = 300` edits): Depth-2 Ejection resolves `168/180` (`93.3%`, 95% Wilson CI `[88.7%, 96.1%]`) conflicts in `10.67 ms` (`1.63 +/- 0.66` moves; exact two-sided McNemar `p = 0.2668` vs. Bounded Warm-Start `173/180 = 96.1%`), while Combined fallback reaches `177/180` (`98.3%`) in `18.75 ms` (`2.34` weighted moves). On 40 conflict edits under a 2 s cap, OR-Tools CP-SAT MPP spends `524.2 ms` on model construction alone (~42x slower than depth-2 ejection's `12.4 ms`) and returns `0/40` feasible incumbents (`2,658 ms` mean, ~214x slower).
4. **Experiment 4: External Validation on ITC-2007 CB-CTT (`benchmarks/exp3_itc2007_benchmark.py`, `benchmarks/exp_rev_itc2007_10seeds.py`, `data/itc2007/`, `results/pilar3_itc2007_results.json`, `results/rev_itc2007_10seeds.json`)**
   - Five standard University of Udine instances (`comp01`, `comp02`, `comp04`, `comp05`, `comp08`) evaluated across 10 independent seeds (10 s cap) against 8-thread CP-SAT (10 s and 60 s), best-known solutions (BKS), and published ITC-2007 metaheuristics. On offline competition benchmarks, the prototype remains far from published metaheuristic averages and BKS, framing Bitset-MN-LAHC specifically for interactive client-side dynamic repair rather than offline competition optimality.
5. **Round 1 Revision Audits: Fair CP-SAT Reformulation, Statistical Suite & Weight Sensitivity (`benchmarks/exp_rev_cpsat_audit.py`, `benchmarks/exp_rev_stats_and_weight_sensitivity.py`, `benchmarks/exp_rev_internal_weight_sweep.mjs`, `benchmarks/render_revision_figures.py`, `results/rev_*.json`)**
   - **Boolean-Clique CP-SAT Reformulation (Model B) & Fair Dual-Objective Comparison (`results/rev_cpsat_and_fair_obj.json`):** Reformulates CP-SAT using direct 5-minute discrete `AddAtMostOne` boolean cliques (eliminating integer `st_var` overhead), achieving feasibility in 1.32 s (`180 s` cap, 8 threads) and comparing Bitset-MN-LAHC (`n = 30` paired seeds), CP-SAT Model B, and HiGHS 1.16.0 (`600 s`) on both the exact shared linearized surrogate (`obj_terms`) and `H_gated`.
   - **Statistical Significance & Weight Sensitivity (`results/rev_stats_and_weight_sens.json`, `results/rev_internal_weight_sweep.json`):** Friedman omnibus test, paired Wilcoxon signed-rank with Holm-Bonferroni correction, Hedges' *g*, 7 structured `H_gated` weight profiles + 1,000 random +/-30% perturbations (Spearman rank correlation), internal lecturer-equity sweep (`w_lec` in `{0, 95, 200, 300, 450, 600}`), and 15-seed active-policy Mode A audit.

![Fair Dual-Objective CP-SAT Audit](assets/fig_cpsat_fair_compare.png)

![Weight Sensitivity and Pareto Analysis](assets/fig_weight_sensitivity.png)

![10-Seed ITC-2007 Comparison](assets/fig_itc2007_10seeds.png)

![Experiment 1 and Experiment 3](assets/fig_csp_scaling_and_cpsat.png)

![Experiment 2 and Online Repair Latency](assets/fig_ablation_ladder.png)

---

## Repository Structure

| Path | Description |
|---|---|
| `solver/` | Zero-dependency TypeScript source (`bitmask-index.ts`, `alns-lahc-solver.ts`, `humane-evaluator.ts`) and prebuilt bundle (`solver/dist/csp-engine.js`) |
| `data/` | Anonymized 280-session institutional dataset (`fst-20261-anonymized.json`, `DATA_DICTIONARY.md`) and five ITC-2007 CB-CTT `.ctt` benchmarks |
| `benchmarks/` | Python and Node.js scripts for Experiments 1 to 4, exact HiGHS capacity bounds, and 350-dpi figure generation (`render_juti_figures.py`) |
| `results/` | Raw JSON experimental outputs for all four experiments |
| `assets/` | Publication figures (300 to 350 dpi) |
| `worker/` | Sanitized Cloudflare Worker + D1 OCC SQL migrations (`0001_init_schedules.sql`, `0002_add_version_occ.sql`) isolated for `bitset-mn-lahc-demo.pages.dev` |
| `docs/` | Cloudflare Pages + Worker + D1 deployment guide and `wrangler.example.jsonc` template (`<YOUR_D1_DATABASE_ID>` placeholder) |

---

## Reproducing Experiments

Prerequisites: Node.js `>= 20` and Python `>= 3.10` (`pip install ortools highspy numpy scipy matplotlib`).

```bash
python benchmarks/verify_exact_milp_bounds.py
python benchmarks/exp1_classical_csp_scaling.py
python benchmarks/exp2_cpsat_industry_baseline.py
python benchmarks/exp2b_cpsat_warm_and_dynamic.py
python benchmarks/exp3_itc2007_benchmark.py
node benchmarks/exp4_one_by_one_ablation.mjs
node benchmarks/run_paketA_dynamic_300.mjs
node benchmarks/exp5_revision_checks.mjs
python benchmarks/render_juti_figures.py
python benchmarks/exp_rev_cpsat_audit.py
python benchmarks/exp_rev_stats_and_weight_sensitivity.py
node benchmarks/exp_rev_internal_weight_sweep.mjs
python benchmarks/exp_rev_itc2007_10seeds.py
python benchmarks/render_revision_figures.py
```

---

## License

Code (`solver/`, `benchmarks/`) is licensed under the [MIT License](LICENSE). Anonymized datasets, results, and figures (`data/`, `results/`, `assets/`) are licensed under **CC-BY-4.0**.
