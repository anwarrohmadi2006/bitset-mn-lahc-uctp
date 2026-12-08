import json
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(REPO_ROOT, 'assets')
os.makedirs(ASSETS_DIR, exist_ok=True)

plt.rcParams.update({
    'font.family': 'DejaVu Sans',
    'font.size': 9.5,
    'axes.edgecolor': '#222222',
    'axes.linewidth': 0.9,
})

TEAL = '#1B6B84'
AMBER = '#B8710B'
SLATE = '#7F8896'
RED = '#C04438'
DARK = '#1C252C'
LIGHT_BG = '#EBF3F6'
BORDER_TEAL = '#1B6B84'
BORDER_GRAY = '#55606A'

# ==============================================================================
# 1. fig1_architecture.png (Clean lean Bitset-MN-LAHC architecture, no Stage 3-4)
# ==============================================================================
def render_fig1():
    fig, ax = plt.subplots(figsize=(11.0, 5.2), dpi=350)
    ax.set_xlim(0, 11.0)
    ax.set_ylim(0, 5.2)
    ax.axis('off')

    def rbox(x, y, w, h, title, body, fc='white', ec=BORDER_GRAY, lw=1.3, ls='-', title_color=DARK, title_size=9.5, body_size=8.0):
        box = patches.FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.04,rounding_size=0.14",
            facecolor=fc, edgecolor=ec, linewidth=lw, linestyle=ls
        )
        ax.add_patch(box)
        if body:
            ax.text(x + w/2, y + h - 0.28, title, ha='center', va='top', fontsize=title_size, fontweight='bold', color=title_color)
            ax.text(x + w/2, y + h/2 - 0.14, body, ha='center', va='center', fontsize=body_size, color='#2F3840', linespacing=1.35)
        else:
            ax.text(x + 0.18, y + h - 0.22, title, ha='left', va='top', fontsize=title_size, fontweight='bold', color=title_color)

    # Outer containers
    rbox(0.18, 0.18, 7.65, 4.82,
         "Client-Side Browser Runtime (Zero-Server Web Worker Execution)", "",
         fc='#F5F9FB', ec=BORDER_TEAL, lw=1.6, title_color=TEAL, title_size=10.0)
    rbox(8.15, 0.18, 2.67, 4.82,
         "Edge Persistence (D1)", "",
         fc='#FAFAFB', ec=BORDER_GRAY, lw=1.4, ls='--', title_color=DARK, title_size=10.0)

    # Top row inside client
    rbox(0.42, 3.38, 3.15, 1.08,
         "Local Workbook I/O (SheetJS)",
         "Import Institutional .xlsx (280 + 12)\nNormalize & Export SIAKAD Format\nClient-Side Data Privacy",
         fc='white', ec=BORDER_GRAY, lw=1.2)
    rbox(3.98, 3.38, 3.60, 1.08,
         "Administrative Workbench UI",
         "Rooms, Classes, Lecturers, Wet Labs\nFriday 11:30-13:00 Slot Clearing\nInteractive Edit & Undo/Redo",
         fc='white', ec=BORDER_TEAL, lw=1.3)

    # Solver container
    rbox(0.42, 0.36, 7.16, 2.68,
         "Proposed Client-Side Dynamic CSP Solver (319 KB TypeScript, 160-Bit SWAR BitmaskIndex)", "",
         fc=LIGHT_BG, ec=BORDER_TEAL, lw=1.3, title_color=TEAL, title_size=9.2)

    # Solver core pipeline boxes (3 clean modules: Bitset+DSATUR -> MN-LAHC -> Obj_S4)
    rbox(0.62, 1.62, 2.15, 1.02,
         "1. Start-Floor DSATUR",
         "Hardest-First Ordering\nStart Floor (>= 08:40)\nWet-Lab Asprak Stagger",
         fc='white', ec=BORDER_TEAL, lw=1.2, title_size=8.6, body_size=7.6)
    rbox(3.00, 1.62, 2.18, 1.02,
         "2. 6-Neigh. MN-LAHC",
         "LAHC History (L = 65)\n2 General + 4 Ergonomic Ops\nGeometric SA Reheating",
         fc='white', ec=BORDER_TEAL, lw=1.2, title_size=8.6, body_size=7.6)
    rbox(5.40, 1.62, 2.00, 1.02,
         "3. Objective Alignment",
         "Obj_S4 Acceptance\nNormalized Equity = 0.30\n160-Bit O(1) Clash Check",
         fc='white', ec=BORDER_TEAL, lw=1.2, title_size=8.6, body_size=7.6)

    # Bottom row inside solver
    rbox(0.62, 0.52, 3.32, 0.88,
         "Online Minimal-Perturbation Repair",
         "Depth-2 Ejection Chain + Bounded Warm-Start\n10.67 ms Mean, 1.63 Moves, 93.3% (98.3% Comb.)",
         fc='white', ec=AMBER, lw=1.4, title_size=8.6, body_size=7.6)
    rbox(4.14, 0.52, 3.26, 0.88,
         "Mandatory Hard-Constraint Auditor",
         "auditSchedule Gate: Clash, Pasca, Asprak,\nFriday Prayer (11:30-13:00), Pin Integrity",
         fc='white', ec=BORDER_GRAY, lw=1.2, title_size=8.6, body_size=7.6)

    # Edge Persistence column
    rbox(8.35, 3.38, 2.27, 1.08,
         "Cloudflare Worker API",
         "Bearer Token Write Auth\nStrict Origin CORS\nOCC Version Check (409)",
         fc='white', ec=BORDER_GRAY, lw=1.2, title_size=8.8, body_size=7.6)
    rbox(8.35, 1.88, 2.27, 1.08,
         "Cloudflare D1 (SQLite)",
         "saved_schedules Table\nversion INTEGER (OCC)\nAtomic Batch Writes",
         fc='white', ec=BORDER_GRAY, lw=1.2, title_size=8.8, body_size=7.6)
    rbox(8.35, 0.42, 2.27, 1.02,
         "Cross-Device Sync",
         "Client Paint + D1 Restore\nAudit Verification on Load",
         fc='white', ec=BORDER_GRAY, lw=1.2, title_size=8.8, body_size=7.6)

    # Arrows
    akw = dict(arrowstyle='->', color='#2F3840', lw=1.2, mutation_scale=11)
    ax.annotate('', xy=(3.96, 3.92), xytext=(3.59, 3.92), arrowprops=akw)
    ax.annotate('', xy=(8.33, 3.92), xytext=(7.60, 3.92), arrowprops=akw)
    ax.text(7.97, 4.04, 'HTTPS', ha='center', va='bottom', fontsize=7.2, color='#444',
            bbox=dict(facecolor='white', edgecolor='none', pad=1.0))
    ax.annotate('', xy=(5.45, 3.36), xytext=(5.45, 3.06), arrowprops=akw)
    ax.annotate('', xy=(5.95, 3.06), xytext=(5.95, 3.36), arrowprops=akw)
    ax.annotate('', xy=(2.98, 2.13), xytext=(2.79, 2.13), arrowprops=akw)
    ax.annotate('', xy=(5.38, 2.13), xytext=(5.20, 2.13), arrowprops=akw)
    ax.annotate('', xy=(9.48, 2.98), xytext=(9.48, 3.36), arrowprops=akw)
    ax.annotate('', xy=(9.48, 1.46), xytext=(9.48, 1.86), arrowprops=akw)

    plt.tight_layout(pad=0.2)
    plt.savefig(os.path.join(ASSETS_DIR, 'fig1_architecture.png'), dpi=350, bbox_inches='tight')
    plt.close(fig)

