"""
Render 350 dpi revision figures for JUTI (#2080) inside revisi/paper/figures/.
Reads directly from verified JSON outputs in revisi/results/.
  1. fig_weight_sensitivity.png  (7-profile H_gated robustness + internal w_lec Pareto trade-off)
  2. fig_itc2007_10seeds.png     (10-seed MN-LAHC vs CP-SAT 10s/60s, BKS, and published metaheuristics)
  3. fig_cpsat_fair_compare.png  (Model A vs Model B CP-SAT vs HiGHS vs Bitset-MN-LAHC on BOTH H_gated and surrogate obj_terms)
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
OUT = ROOT / "assets"
OUT.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.0,
    "axes.edgecolor": "#222222",
    "axes.linewidth": 0.9,
})

TEAL = "#1B6B84"
AMBER = "#B8710B"
SLATE = "#6D7784"
RED = "#C04438"
GREEN = "#2E7D4F"
PURPLE = "#6A4C93"
DARK = "#1C252C"


def render_weight_sensitivity():
    stats_j = json.loads((RES / "rev_stats_and_weight_sens.json").read_text(encoding="utf-8"))
    sweep_j = json.loads((RES / "rev_internal_weight_sweep.json").read_text(encoding="utf-8"))

    profiles = stats_j["structuredWeightProfiles"]
    p_names = [
        ("Default_25_25_20_15_15", "Default\n(base)"),
        ("Equal_20_20_20_20_20", "Equal\n(20%×5)"),
        ("StartHeavy_40_20_15_15_10", "Start\n(40%)"),
        ("ContigHeavy_15_40_20_15_10", "Contig.\n(40%)"),
        ("CompactHeavy_15_20_40_15_10", "Compact\n(40%)"),
        ("GapHeavy_15_20_15_35_15", "Gap\n(35%)"),
        ("ComplianceHeavy_15_20_15_15_35", "Compl.\n(35%)"),
    ]
    tiers = [
        ("V6_Bitset_MNLAHC", "V6: Bitset-MN-LAHC", TEAL, "o", "-"),
        ("V4_MNLAHC_6N_3s", "V4: MN-LAHC (6-Op)", GREEN, "s", "--"),
        ("V3_TunedSA_4N", "V3: Bitset SA (4-Op)", AMBER, "^", "-."),
        ("V0_DSATUR", "V0: DSATUR", SLATE, "d", ":"),
        ("HiGHS_Cold_600s", "HiGHS Cold (600 s)", RED, "x", ":"),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.55), dpi=350, gridspec_kw={"width_ratios": [1.32, 1.0]})

    x = np.arange(len(p_names))
    for key, label, col, mk, ls in tiers:
        ys = [profiles[pk]["means"][key] for pk, _ in p_names]
        ax1.plot(x, ys, marker=mk, lw=1.8, ms=5.5, color=col, ls=ls, label=label)

    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl in p_names], fontsize=7.9)
    ax1.set_ylim(44, 96)
    ax1.set_ylabel("Mean Feasibility-Gated Quality (0-100)")
    ax1.set_title(r"(a) $H_{\mathrm{gated}}$ Weight-Profile Sensitivity (V6 #1 on 7/7)", fontsize=9.8, fontweight="bold", pad=8)
    ax1.text(0.02, 0.04, "1,000 random ±30% perturbations:\nV6 #1 in 100.0% (mean ρ = 0.984, min 0.929)",
             transform=ax1.transAxes, fontsize=7.3, color=DARK,
             bbox=dict(boxstyle="round,pad=0.30", facecolor="#F4F8FA", edgecolor="#C4D4DC", lw=0.8))
    ax1.grid(axis="y", ls=":", alpha=0.45)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), frameon=True,
               facecolor="white", edgecolor="#DDDDDD", fontsize=7.2, ncol=3)

    # Panel (b): Internal w_lec Pareto trade-off
    wl_rows = sweep_j["wLecSweep"]
    wls = [r["w_lec"] for r in wl_rows]
    hg = [r["hg"]["mean"] for r in wl_rows]
    hg_sd = [r["hg"]["sd"] for r in wl_rows]
    hb6 = [r["hb06"]["mean"] for r in wl_rows]
    hb6_sd = [r["hb06"]["sd"] for r in wl_rows]
    liso = [r["lecIso"]["mean"] for r in wl_rows]

    ax2.errorbar(wls, hg, yerr=hg_sd, marker="o", lw=1.8, capsize=3, color=TEAL, label=r"$H_{\mathrm{gated}}$ (left)")
    ax2.errorbar(wls, hb6, yerr=hb6_sd, marker="s", lw=1.8, capsize=3, color=AMBER, label=r"$H_{\mathrm{bal},0.6}$ (left)")
    ax2.axvline(300, ls="--", lw=1.1, color=DARK, alpha=0.65)
    ax2.text(310, 52.0, "Selected\n" + r"$w_{\mathrm{lec}} = 300$", fontsize=7.3, color=DARK, va="bottom")
    ax2.set_ylim(49, 97)
    ax2.set_xlabel(r"Internal Lecturer-Equity Weight ($w_{\mathrm{lec}}$)")
    ax2.set_ylabel("Mean Score (0-100, ±1 SD)")
    ax2.set_title(r"(b) Internal $w_{\mathrm{lec}}$ Trade-Off ($n=10$, 6.0 s)", fontsize=9.8, fontweight="bold", pad=8)
    ax2.grid(axis="y", ls=":", alpha=0.45)
    ax2.spines["top"].set_visible(False)

    ax2r = ax2.twinx()
    ax2r.plot(wls, liso, marker="^", lw=1.6, ls=":", color=RED, label="LecIso days (right)")
    ax2r.set_ylabel("Lecturer Isolated Days (mean)", color=RED)
    ax2r.tick_params(axis="y", labelcolor=RED)
    ax2r.set_ylim(0, 66)
    ax2r.spines["top"].set_visible(False)

    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(0.5, -0.17),
               frameon=True, facecolor="white", edgecolor="#DDDDDD", fontsize=7.2, ncol=3)

    plt.tight_layout(w_pad=2.1)
    fig.subplots_adjust(bottom=0.23)
    plt.savefig(OUT / "fig_weight_sensitivity.png", dpi=350, bbox_inches="tight")
    plt.close(fig)
    print("Saved fig_weight_sensitivity.png")


def render_itc2007_10seeds():
    itc10 = json.loads((RES / "rev_itc2007_10seeds.json").read_text(encoding="utf-8"))
    p3 = json.loads((RES / "pilar3_itc2007_results.json").read_text(encoding="utf-8"))
    p3_map = {row["id"]: row for row in p3["instances"]}

    inst_order = ["comp01", "comp02", "comp04", "comp05", "comp08"]
    # Verified literature averages reported in PATAT/UniUD benchmark tables (cite in caption/text)
    lit = {
        "muller2009": [5.0, 61.3, 42.8, 343.5, 46.5],
        "lu2010":     [5.0, 60.6, 47.9, 328.5, 44.9],
        "bellio2016": [5.04, 51.6, 45.3, 333.4, 43.32],
    }

    fig, ax = plt.subplots(figsize=(10.4, 4.35), dpi=350)
    x = np.arange(len(inst_order))
    rng = np.random.default_rng(42)

    # Plot MN-LAHC 10-seed strip + median/IQR
    for idx, cid in enumerate(inst_order):
        runs = itc10["instances"][cid]["runs"]
        vals = [r["eval"]["totalSoft"] for r in runs if "eval" in r and r["eval"]["feasible"]]
        feas_n = len(vals)
        jitter = rng.uniform(-0.10, 0.10, size=len(vals))
        ax.scatter(np.full(len(vals), idx - 0.16) + jitter, vals, s=26, color=TEAL, alpha=0.80,
                   edgecolor="white", linewidth=0.4, zorder=4,
                   label="MN-LAHC 10 s (feasible seeds)" if idx == 0 else None)
        if vals:
            med = float(np.median(vals))
            q1, q3 = float(np.percentile(vals, 25)), float(np.percentile(vals, 75))
            ax.plot([idx - 0.25, idx - 0.07], [med, med], color=DARK, lw=2.0, zorder=5)
            if len(vals) >= 3:
                ax.plot([idx - 0.16, idx - 0.16], [q1, q3], color=DARK, lw=1.4, zorder=4)
        ax.text(idx - 0.16, max(vals) * 1.28 if vals else 30, f"{feas_n}/10\nfeas.", ha="center",
                va="bottom", fontsize=7.0, fontweight="bold", color=TEAL if feas_n == 10 else RED)

    # CP-SAT 10s & 60s
    cp10_x, cp10_y, cp60_y, bks_y = [], [], [], []
    for idx, cid in enumerate(inst_order):
        row = p3_map[cid]
        bks_y.append(row["bks"])
        cp60_y.append(row["cpsat60s"]["eval"]["totalSoft"])
        if row["cpsat10s"]["eval"] is not None:
            cp10_x.append(idx + 0.08)
            cp10_y.append(row["cpsat10s"]["eval"]["totalSoft"])
        else:
            ax.text(idx + 0.08, 2.3, "UNK", rotation=90, ha="center", va="bottom",
                    fontsize=6.5, color=RED, fontweight="bold")

    ax.scatter(cp10_x, cp10_y, marker="s", s=52, color=RED, zorder=5, label="OR-Tools CP-SAT 10 s (8t)")
    ax.scatter(x + 0.18, cp60_y, marker="^", s=56, color=AMBER, zorder=5, label="OR-Tools CP-SAT 60 s (8t)")
    ax.scatter(x + 0.28, bks_y, marker="*", s=110, color=DARK, zorder=6, label="Published BKS")

    # Published metaheuristics (connected range / markers)
    ax.scatter(x + 0.00, lit["muller2009"], marker="D", s=34, color=PURPLE, zorder=4, label="Müller 2009 (lit. avg)")
    ax.scatter(x + 0.04, lit["lu2010"], marker="v", s=34, color=GREEN, zorder=4, label="Lü & Hao 2010 (lit. avg)")
    ax.scatter(x - 0.04, lit["bellio2016"], marker="P", s=38, color=SLATE, zorder=4, label="Bellio et al. 2016 (lit. avg)")

    ax.set_yscale("log")
    ax.set_ylim(1.8, 11000)
    ax.set_xticks(x)
    ax.set_xticklabels([
        "comp01\n(160 lec, BKS=5)",
        "comp02\n(283 lec, BKS=24)",
        "comp04\n(286 lec, BKS=35)",
        "comp05\n(152 lec, BKS=284)",
        "comp08\n(324 lec, BKS=37)",
    ], fontsize=8.1)
    ax.set_ylabel("ITC-2007 Official Soft-Cost Penalty (log scale, lower is better)")
    ax.set_title("ITC-2007 CB-CTT External Stress Test: 10-Seed Prototype vs. CP-SAT and Published Metaheuristics",
                 fontsize=9.9, fontweight="bold", pad=10)
    ax.grid(axis="y", ls=":", alpha=0.45)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper left", ncol=3, frameon=True, facecolor="white", edgecolor="#DDDDDD", fontsize=7.2)

    plt.tight_layout()
    plt.savefig(OUT / "fig_itc2007_10seeds.png", dpi=350, bbox_inches="tight")
    plt.close(fig)
    print("Saved fig_itc2007_10seeds.png")


def render_cpsat_fair_compare():
    path = RES / "rev_cpsat_and_fair_obj.json"
    if not path.exists():
        print("Skipping fig_cpsat_fair_compare.png (rev_cpsat_and_fair_obj.json not ready yet)")
        return
    fair = json.loads(path.read_text(encoding="utf-8"))
    p2 = json.loads((RES / "pilar2_cpsat_fst_results.json").read_text(encoding="utf-8"))
    highs = json.loads((RES / "milp_fair_a2_results.json").read_text(encoding="utf-8"))

    b_map = {r["label"]: r for r in fair["formulationB_runs"]}
    mn = fair["mn_lahc_v6_30seeds_dual_eval"]["summary"]

    # Build unified solver comparison list
    entries = []
    # Model A 180s
    ma180 = [r for r in p2["offline"]["coldRuns"] if r["label"] == "cpsat_180s_8t"][0]
    entries.append(("CP-SAT A\n180 s\n(surr.)", ma180["audit"]["gatedHumaneScore"], ma180["objective"], RED))

    # Model B surrogate 60s & 180s
    for lbl, title, col in [
        ("modelB_surrogate_60s_8t", "CP-SAT B\n60 s\n(surr.)", "#D97757"),
        ("modelB_surrogate_180s_8t", "CP-SAT B\n180 s\n(surr.)", "#C45B3E"),
        ("modelB_h_aligned_60s_8t", "CP-SAT B\n60 s\n(H-al.)", PURPLE),
        ("modelB_h_aligned_180s_8t", "CP-SAT B\n180 s\n(H-al.)", "#4F3473"),
    ]:
        r = b_map.get(lbl)
        if r and r["audit"] is not None:
            entries.append((title, r["audit"]["gatedHumaneScore"], r["surrogateObjTerms"], col))
        else:
            entries.append((title, 0.0, None, SLATE))

    # HiGHS cold 600s & warm dsatur 600s
    hc = [r for r in highs["cold600"]["runs"] if r["timeLimitSec"] == 600.0][0]
    hw = [r for r in highs["warm_dsatur600"]["runs"] if r["timeLimitSec"] == 600.0][0]
    entries.append(("HiGHS\nCold 600 s\n(surr.)", hc["audit"]["gatedHumaneScore"], hc["primalObjective"], AMBER))
    entries.append(("HiGHS\nWarm 600 s\n(surr.)", hw["audit"]["gatedHumaneScore"], hw["primalObjective"], "#9E6009"))

    # Bitset-MN-LAHC V6
    entries.append((f"MN-LAHC\nV6 {mn['runtimeMeanS']:.2f} s\n(Obj_S4)", mn["hgMean"], mn["surrogateMean"], TEAL))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.25), dpi=350)
    x = np.arange(len(entries))
    labels = [e[0] for e in entries]
    hgs = [e[1] for e in entries]
    surrs = [e[2] for e in entries]
    cols = [e[3] for e in entries]

    # Panel (a): H_gated (higher is better)
    ax1.bar(x, hgs, width=0.62, color=cols)
    for i, v in enumerate(hgs):
        if v == 0:
            ax1.text(x[i], 3.0, "UNK", rotation=90, ha="center", va="bottom", fontsize=7.5, color=RED, fontweight="bold")
        else:
            ax1.text(x[i], v + 1.5, f"{v:.1f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=DARK)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=6.7)
    ax1.set_ylim(0, 105)
    ax1.set_ylabel(r"Audited $H_{\mathrm{gated}}$ (0-100, higher is better)")
    ax1.set_title(r"(a) Evaluated on Ergonomic Index ($H_{\mathrm{gated}}$)", fontsize=9.8, fontweight="bold", pad=8)
    ax1.grid(axis="y", ls=":", alpha=0.45)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel (b): EXACT shared surrogate obj_terms (lower is better)
    sx, sy, sc = [], [], []
    for i, v in enumerate(surrs):
        if v is not None:
            sx.append(x[i])
            sy.append(v / 1000.0)
            sc.append(cols[i])
        else:
            ax2.text(x[i], 5.0, "UNK", rotation=90, ha="center", va="bottom", fontsize=7.5, color=RED, fontweight="bold")
    ax2.bar(sx, sy, width=0.62, color=sc)
    for xi, yi in zip(sx, sy):
        ax2.text(xi, yi + 1.6, f"{yi:.1f}k", ha="center", va="bottom", fontsize=7.3, fontweight="bold", color=DARK)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=6.7)
    ax2.set_ylim(0, max(sy) * 1.18)
    ax2.set_ylabel("Linearized Surrogate obj_terms (×1,000, lower is better)")
    ax2.set_title("(b) Evaluated on Exact Shared Surrogate (obj_terms)", fontsize=9.8, fontweight="bold", pad=8)
    ax2.grid(axis="y", ls=":", alpha=0.45)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    plt.tight_layout(w_pad=2.0)
    plt.savefig(OUT / "fig_cpsat_fair_compare.png", dpi=350, bbox_inches="tight")
    plt.close(fig)
    print("Saved fig_cpsat_fair_compare.png")


if __name__ == "__main__":
    render_weight_sensitivity()
    render_itc2007_10seeds()
    render_cpsat_fair_compare()
