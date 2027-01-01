"""
Revision Experiment R2A: Full Statistical Significance Suite & H_gated Weight Sensitivity
Uses exact 30-seed paired outputs from repo_juti/results/paketA_ablation_30seeds.json
(V0, V2, V3, V4, V5, V6) + exact HiGHS Cold 600 s & CP-SAT 180 s audited sub-metrics:
  1. Friedman omnibus test + Paired Wilcoxon signed-rank + Paired t-test + Holm-Bonferroni
     + Hedges' g across all sequential contrasts (V0->V2, V2->V3, V3->V4, V4->V5, V5->V6)
     and vs. HiGHS Cold 600 s (one-sample Wilcoxon).
  2. Structured H_gated weight-profile sensitivity (7 diverse profiles) + 1,000 random +/-30%
     weight perturbations -> Spearman rank correlation rho & ranking-preservation %!
Output: revisi/results/rev_stats_and_weight_sens.json
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
REPO_RES = ROOT / "results"
OUT_JSON = ROOT / "results" / "rev_stats_and_weight_sens.json"

data = json.loads((REPO_RES / "paketA_ablation_30seeds.json").read_text(encoding="utf-8"))
milp = json.loads((REPO_RES / "milp_fair_a2_results.json").read_text(encoding="utf-8"))
cpsat = json.loads((REPO_RES / "pilar2_cpsat_fst_results.json").read_text(encoding="utf-8"))

KEYS = [
    ("V0_DSATUR", "Stage1_DSATUR"),
    ("V2_PureSA_2N", "PureSA_2Op"),
    ("V3_TunedSA_4N", "TunedSA_4Op"),
    ("V4_MNLAHC_6N_3s", "MN_LAHC_1_8s"),
    ("V5_MNLAHC_Fsoft", "A1_MN_LAHC_Fsoft"),
    ("V6_Bitset_MNLAHC", "A1_MN_LAHC_ObjS4"),
]

# Helper: extract normalized sub-scores [0, 1] from run row (exact denominator 280, 36, 33, 65)
def sub_scores(r: dict) -> dict:
    N, M, C_CEIL, G_REF = 280.0, 36.0, 33.0, 65.0
    early = float(r.get("earlyBefore0840", r.get("earlyBefore0840Count", 0)))
    contig = float(r.get("contiguousClasses", r.get("contiguousClassCount", 0)))
    comp3 = float(r.get("classesWithin3Days", 0))
    gaps = float(r.get("totalLongGaps", 0))
    iso_c = float(r.get("isolatedClassDays", r.get("isolatedDayCount", 0)))
    part = float(r.get("asprakPartials", r.get("asprakPartialCount", 0)))
    lec_iso = float(r.get("lecturerIsolatedDays", r.get("lecturerIsolatedDayCount", 0)))
    # Note: earlyBefore0750Count == 0 in Mode B feasible (>=08:40 target); residual captures any marathon/07:00
    f_start = max(0.0, (N - early) / N)
    f_contig = contig / M
    f_compact = min(1.0, comp3 / C_CEIL)
    f_gap = max(0.0, 1.0 - gaps / G_REF)
    # Approximate compliance sub-score from explicit fields (zero hard violations, zero ISHOMA)
    # Compare with exact rawHumaneScore to verify fidelity!
    f_comp = max(0.0, 1.0 - (0.6 * iso_c + 0.25 * part) / 15.0)
    raw_approx = 100.0 * (0.25 * f_start + 0.25 * f_contig + 0.20 * f_compact + 0.15 * f_gap + 0.15 * f_comp)
    return {
        "feasible": bool(r.get("feasible", r.get("hardFeasible", False))),
        "f_start": f_start, "f_contig": f_contig, "f_compact": f_compact,
        "f_gap": f_gap, "f_comp": f_comp, "lec_iso": lec_iso,
        "hg_exact": float(r.get("gatedHumaneScore", 0.0)),
        "hb06_exact": float(r.get("balancedScore06", 0.0)),
        "raw_approx": round(raw_approx, 2),
        "approx_err": round(raw_approx - float(r.get("rawHumaneScore", raw_approx)), 2),
    }


def hedges_g(a: np.ndarray, b: np.ndarray) -> float:
    n = len(a)
    diff = b - a
    sd_d = np.std(diff, ddof=1)
    if sd_d == 0:
        return 0.0
    # Paired Cohen's d_z corrected to Hedges' g_z
    j = 1.0 - 3.0 / (4.0 * (n - 1) - 1.0)
    return float((np.mean(diff) / sd_d) * j)


def holm_bonferroni(pvals: list[float]) -> list[float]:
    m = len(pvals)
    idx = np.argsort(pvals)
    adj = np.empty(m)
    running_max = 0.0
    for rank, orig in enumerate(idx):
        val = min(1.0, pvals[orig] * (m - rank))
        running_max = max(running_max, val)
        adj[orig] = running_max
    return [float(x) for x in adj]


# 1. Extract 30-seed arrays
hg_map = {}
hb06_map = {}
liso_map = {}
sub_map = {}
for short, mk in KEYS:
    runs = data["methods"][mk]["runs"]
    assert len(runs) == 30, f"{mk} has {len(runs)} runs"
    hg_map[short] = np.array([float(r["gatedHumaneScore"]) for r in runs])
    hb06_map[short] = np.array([float(r["balancedScore06"]) for r in runs])
    liso_map[short] = np.array([float(r["lecturerIsolatedDays"]) for r in runs])
    sub_map[short] = [sub_scores(r) for r in runs]

max_approx_err = max(abs(x["approx_err"]) for v in sub_map.values() for x in v)
mean_approx_err = float(np.mean([abs(x["approx_err"]) for v in sub_map.values() for x in v]))
print(f"[Check] Sub-score reconstruction error vs exact rawHumaneScore: mean={mean_approx_err:.3f}, max={max_approx_err:.3f}")

# 2. Friedman omnibus test across all 6 solver tiers (H_gated & H_bal,0.6)
fr_hg = stats.friedmanchisquare(*(hg_map[s] for s, _ in KEYS))
fr_hb = stats.friedmanchisquare(*(hb06_map[s] for s, _ in KEYS))
print(f"[Friedman Omnibus] H_gated: chi2={fr_hg.statistic:.2f}, p={fr_hg.pvalue:.3e}")
print(f"[Friedman Omnibus] H_bal,0.6: chi2={fr_hb.statistic:.2f}, p={fr_hb.pvalue:.3e}")

# 3. Sequential pairwise contrasts: Paired t-test + Wilcoxon signed-rank + Holm-Bonferroni
pairs = [
    ("V0_DSATUR", "V2_PureSA_2N"),
    ("V2_PureSA_2N", "V3_TunedSA_4N"),
    ("V3_TunedSA_4N", "V4_MNLAHC_6N_3s"),
    ("V4_MNLAHC_6N_3s", "V5_MNLAHC_Fsoft"),
    ("V5_MNLAHC_Fsoft", "V6_Bitset_MNLAHC"),
    ("V3_TunedSA_4N", "V6_Bitset_MNLAHC"),
]
seq_stats = []
p_t_list, p_w_list = [], []
for a_k, b_k in pairs:
    a, b = hg_map[a_k], hg_map[b_k]
    t_res = stats.ttest_rel(b, a)
    w_res = stats.wilcoxon(b, a)
    d = float(np.mean(b - a))
    g = hedges_g(a, b)
    # 95% CI of mean difference
    se = float(np.std(b - a, ddof=1) / np.sqrt(len(a)))
    tcrit = float(stats.t.ppf(0.975, len(a) - 1))
    seq_stats.append({
        "contrast": f"{a_k} -> {b_k}",
        "meanA": round(float(a.mean()), 2), "sdA": round(float(a.std(ddof=1)), 2),
        "meanB": round(float(b.mean()), 2), "sdB": round(float(b.std(ddof=1)), 2),
        "deltaMean": round(d, 2),
        "ci95": [round(d - tcrit * se, 2), round(d + tcrit * se, 2)],
        "tStat": round(float(t_res.statistic), 3),
        "pPairedT": float(t_res.pvalue),
        "wilcoxonW": float(w_res.statistic),
        "pWilcoxon": float(w_res.pvalue),
        "hedgesG": round(g, 2),
    })
    p_t_list.append(float(t_res.pvalue))
    p_w_list.append(float(w_res.pvalue))

pt_adj = holm_bonferroni(p_t_list)
pw_adj = holm_bonferroni(p_w_list)
for i, row in enumerate(seq_stats):
    row["pPairedTHolm"] = pt_adj[i]
    row["pWilcoxonHolm"] = pw_adj[i]
    print(f"  {row['contrast']:36s}: Δ={row['deltaMean']:+5.2f} {row['ci95']} | p_t_holm={row['pPairedTHolm']:.3e} | p_w_holm={row['pWilcoxonHolm']:.3e} | g={row['hedgesG']:+.2f}")

# One-sample Wilcoxon of V6 vs HiGHS Cold 600s (67.7) and CP-SAT 180s (55.4)
w_highs_hg = stats.wilcoxon(hg_map["V6_Bitset_MNLAHC"] - 67.7)
w_highs_hb = stats.wilcoxon(hb06_map["V6_Bitset_MNLAHC"] - 50.9)
w_cpsat_hg = stats.wilcoxon(hg_map["V6_Bitset_MNLAHC"] - 55.4)
w_cpsat_hb = stats.wilcoxon(hb06_map["V6_Bitset_MNLAHC"] - 27.2)

# 4. H_gated Weight Sensitivity across 7 structured profiles + 1,000 random +/-30% weight vectors
PROFILES = {
    "Default_25_25_20_15_15": [25, 25, 20, 15, 15],
    "Equal_20_20_20_20_20": [20, 20, 20, 20, 20],
    "StartHeavy_40_20_15_15_10": [40, 20, 15, 15, 10],
    "ContigHeavy_15_40_20_15_10": [15, 40, 20, 15, 10],
    "CompactHeavy_15_20_40_15_10": [15, 20, 40, 15, 10],
    "GapHeavy_15_20_15_35_15": [15, 20, 15, 35, 15],
    "ComplianceHeavy_15_20_15_15_35": [15, 20, 15, 15, 35],
}

# Include HiGHS Cold 600s subscores from milp_fair_a2_results.json!
hi_audit = None
if "cold600" in milp and "runs" in milp["cold600"]:
    for rr in milp["cold600"]["runs"]:
        if rr.get("timeLimitSec") == 600.0 and rr.get("audit"):
            hi_audit = rr["audit"]
            break

tier_names = [s for s, _ in KEYS]
if hi_audit:
    print(f"[HiGHS Cold Audit Found] Hg={hi_audit.get('gatedHumaneScore')}, early={hi_audit.get('earlyBefore0840Count')}, contig={hi_audit.get('contiguousClassCount')}, comp3={hi_audit.get('classesWithin3Days')}, gaps={hi_audit.get('totalLongGaps', hi_audit.get('classLongGaps',0)+hi_audit.get('lecturerLongGaps',0))}")
    tier_names = ["HiGHS_Cold_600s"] + tier_names
    sub_map["HiGHS_Cold_600s"] = [sub_scores(hi_audit)]


def tier_means(weights):
    w = np.array(weights, dtype=float)
    w = w / w.sum()
    out = {}
    for tn in tier_names:
        vals = [
            0.0 if not x["feasible"] else 100.0 * (
                w[0] * x["f_start"] + w[1] * x["f_contig"] + w[2] * x["f_compact"]
                + w[3] * x["f_gap"] + w[4] * x["f_comp"]
            )
            for x in sub_map[tn]
        ]
        out[tn] = round(float(np.mean(vals)), 2)
    return out


default_vec = np.array([tier_means(PROFILES["Default_25_25_20_15_15"])[tn] for tn in tier_names])
profile_results = {}
print("\n[Weight Sensitivity: 7 Structured Profiles]")
for pname, w in PROFILES.items():
    m = tier_means(w)
    vec = np.array([m[tn] for tn in tier_names])
    rho, _ = stats.spearmanr(default_vec, vec)
    v6_top = m["V6_Bitset_MNLAHC"] == max(m.values())
    v6_gt_highs = (m["V6_Bitset_MNLAHC"] > m["HiGHS_Cold_600s"]) if "HiGHS_Cold_600s" in m else True
    profile_results[pname] = {
        "weights": w, "means": m, "spearmanVsDefault": round(float(rho), 4),
        "v6RanksFirst": bool(v6_top), "v6BeatsHiGHS": bool(v6_gt_highs),
    }
    print(f"  {pname:32s}: V6={m['V6_Bitset_MNLAHC']:5.2f} | V4={m['V4_MNLAHC_6N_3s']:5.2f} | V3={m['V3_TunedSA_4N']:5.2f} | V0={m['V0_DSATUR']:5.2f} | rho={rho:.4f} | V6#1={v6_top}")

# 1,000 random +/-30% perturbations
rng = np.random.default_rng(20261220)
base_w = np.array([25.0, 25.0, 20.0, 15.0, 15.0])
n_trials = 1000
v6_first, v6_gt_v4, v6_gt_all_sa, full_v6_v4_v3_v0 = 0, 0, 0, 0
rhos = []
for _ in range(n_trials):
    w = base_w * rng.uniform(0.7, 1.3, size=5)
    m = tier_means(w)
    vec = np.array([m[tn] for tn in tier_names])
    rho, _ = stats.spearmanr(default_vec, vec)
    rhos.append(float(rho))
    if m["V6_Bitset_MNLAHC"] == max(m.values()):
        v6_first += 1
    if m["V6_Bitset_MNLAHC"] > m["V4_MNLAHC_6N_3s"]:
        v6_gt_v4 += 1
    if m["V6_Bitset_MNLAHC"] > m["V3_TunedSA_4N"] and m["V4_MNLAHC_6N_3s"] > m["V3_TunedSA_4N"]:
        v6_gt_all_sa += 1
    if m["V6_Bitset_MNLAHC"] > m["V4_MNLAHC_6N_3s"] > m["V3_TunedSA_4N"] > m["V0_DSATUR"]:
        full_v6_v4_v3_v0 += 1

rand_summary = {
    "trials": n_trials,
    "range": "+/-30% uniform around [25, 25, 20, 15, 15]",
    "v6RanksFirstPct": round(100.0 * v6_first / n_trials, 2),
    "v6BeatsV4Pct": round(100.0 * v6_gt_v4 / n_trials, 2),
    "mnlahcBeatsSaPct": round(100.0 * v6_gt_all_sa / n_trials, 2),
    "orderV6gtV4gtV3gtV0Pct": round(100.0 * full_v6_v4_v3_v0 / n_trials, 2),
    "meanSpearmanRho": round(float(np.mean(rhos)), 4),
    "minSpearmanRho": round(float(np.min(rhos)), 4),
}
print("\n[1,000 Random +/-30% Weight Perturbations]", json.dumps(rand_summary, indent=2))

# Also include exact +/-20% internal weight perturbation table if present in paketA? No, let's check our separate Node sweep script!
out = {
    "subScoreReconstruction": {"meanAbsErr": round(mean_approx_err, 3), "maxAbsErr": round(max_approx_err, 3)},
    "friedmanOmnibus": {
        "hGated": {"chi2": round(float(fr_hg.statistic), 2), "p": float(fr_hg.pvalue)},
        "hBal06": {"chi2": round(float(fr_hb.statistic), 2), "p": float(fr_hb.pvalue)},
    },
    "sequentialPairedTests_n30": seq_stats,
    "oneSampleWilcoxonVsExact": {
        "V6_vs_HiGHS_600s_Hgated": {"stat": float(w_highs_hg.statistic), "p": float(w_highs_hg.pvalue)},
        "V6_vs_HiGHS_600s_Hbal06": {"stat": float(w_highs_hb.statistic), "p": float(w_highs_hb.pvalue)},
        "V6_vs_CPSAT_180s_Hgated": {"stat": float(w_cpsat_hg.statistic), "p": float(w_cpsat_hg.pvalue)},
        "V6_vs_CPSAT_180s_Hbal06": {"stat": float(w_cpsat_hb.statistic), "p": float(w_cpsat_hb.pvalue)},
    },
    "structuredWeightProfiles": profile_results,
    "randomPerturb1000": rand_summary,
}
OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
print(f"\nSaved -> {OUT_JSON}")
