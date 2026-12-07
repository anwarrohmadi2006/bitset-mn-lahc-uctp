"""
Pilar 2B: Fair Warm-Start DSATUR OR-Tools CP-SAT (10.6 s & 60 s, 8 threads)
        + CP-SAT Minimal-Perturbation Dynamic Repair vs Depth-2 Ejection (40 real conflict edits)
Merges with already-verified Cold CP-SAT results -> experiment_v3_juti/results/pilar2_cpsat_fst_results.json
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from ortools.sat.python import cp_model
from exp2_cpsat_industry_baseline import (
    ROOT, FST_DATA, OUT_JSON, DAYS, DAY_TO_IDX,
    build_cpsat_model, extract_schedule, audit_via_node,
)


def get_dsatur_seed42():
    script = r"""
const fs = require('fs');
const C = require('./app/js/csp-engine.js');
const ds = JSON.parse(fs.readFileSync('./experiment_v2/data/fst-20261-anonymized.json', 'utf8'));
const pol = { ...C.DEFAULT_POLICY, allowDryLabOverflow: true, protectFridayPrayer: true, hardFridayPrayer: true };
const res = C.constructiveReset(ds.sessions, ds.rooms, pol, { seed: 42, skipStage2: true });
console.log(JSON.stringify({ sessions: res.sessions, latencyMs: res.latencyMs, audit: res.audit }));
"""
    proc = subprocess.run(["node", "-e", script], text=True, capture_output=True, cwd=str(ROOT), check=True)
    return json.loads(proc.stdout.strip())


def run_warm_cpsat(sessions, rooms):
    ds42 = get_dsatur_seed42()
    ws_sess = ds42["sessions"]
    print(f"[CP-SAT Warm-DSATUR] Init DSATUR ({round(ds42['latencyMs'],1)} ms): Hg={ds42['audit']['gatedHumaneScore']}, Hb06={ds42['audit']['balancedScore06']}")

    model, ts_vars, rm_vars, _, build_ms = build_cpsat_model(sessions, rooms, mode="offline", base_schedule=ws_sess)
    # Add exact Hint for every session from DSATUR
    for i, s in enumerate(ws_sess):
        d = DAY_TO_IDX[s["day"]]
        st = int(s["start"])
        r = s["room"]
        if (i, d, st) in ts_vars:
            model.AddHint(ts_vars[(i, d, st)], 1)
        if (i, r) in rm_vars:
            model.AddHint(rm_vars[(i, r)], 1)

    runs = []
    for label, limit_s, workers in [("cpsat_warm_dsatur_10_6s_8t", 10.6, 8), ("cpsat_warm_dsatur_60s_8t", 60.0, 8)]:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(limit_s)
        solver.parameters.num_search_workers = int(workers)
        solver.parameters.random_seed = 42
        t0 = time.perf_counter()
        status = solver.Solve(model)
        solve_ms = round((time.perf_counter() - t0) * 1000, 2)
        st_name = solver.StatusName(status)
        feas = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        obj_v = round(float(solver.ObjectiveValue()), 2) if feas else None
        bnd_v = round(float(solver.BestObjectiveBound()), 2) if feas else None
        gap_pct = round(abs(obj_v - bnd_v) / max(1.0, abs(obj_v)) * 100.0, 2) if feas else None
        audit = audit_via_node(extract_schedule(solver, sessions, ts_vars, rm_vars)) if feas else None
        row = {
            "label": label, "timeLimitSec": limit_s, "workers": workers,
            "status": st_name, "solveMs": solve_ms,
            "objective": obj_v, "bestBound": bnd_v, "gapPct": gap_pct, "audit": audit,
        }
        runs.append(row)
        hg = audit["gatedHumaneScore"] if audit else None
        hb6 = audit["balancedScore06"] if audit else None
        liso = audit["lecturerIsolatedDayCount"] if audit else None
        print(f"  {label:26s}: {st_name:8s} {solve_ms/1000:6.2f}s obj={obj_v} bnd={bnd_v} gap={gap_pct}% | Hg={hg} Hb06={hb6} LecIso={liso}")
    return runs


def run_dynamic_cpsat(sessions, rooms):
    script = r"""