# ==============================================================================
# 2. fig_csp_scaling_and_cpsat.png (Experiment 1 & Experiment 3 — NO Stage-4!)
# ==============================================================================
def render_fig2():
    p1 = json.load(open(os.path.join(REPO_ROOT, 'results', 'pilar1_classical_csp_scaling.json'), encoding='utf-8'))

    ns = ['N=6', 'N=10', 'N=20', 'N=30', 'N=50', 'N=100', 'N=280']
    bt_ms, mrv_ms, mac_ms = [], [], []

    mini_map = {r['mode']: r['elapsedMs'] for r in p1['mini6']}
    bt_ms.append(mini_map['BT_Basic'])
    mrv_ms.append(mini_map['BT_MRV_LCV'])
    mac_ms.append(mini_map['BT_MAC'])

    for row in p1['fstScaling']:
        rmap = {r['mode']: r['elapsedMs'] for r in row['runs']}
        bt_ms.append(rmap['BT_Basic'])
        mrv_ms.append(min(15000.0, rmap['BT_MRV_LCV']))
        mac_ms.append(min(15000.0, rmap['BT_MAC']))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.0), dpi=350)

    x = np.arange(len(ns))
    ax1.plot(x, mac_ms, marker='o', lw=1.8, color=RED, label='BT + MAC (AC-3)')
    ax1.plot(x, mrv_ms, marker='s', lw=1.8, ls='--', color=AMBER, label='BT + MRV + LCV')
    ax1.plot(x, bt_ms, marker='^', lw=1.8, color=TEAL, label='Basic BT (feasibility only)')
    ax1.axhline(15000, ls=':', lw=1.2, color=RED)
    ax1.text(3.0, 21000, '15 s Time Limit (MRV & MAC timeout at N >= 50)',
             color=RED, fontsize=8.0, fontweight='bold', ha='center')
    ax1.set_yscale('log')
    ax1.set_ylim(0.06, 45000)
    ax1.set_xticks(x)
    ax1.set_xticklabels(ns, fontsize=8.5)
    ax1.set_ylabel('Wall-Clock Time (ms, log scale)', fontsize=9.2)
    ax1.set_title('(a) Experiment 1: Classical CSP Scalability', fontsize=10.0, fontweight='bold', pad=8)
    ax1.grid(axis='y', ls=':', alpha=0.45)
    ax1.spines['top'].set_visible(False)
    ax1.spines['right'].set_visible(False)
    ax1.legend(loc='lower right', frameon=False, fontsize=8.0)

    # Panel (b): Exact Solvers vs. Client-Side Bitset-MN-LAHC (7 bars, NO Stage-4!)
    labels = [
        'CP-SAT\n10.6 s',
        'CP-SAT\n60 s',
        'CP-SAT\n180 s',
        'HiGHS\nCold 600s',
        'HiGHS\nWarm 600s',
        'V3: Bitset\nSA+Reheat',
        'V6: Bitset-\nMN-LAHC'
    ]
    h_gated = [0.0, 0.0, 55.4, 67.7, 67.0, 77.2, 89.3]
    h_bal06 = [0.0, 0.0, 27.2, 50.9, 52.0, 60.3, 78.1]

    xb = np.arange(len(labels))
    w = 0.36
    b1 = ax2.bar(xb - w/2, h_gated, w, color=TEAL, label=r'$H_{\mathrm{gated}}$')
    b2 = ax2.bar(xb + w/2, h_bal06, w, color=AMBER, label=r'$H_{\mathrm{bal},0.6}$ (not directly opt.)')

    for i in range(len(labels)):
        if h_gated[i] == 0:
            ax2.text(xb[i], 3.0, 'UNKNOWN', rotation=90, ha='center', va='bottom',
                     fontsize=7.5, fontweight='bold', color=RED)
        else:
            ax2.text(xb[i] - w/2, h_gated[i] + 1.5, f'{h_gated[i]:.1f}', ha='center', va='bottom',
                     fontsize=7.5, fontweight='bold', color=TEAL)
            ax2.text(xb[i] + w/2, h_bal06[i] + 1.5, f'{h_bal06[i]:.1f}', ha='center', va='bottom',
                     fontsize=7.5, fontweight='bold', color=AMBER)

    ax2.set_ylim(0, 108)
    ax2.set_xticks(xb)
    ax2.set_xticklabels(labels, fontsize=7.8)
    ax2.set_ylabel('Audited Quality Score (0-100)', fontsize=9.2)
    ax2.set_title('(b) Experiment 3: Exact Solvers vs. Bitset-MN-LAHC', fontsize=10.0, fontweight='bold', pad=8)
    ax2.grid(axis='y', ls=':', alpha=0.45)
    ax2.spines['top'].set_visible(False)
    ax2.spines['right'].set_visible(False)
    ax2.legend(loc='upper left', frameon=False, fontsize=8.0)

    plt.tight_layout(w_pad=2.2)
    plt.savefig(os.path.join(ASSETS_DIR, 'fig_csp_scaling_and_cpsat.png'), dpi=350, bbox_inches='tight')
    plt.close(fig)