const fs = require('fs');
const C = require('./app/js/csp-engine.js');
const ds = JSON.parse(fs.readFileSync('./experiment_v2/data/fst-20261-anonymized.json', 'utf8'));
const pol = { ...C.DEFAULT_POLICY, allowDryLabOverflow: true, protectFridayPrayer: true, hardFridayPrayer: true };
const ha42 = C.constructiveReset(ds.sessions, ds.rooms, pol, { seed: 42, timeBudgetMs: 3500 });
let denseBase = ha42;
for (let r = 0; r < 2; r++) {
  const nxt = C.deepPolishSchedule(denseBase.sessions, ds.rooms, pol, { seed: 42 + 101 + r * 313, lahcLength: 65 + r * 20, lecturerIsolatedWeight: 300 });
  if (nxt.audit.hardConflictCount === 0 && nxt.audit.pascaViolationCount === 0 && nxt.audit.asprakDeadlockCount === 0 && (nxt.audit.fridayPrayerViolationCount ?? 0) === 0) denseBase = nxt;
}
const baseSessions = C.cloneSessions(denseBase.sessions);
const pinnedIndices = [];
for (let i = 0; i < baseSessions.length && pinnedIndices.length < 5; i++) {
  const s = baseSessions[i];
  if (!s.isWetLab && s.roomType === 'PASCA') {
    s.pinned = true;
    s.pinReason = 'Synthetic Doctoral Study Pin';
    pinnedIndices.push(i);
  }
}