# ==============================================================================
# 3. fig_ablation_ladder.png (Experiment 2 V0-V6 & Experiment 3 Online Repair)
# ==============================================================================
def render_fig3():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.1), dpi=350, gridspec_kw={'width_ratios': [1.45, 1.0]})

    v_labels = [
        'V0\nDSATUR',
        'V1\nLinear-Scan\nLAHC',
        'V2\nBitset SA\n(2 Neigh.)',
        'V3\nBitset SA\n+Reheat',
        'V4\nMN-LAHC\n(6 Neigh.)',
        'V5\n+Equity\n(w_lec=300)',
        'V6\nBitset-\nMN-LAHC'
    ]
    hg = [68.1, 68.5, 76.9, 77.2, 86.5, 86.3, 89.3]
    hb = [42.6, 42.5, 60.8, 60.3, 70.4, 75.4, 78.1]

    x = np.arange(len(v_labels))
    w = 0.37
    ax1.bar(x - w/2, hg, w, color=TEAL, label=r'$H_{\mathrm{gated}}$')
    ax1.bar(x + w/2, hb, w, color=AMBER, label=r'$H_{\mathrm{bal},0.6}$ (not directly opt.)')
    for i in range(len(v_labels)):
        ax1.text(x[i] - w/2, hg[i] + 1.5, f'{hg[i]:.1f}', ha='center', va='bottom',
                 fontsize=7.6, fontweight='bold', color=TEAL)
        ax1.text(x[i] + w/2, hb[i] + 1.5, f'{hb[i]:.1f}', ha='center', va='bottom',
                 fontsize=7.6, fontweight='bold', color=AMBER)

    ax1.set_ylim(0, 108)
    ax1.set_xticks(x)
    ax1.set_xticklabels(v_labels, fontsize=7.6)
    ax1.set_ylabel('Audited Quality Score (0-100)', fontsize=9.2)
    ax1.set_title('(a) Experiment 2: Incremental Ablation (V0 to V6)', fontsize=10.0, fontweight='bold', pad=8)
    ax1.grid(axis='y', ls=':', alpha=0.45)
    ax1.spines['top'].set_visible(False)
    ax1.spines['right'].set_visible(False)
    ax1.legend(loc='upper left', frameon=False, fontsize=8.0)

    # Panel (b): Online Repair Latency
    r_labels = [
        'Depth-2\nEjection\n(93.3%)',
        'Bounded\nWarm-Start\n(96.1%)',
        'Static Full\nRe-opt.\n(100%)',
        'OR-Tools\nCP-SAT MPP\n(0% at 2 s)'
    ]
    r_ms = [10.67, 158.9, 1231.0, 2658.0]
    r_colors = [TEAL, AMBER, SLATE, RED]
    xr = np.arange(len(r_labels))
    ax2.bar(xr, r_ms, width=0.52, color=r_colors)
    for i, val in enumerate(r_ms):
        txt = f'{val:.1f} ms' if val < 1000 else f'{int(round(val))} ms'
        ax2.text(xr[i], val * 1.22, txt, ha='center', va='bottom', fontsize=8.0, fontweight='bold', color=DARK)

    ax2.set_yscale('log')
    ax2.set_ylim(1, 18000)
    ax2.set_xticks(xr)
    ax2.set_xticklabels(r_labels, fontsize=7.8)
    ax2.set_ylabel('Mean Repair Latency (ms, log scale)', fontsize=9.2)
    ax2.set_title('(b) Experiment 3: Online Repair Latency', fontsize=10.0, fontweight='bold', pad=8)
    ax2.grid(axis='y', ls=':', alpha=0.45)
    ax2.spines['top'].set_visible(False)
    ax2.spines['right'].set_visible(False)

    plt.tight_layout(w_pad=2.2)
    plt.savefig(os.path.join(ASSETS_DIR, 'fig_ablation_ladder.png'), dpi=350, bbox_inches='tight')
    plt.close(fig)

if __name__ == '__main__':
    render_fig1()
    render_fig2()
    render_fig3()
    print('RENDERED_ALL_3_FIGURES_350DPI')