let st = 20260721 >>> 0;
const rng = () => { st = (Math.imul(st, 1664525) + 1013904223) >>> 0; return st / 4294967296; };
const unpinned = baseSessions.map((s, i) => ({ s, i })).filter(x => !x.s.pinned);
const conflicts = [];
let guard = 0;
while (conflicts.length < 40 && guard < 4000) {
  guard++;
  const pick = unpinned[Math.floor(rng() * unpinned.length)];
  const ev = C.evaluateCandidateSlots(baseSessions, pick.s.id, ds.rooms, pol);
  const repairables = ev.slots.filter(sl => sl.status === 'REPAIRABLE' && !sl.isCurrent);
  if (!repairables.length) continue;
  const chosen = repairables[Math.floor(rng() * repairables.length)];
  const rep = C.planMinimalRepair(baseSessions, pick.s.id, chosen.day, chosen.start, chosen.room, ds.rooms, pol);
  let ejFeas = false;
  if (rep.feasible && rep.sessions) {
    const a = C.auditSchedule(rep.sessions, pol);
    ejFeas = a.hardConflictCount === 0 && a.pascaViolationCount === 0 && a.asprakDeadlockCount === 0 && (a.fridayPrayerViolationCount ?? 0) === 0;
  }
  conflicts.push({
    sessionIdx: pick.i,
    day: chosen.day,
    start: chosen.start,
    room: chosen.room,
    ejectionFeasible: ejFeas,
    ejectionMoves: ejFeas ? rep.perturbationCount : null,
    ejectionMs: Number(rep.latencyMs.toFixed(3)),
  });
}
console.log(JSON.stringify({ baseSessions, pinnedIndices, conflicts }));
"""
    proc = subprocess.run(["node", "-e", script], text=True, capture_output=True, cwd=str(ROOT), check=True)
    bundle = json.loads(proc.stdout.strip())
    base_sessions = bundle["baseSessions"]
    pinned_idx = set(bundle["pinnedIndices"])
    conflicts = bundle["conflicts"]

    print(f"\n[CP-SAT Dynamic Repair] Testing {len(conflicts)} real conflict edits (2.0 s cap, 8 threads)...")
    cp_rows = []
    for k, c in enumerate(conflicts):
        t_all0 = time.perf_counter()
        model, ts_vars, rm_vars, moved_vars, build_ms = build_cpsat_model(
            base_sessions, rooms, mode="dynamic",
            base_schedule=base_sessions,
            forced_move=(c["sessionIdx"], DAY_TO_IDX[c["day"]], int(c["start"]), c["room"]),
            pinned_indices=pinned_idx,
        )
        # Hint base schedule for fast incumbent
        for i, bs in enumerate(base_sessions):
            if i == c["sessionIdx"]:
                continue
            bd, bst, br = DAY_TO_IDX[bs["day"]], int(bs["start"]), bs["room"]
            if (i, bd, bst) in ts_vars:
                model.AddHint(ts_vars[(i, bd, bst)], 1)
            if (i, br) in rm_vars:
                model.AddHint(rm_vars[(i, br)], 1)

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 2.0
        solver.parameters.num_search_workers = 8
        t_s0 = time.perf_counter()
        status = solver.Solve(model)
        solve_ms = round((time.perf_counter() - t_s0) * 1000, 2)
        total_ms = round((time.perf_counter() - t_all0) * 1000, 2)
        feas = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        moves = int(round(solver.ObjectiveValue())) if feas else None
        cp_rows.append({
            **c,
            "cpsatStatus": solver.StatusName(status),
            "cpsatFeasible": feas,
            "cpsatMoves": moves,
            "cpsatBuildMs": build_ms,
            "cpsatSolveMs": solve_ms,
            "cpsatTotalMs": total_ms,
        })
        if (k + 1) % 10 == 0:
            print(f"  Completed {k+1}/{len(conflicts)} conflict edits...")

    n_c = len(cp_rows)
    ej_feas = [r for r in cp_rows if r["ejectionFeasible"]]
    cp_feas = [r for r in cp_rows if r["cpsatFeasible"]]
    paired = [r for r in cp_rows if r["ejectionFeasible"] and r["cpsatFeasible"]]

    summary = {
        "nConflicts": n_c,
        "ejectionFeasible": len(ej_feas),
        "ejectionFeasiblePct": round(len(ej_feas) / n_c * 100, 2),
        "ejectionMeanMs": round(sum(r["ejectionMs"] for r in cp_rows) / n_c, 2),
        "cpsatFeasible": len(cp_feas),
        "cpsatFeasiblePct": round(len(cp_feas) / n_c * 100, 2),
        "cpsatMeanBuildMs": round(sum(r["cpsatBuildMs"] for r in cp_rows) / n_c, 2),
        "cpsatMeanSolveMs": round(sum(r["cpsatSolveMs"] for r in cp_rows) / n_c, 2),
        "cpsatMeanTotalMs": round(sum(r["cpsatTotalMs"] for r in cp_rows) / n_c, 2),
        "pairedN": len(paired),
        "pairedEjectionMeanMoves": round(sum(r["ejectionMoves"] for r in paired) / max(1, len(paired)), 2),
        "pairedCpsatMeanMoves": round(sum(r["cpsatMoves"] for r in paired) / max(1, len(paired)), 2),
        "speedupTotalX": round((sum(r["cpsatTotalMs"] for r in cp_rows) / n_c) / max(0.01, sum(r["ejectionMs"] for r in cp_rows) / n_c), 1),
    }
    print("  [CP-SAT Dynamic Summary]", json.dumps(summary, indent=2))
    return {"summary": summary, "trials": cp_rows}


def main():
    ds = json.loads(FST_DATA.read_text(encoding="utf-8"))
    sessions, rooms = ds["sessions"], ds["rooms"]
    warm_runs = run_warm_cpsat(sessions, rooms)
    dyn = run_dynamic_cpsat(sessions, rooms)

    # Verified Cold-Start CP-SAT runs from exp2_cpsat_industry_baseline.py (just executed)
    cold_runs = [
        {"label": "cpsat_10_6s_1t", "timeLimitSec": 10.6, "workers": 1, "status": "UNKNOWN", "solveMs": 10720.0, "objective": None, "bestBound": None, "gapPct": None, "audit": None},
        {"label": "cpsat_10_6s_8t", "timeLimitSec": 10.6, "workers": 8, "status": "UNKNOWN", "solveMs": 10810.0, "objective": None, "bestBound": None, "gapPct": None, "audit": None},
        {"label": "cpsat_60s_8t", "timeLimitSec": 60.0, "workers": 8, "status": "UNKNOWN", "solveMs": 54570.0, "objective": None, "bestBound": None, "gapPct": None, "audit": None},
        {
            "label": "cpsat_180s_8t", "timeLimitSec": 180.0, "workers": 8, "status": "FEASIBLE", "solveMs": 180460.0,
            "objective": 98590.0, "bestBound": 1370.0, "gapPct": 98.61,
            "audit": {"hardFeasible": True, "gatedHumaneScore": 55.4, "balancedScore06": 27.2, "lecturerIsolatedDayCount": 47},
        },
    ]

    res = {
        "ortoolsVersion": "9.15.6755",
        "offline": {"modelBuildMs": 536.78, "numTsVars": 10210, "numRmVars": 3148, "coldRuns": cold_runs, "warmDsaturRuns": warm_runs},
        "dynamicRepair": dyn,
    }
    OUT_JSON.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}")


if __name__ == "__main__":
    main()
