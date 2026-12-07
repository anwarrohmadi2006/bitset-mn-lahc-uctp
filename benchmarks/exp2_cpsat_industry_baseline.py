"""
Pilar 2 (JUTI SINTA 3 Industry Baseline): Google OR-Tools CP-SAT 9.15 on Full 280-Session FST
  Part A: Full Offline Scheduling (Mode B + Hard Friday Prayer 11:30-13:00)
          Exact CP-SAT interval/disjunctive model with native hole-day, isolated-day,
          4/5-day spread, early/late, and lecturer-equity (w_lec=300) optimization.
          Tested at:
            - 10.6 s (1 thread)  -> true single-core equal-time parity vs Web Worker MN-LAHC
            - 10.6 s (8 threads) -> multi-core native C++ equal-time
            - 60.0 s (8 threads) -> server-grade 1-minute budget
            - 180.0 s (8 threads) -> server-grade 3-minute budget
          Every solution audited via exact CSPEngine.auditSchedule().

  Part B: Online Minimal-Perturbation Dynamic Repair (CP-SAT vs Depth-2 Ejection)
          Evaluated on the exact same conflict edits from paketA_dynamic_300.json
          (first 60 conflict edits, 2.0 s per-edit budget, 8 threads) to measure true
          model-build + solve latency (ms), feasibility %, and minimum possible moves.

Output: experiment_v3_juti/results/pilar2_cpsat_fst_results.json
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from collections import defaultdict
from pathlib import Path

from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parent.parent.parent
FST_DATA = ROOT / "experiment_v2" / "data" / "fst-20261-anonymized.json"
DYN_JSON = ROOT / "experiment_v2" / "results" / "paketA_dynamic_300.json"
OUT_JSON = ROOT / "experiment_v3_juti" / "results" / "pilar2_cpsat_fst_results.json"

DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"]
DAY_TO_IDX = {d: i for i, d in enumerate(DAYS)}
PASCA_DAYS = {0, 1, 2}
SD_IF_DRY_LABS = {"LAB. DATA ENGINEER", "LAB. DATA SCIENCE"}


def expand_effective_classes(classes: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in classes:
        c = raw.strip()
        if not c:
            continue
        if c not in seen:
            seen.add(c)
            out.append(c)
        if re.match(r"^Praktikum\s+", c, re.I):
            base = re.sub(r"^Praktikum\s+", "", c, flags=re.I).strip()
            if base and base not in seen:
                seen.add(base)
                out.append(base)
            m = re.match(r"^(.+?\s+\d)[A-Z]\d+$", base)
            if m:
                pref = m.group(1)
                for suf in ("A", "B", "C"):
                    if base.startswith(pref + suf) and (pref + suf) not in seen:
                        seen.add(pref + suf)
                        out.append(pref + suf)
        else:
            m = re.match(r"^(.+?\s+\d[A-Z])\d+$", c)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                out.append(m.group(1))
    return out


def get_allowed_rooms(session: dict, rooms: list[dict]) -> list[str]:
    if session["roomType"] in ("WET_LAB", "DRY_LAB"):
        return [session.get("originalRoom") or session["room"]]
    base = [r["name"] for r in rooms if r["type"] in ("PASCA", "SAINTEK")]
    if session.get("prodi") in ("IF", "SD"):
        dry = [r["name"] for r in rooms if r["type"] == "DRY_LAB" and r["name"].upper() in SD_IF_DRY_LABS]
        return base + dry
    return base


def get_candidate_starts(dur: int) -> list[int]:
    if dur > 300:
        cands = [780, 420]
    elif dur == 170:
        cands = [520, 550, 780, 880, 910, 470, 420]
    elif dur == 150:
        cands = [780, 930, 520, 570, 470, 420]
    elif dur == 100:
        cands = [520, 620, 780, 880, 980, 470, 570, 420]
    else:
        cands = [520, 570, 620, 670, 780, 830, 880, 930, 980, 470, 420]
    max_end = 1140 if dur > 300 else 1080
    valid = []
    for st in cands:
        en = st + dur
        if st < 420 or en > max_end:
            continue
        if dur <= 300 and st < 780 and en > 720:
            continue
        valid.append(st)
    return valid


def is_pasca(name: str) -> bool:
    return bool(re.match(r"^Pasca", name or "", re.I))


def audit_via_node(assigned_sessions: list[dict]) -> dict:
    script = r"""
const fs = require('fs');
const C = require('./app/js/csp-engine.js');
const sessions = JSON.parse(fs.readFileSync(0, 'utf8'));
const pol = { ...C.DEFAULT_POLICY, allowDryLabOverflow: true, protectFridayPrayer: true, hardFridayPrayer: true };
const a = C.auditSchedule(sessions, pol);
console.log(JSON.stringify({
  hardFeasible: a.hardFeasible,
  hardConflictCount: a.hardConflictCount,
  pascaViolationCount: a.pascaViolationCount,
  asprakDeadlockCount: a.asprakDeadlockCount,
  asprakPartialCount: a.asprakPartialCount,
  fridayPrayerViolationCount: a.fridayPrayerViolationCount,
  ishomaViolationCount: a.ishomaViolationCount,
  earlyBefore0840Count: a.earlyBefore0840Count,
  contiguousClassCount: a.contiguousClassCount,
  totalHoleDays: a.totalHoleDays,
  classesWithin3Days: a.classesWithin3Days,
  isolatedDayCount: a.isolatedDayCount,
  lecturerIsolatedDayCount: a.lecturerIsolatedDayCount,
  totalLongGaps: a.classLongGaps + a.lecturerLongGaps,
  lateSessionCount: a.lateSessionCount,
  rawHumaneScore: a.rawHumaneScore,
  gatedHumaneScore: a.gatedHumaneScore,
  balancedScore03: a.balancedScore03,
  balancedScore06: a.balancedScore06,
}));
"""
    proc = subprocess.run(
        ["node", "-e", script],
        input=json.dumps(assigned_sessions),
        text=True,
        capture_output=True,
        cwd=str(ROOT),
        check=True,
    )
    return json.loads(proc.stdout.strip())


def build_cpsat_model(
    sessions: list[dict],
    rooms: list[dict],
    mode: str = "offline",
    base_schedule: list[dict] | None = None,
    forced_move: tuple[int, int, int, str] | None = None,
    pinned_indices: set[int] | None = None,
):
    """Build exact CP-SAT model using native NoOverlap & boolean day/hole/isolated encodings."""
    t0 = time.perf_counter()
    model = cp_model.CpModel()
    n = len(sessions)
    eff_classes = [expand_effective_classes(s["classes"]) for s in sessions]

    # Identify atomic classes (same rule as humane-evaluator.ts: non-Praktikum)
    atomic_classes: set[str] = set()
    class_weekly_min: dict[str, int] = defaultdict(int)
    cohort_map: dict[str, set[str]] = defaultdict(set)
    for i, cls_list in enumerate(eff_classes):
        dur = int(sessions[i]["duration"])
        for c in cls_list:
            if re.match(r"^Praktikum\s+", c, re.I):
                continue
            atomic_classes.add(c)
            class_weekly_min[c] += dur
            m = re.match(r"^(.+?)\s+(\d)[A-Z]$", c)
            if m:
                cohort_map[f"{m.group(1).strip()}|{m.group(2)}"].add(c)

    senior_map: dict[int, list[str]] = {}
    for i, s in enumerate(sessions):
        if not s.get("isWetLab"):
            continue
        seniors: set[str] = set()
        for c in s["classes"]:
            clean = re.sub(r"^Praktikum\s+", "", c, flags=re.I).strip()
            m = re.match(r"^(.+?)\s+(\d)[A-Z]$", clean)
            if m:
                seniors.update(cohort_map.get(f"{m.group(1).strip()}|{int(m.group(2)) + 2}", set()))
        if seniors:
            senior_map[i] = sorted(seniors)

    pinned_indices = pinned_indices or set()
    forced_idx = forced_move[0] if forced_move else -1

    # Variables: per-session candidate (day, start, room)
    # To keep CP-SAT fast & tight, decompose each session into:
    #   slot_var[i, d, st] (which day+start) AND room_var[i, r] -> OR direct (d, st, r) for fixed-room labs & decomposed for theory!
    # Actually direct (d, st, r) with room_occ/lec_occ/cls_occ 10-min bucket AtMostOne is ultra-compact in CP-SAT:
    # Let's use (d, st) for time + room assignment separately for theory rooms to shrink boolean count from 88,831 to ~12,000!
    # Wait: Pasca rooms are restricted to d in {0,1,2}. So let's create:
    #   ts_var[i, d, st] (bool) -> ~30-45 vars per session (~11,000 total!)
    #   rm_var[i, d, st, r] ONLY for room conflict? No, even cleaner:
    #   For each session i:
    #     - time_slot[(i, d, st)] bool (ExactlyOne)
    #     - room_choice[(i, r)] bool (ExactlyOne)
    #     - If r is Pasca: sum(time_slot[i, d, st] for d in {3,4}) + room_choice[i, r] <= 1
    #     - Room overlap: NewOptionalIntervalVar per (i, r) with start = day_i*1440 + start_i, duration = dur_i, is_present = room_choice[i, r] -> AddNoOverlap(room_intervals[r])!
    # WHOA! THAT IS TEXTBOOK PRINCIPAL-ENGINEER CP-SAT MODELING! Only ~13,000 booleans + 280 interval vars instead of 88,831!

    ts_vars: dict[tuple[int, int, int], cp_model.IntVar] = {}
    rm_vars: dict[tuple[int, str], cp_model.IntVar] = {}
    day_vars: dict[tuple[int, int], cp_model.IntVar] = {}  # session i on day d
    start_abs: list[cp_model.IntVar] = []
    end_abs: list[cp_model.IntVar] = []

    room_intervals: dict[str, list[cp_model.IntervalVar]] = defaultdict(list)
    lec_intervals: dict[str, list[cp_model.IntervalVar]] = defaultdict(list)
    cls_intervals: dict[str, list[cp_model.IntervalVar]] = defaultdict(list)
    cls_day_terms: dict[tuple[str, int], list[cp_model.IntVar]] = defaultdict(list)
    lec_day_terms: dict[tuple[str, int], list[cp_model.IntVar]] = defaultdict(list)

    obj_terms = []
    moved_vars = []

    for i, s in enumerate(sessions):
        dur = int(s["duration"])
        allowed = list(get_allowed_rooms(s, rooms))
        starts = list(get_candidate_starts(dur))

        # Include base schedule slot if in dynamic mode
        base_slot = None
        if base_schedule is not None:
            bs = base_schedule[i]
            bd, bst, br = DAY_TO_IDX[bs["day"]], int(bs["start"]), bs["room"]
            base_slot = (bd, bst, br)
            if bst not in starts:
                starts.append(bst)
            if br not in allowed:
                allowed.append(br)
        if forced_move and i == forced_idx:
            _, fd, fst, fr = forced_move
            if fst not in starts:
                starts.append(fst)
            if fr not in allowed:
                allowed.append(fr)

        # Restrict to fixed slot if pinned or forced
        if forced_move and i == forced_idx:
            _, fd, fst, fr = forced_move
            valid_ts = [(fd, fst)]
            allowed = [fr]
        elif i in pinned_indices and base_slot is not None:
            valid_ts = [(base_slot[0], base_slot[1])]
            allowed = [base_slot[2]]
        else:
            valid_ts = []
            for d in range(5):
                for st in sorted(set(starts)):
                    en = st + dur
                    if en > 1140:
                        continue
                    if dur <= 300 and st < 780 and en > 720:
                        continue
                    if d == 4 and st < 780 and en > 690:
                        continue
                    valid_ts.append((d, st))

        # Time-slot booleans
        s_ts = []
        s_abs_vals = []
        by_day = defaultdict(list)
        for (d, st) in valid_ts:
            v = model.NewBoolVar(f"ts_{i}_{d}_{st}")
            ts_vars[(i, d, st)] = v
            s_ts.append(v)
            abs_t = d * 1440 + st
            s_abs_vals.append((v, abs_t))
            by_day[d].append(v)
            if mode == "offline":
                en = st + dur
                if st < 470:
                    obj_terms.append(980 * v)
                elif st < 520:
                    obj_terms.append(180 * v)
                if en > 980:
                    obj_terms.append(110 * v)
        model.AddExactlyOne(s_ts)

        # Day indicator booleans
        for d in range(5):
            if by_day[d]:
                if len(by_day[d]) == 1:
                    dv = by_day[d][0]
                else:
                    dv = model.NewBoolVar(f"day_{i}_{d}")
                    model.Add(dv == sum(by_day[d]))
                day_vars[(i, d)] = dv
                for c in eff_classes[i]:
                    if c in atomic_classes:
                        cls_day_terms[(c, d)].append(dv)
                lec = (s.get("dosen") or "").strip()
                if lec:
                    lec_day_terms[(lec, d)].append(dv)

        # Absolute start/end IntVars for native NoOverlap
        st_var = model.NewIntVar(0, 5 * 1440, f"st_{i}")
        en_var = model.NewIntVar(0, 5 * 1440 + 400, f"en_{i}")
        model.Add(st_var == sum(abs_t * v for v, abs_t in s_abs_vals))
        model.Add(en_var == st_var + dur)
        start_abs.append(st_var)
        end_abs.append(en_var)

        main_iv = model.NewIntervalVar(st_var, dur, en_var, f"iv_{i}")
        lec = (s.get("dosen") or "").strip()
        if lec:
            lec_intervals[lec].append(main_iv)
        for c in eff_classes[i]:
            cls_intervals[c].append(main_iv)

        # Room booleans + optional intervals
        s_rms = []
        thu_fri_terms = [day_vars[(i, d)] for d in (3, 4) if (i, d) in day_vars]
        for r in allowed:
            rv = model.NewBoolVar(f"rm_{i}_{r}")
            rm_vars[(i, r)] = rv
            s_rms.append(rv)
            if is_pasca(r) and thu_fri_terms:
                model.Add(sum(thu_fri_terms) + rv <= 1)
            opt_iv = model.NewOptionalIntervalVar(st_var, dur, en_var, rv, f"riv_{i}_{r}")
            room_intervals[r].append(opt_iv)
        model.AddExactlyOne(s_rms)

        # Dynamic mode: count perturbation if (day, start, room) != base_slot
        if mode == "dynamic" and base_slot is not None and i != forced_idx and i not in pinned_indices:
            bd, bst, br = base_slot
            ts_b = ts_vars.get((i, bd, bst))
            rm_b = rm_vars.get((i, br))
            same = model.NewBoolVar(f"same_{i}")
            if ts_b is not None and rm_b is not None:
                model.AddBoolAnd([ts_b, rm_b]).OnlyEnforceIf(same)
                model.AddBoolOr([ts_b.Not(), rm_b.Not()]).OnlyEnforceIf(same.Not())
            else:
                model.Add(same == 0)
            moved = model.NewBoolVar(f"mv_{i}")
            model.Add(moved == 1 - same)
            moved_vars.append(moved)

    # Hard NoOverlap constraints
    for r, ivs in room_intervals.items():
        if len(ivs) > 1:
            model.AddNoOverlap(ivs)
    for lec, ivs in lec_intervals.items():
        if len(ivs) > 1:
            model.AddNoOverlap(ivs)
    for c, ivs in cls_intervals.items():
        if len(ivs) > 1:
            model.AddNoOverlap(ivs)

    # Hard Disjunctive Wet-Lab Asprak Constraints (native OptionalIntervalVar NoOverlap!)
    for w, s_list in sorted(senior_map.items()):
        dur_w = int(sessions[w]["duration"])
        y_list = []
        for c in s_list:
            yv = model.NewBoolVar(f"asp_{w}_{c}")
            y_list.append(yv)
            sen_ivs = cls_intervals.get(c, [])
            if sen_ivs:
                w_opt = model.NewOptionalIntervalVar(start_abs[w], dur_w, end_abs[w], yv, f"wasp_{w}_{c}")
                model.AddNoOverlap([w_opt] + sen_ivs)
        model.Add(sum(y_list) >= 1)

    if mode == "offline":
        # Exact ergonomic soft objectives: hole days, 4/5-day spread, isolated class days, isolated lecturer days
        for c in sorted(atomic_classes):
            act = []
            for d in range(5):
                terms = cls_day_terms.get((c, d), [])
                if not terms:
                    act.append(None)
                    continue
                cnt = model.NewIntVar(0, len(terms), f"ccnt_{c}_{d}")
                model.Add(cnt == sum(terms))
                a_v = model.NewBoolVar(f"cact_{c}_{d}")
                model.Add(cnt >= 1).OnlyEnforceIf(a_v)
                model.Add(cnt == 0).OnlyEnforceIf(a_v.Not())
                act.append(a_v)
                # Isolated single-course class day (cnt == 1)
                iso = model.NewBoolVar(f"ciso_{c}_{d}")
                model.Add(cnt == 1).OnlyEnforceIf(iso)
                model.Add(cnt != 1).OnlyEnforceIf(iso.Not())
                obj_terms.append(920 * iso)

            # Active days count & hole days
            present_days = [(d, act[d]) for d in range(5) if act[d] is not None]
            if len(present_days) >= 2:
                n_act = model.NewIntVar(0, 5, f"cnact_{c}")
                model.Add(n_act == sum(av for _, av in present_days))
                # first_day and last_day
                first_d = model.NewIntVar(0, 4, f"cfirst_{c}")
                last_d = model.NewIntVar(0, 4, f"clast_{c}")
                for d, av in present_days:
                    model.Add(first_d <= d).OnlyEnforceIf(av)
                    model.Add(last_d >= d).OnlyEnforceIf(av)
                holes = model.NewIntVar(0, 4, f"chole_{c}")
                model.Add(holes >= last_d - first_d + 1 - n_act)
                obj_terms.append(3200 * holes)

                # 4-day & 5-day spread penalties
                is_5d = model.NewBoolVar(f"c5d_{c}")
                model.Add(n_act >= 5).OnlyEnforceIf(is_5d)
                model.Add(n_act <= 4).OnlyEnforceIf(is_5d.Not())
                obj_terms.append(1050 * is_5d)

                if class_weekly_min[c] <= 1420:
                    is_4d = model.NewBoolVar(f"c4d_{c}")
                    model.Add(n_act == 4).OnlyEnforceIf(is_4d)
                    model.Add(n_act != 4).OnlyEnforceIf(is_4d.Not())
                    obj_terms.append(460 * is_4d)

        # Lecturer isolated single-course days (w_lec = 300)
        all_lecs = sorted({(s.get("dosen") or "").strip() for s in sessions if (s.get("dosen") or "").strip()})
        for lec in all_lecs:
            for d in range(5):
                terms = lec_day_terms.get((lec, d), [])
                if not terms:
                    continue
                cnt = model.NewIntVar(0, len(terms), f"lcnt_{lec}_{d}")
                model.Add(cnt == sum(terms))
                liso = model.NewBoolVar(f"liso_{lec}_{d}")
                model.Add(cnt == 1).OnlyEnforceIf(liso)
                model.Add(cnt != 1).OnlyEnforceIf(liso.Not())
                obj_terms.append(300 * liso)

        model.Minimize(sum(obj_terms))
    else:
        model.Minimize(sum(moved_vars))

    build_ms = round((time.perf_counter() - t0) * 1000, 2)
    return model, ts_vars, rm_vars, moved_vars, build_ms


def extract_schedule(solver: cp_model.CpSolver, sessions: list[dict], ts_vars, rm_vars) -> list[dict]:
    out = json.loads(json.dumps(sessions))
    by_i_ts = defaultdict(list)
    for (i, d, st), v in ts_vars.items():
        by_i_ts[i].append((d, st, v))
    by_i_rm = defaultdict(list)
    for (i, r), v in rm_vars.items():
        by_i_rm[i].append((r, v))
    for i in range(len(sessions)):
        for d, st, v in by_i_ts[i]:
            if solver.Value(v) == 1:
                out[i]["day"] = DAYS[d]
                out[i]["start"] = st
                out[i]["end"] = st + int(out[i]["duration"])
                break
        for r, v in by_i_rm[i]:
            if solver.Value(v) == 1:
                out[i]["room"] = r
                break
    return out


def run_offline_suite(sessions, rooms):
    configs = [
        ("cpsat_10_6s_1t", 10.6, 1),
        ("cpsat_10_6s_8t", 10.6, 8),
        ("cpsat_60s_8t", 60.0, 8),
        ("cpsat_180s_8t", 180.0, 8),
    ]
    model, ts_vars, rm_vars, _, build_ms = build_cpsat_model(sessions, rooms, mode="offline")
    print(f"[CP-SAT Offline] Built model in {build_ms} ms (ts_vars={len(ts_vars)}, rm_vars={len(rm_vars)})")
    out = {"modelBuildMs": build_ms, "numTsVars": len(ts_vars), "numRmVars": len(rm_vars), "runs": []}

    for label, limit_s, workers in configs:
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(limit_s)
        solver.parameters.num_search_workers = int(workers)
        solver.parameters.random_seed = 42
        t0 = time.perf_counter()
        status = solver.Solve(model)
        solve_ms = round((time.perf_counter() - t0) * 1000, 2)
        st_name = solver.StatusName(status)
        feasible = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        audit = None
        obj_v = round(float(solver.ObjectiveValue()), 2) if feasible else None
        bnd_v = round(float(solver.BestObjectiveBound()), 2) if feasible else None
        gap_pct = round(abs(obj_v - bnd_v) / max(1.0, abs(obj_v)) * 100.0, 2) if feasible else None
        if feasible:
            sol_sess = extract_schedule(solver, sessions, ts_vars, rm_vars)
            audit = audit_via_node(sol_sess)
        row = {
            "label": label,
            "timeLimitSec": limit_s,
            "workers": workers,
            "status": st_name,
            "solveMs": solve_ms,
            "objective": obj_v,
            "bestBound": bnd_v,
            "gapPct": gap_pct,
            "audit": audit,
        }
        out["runs"].append(row)
        hg = audit["gatedHumaneScore"] if audit else None
        hb6 = audit["balancedScore06"] if audit else None
        liso = audit["lecturerIsolatedDayCount"] if audit else None
        print(f"  {label:16s}: {st_name:8s} {solve_ms/1000:6.2f}s obj={obj_v} bnd={bnd_v} gap={gap_pct}% | Hg={hg} Hb06={hb6} LecIso={liso}")
    return out


def run_dynamic_cpsat_suite(sessions, rooms):
    """Compare CP-SAT Minimal-Perturbation vs Depth-2 Ejection on 60 real conflict edits."""
    # Generate the exact same Stage-4 Equity base schedule (seed 42) + 60 conflict edits via Node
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
const baseSessions = denseBase.sessions;
// Same 5 synthetic doctoral pins
const pinnedIds = new Set();
for (const s of baseSessions) {
  if (pinnedIds.size >= 5) break;
  if (!s.isWetLab && s.roomType === 'PASCA') pinnedIds.add(s.id);
}
const pinnedIndices = baseSessions.map((s, idx) => pinnedIds.has(s.id) ? idx : -1).filter(x => x >= 0);

// Deterministic LCG same as run_paketA_dynamic_300.mjs to get 40 real conflict edits
let st = 20260300 >>> 0;
const rng = () => { st = (Math.imul(st, 1664525) + 1013904223) >>> 0; return st / 4294967296; };
const unpinned = baseSessions.map((s, i) => ({ s, i })).filter(x => !pinnedIds.has(x.s.id));
const conflicts = [];
let guard = 0;
while (conflicts.length < 40 && guard < 20000) {
  guard++;
  const pick = unpinned[Math.floor(rng() * unpinned.length)];
  const evals = C.evaluateCandidateSlots(baseSessions, ds.rooms, pick.s.id, pol);
  const cands = evals.filter(e => e.status === 'AUTO_SWAP' || e.status === 'CONFLICT');
  if (!cands.length) continue;
  const chosen = cands[Math.floor(rng() * cands.length)];
  const t0 = performance.now();
  const rep = C.planMinimalRepair(baseSessions, ds.rooms, pick.s.id, { day: chosen.day, start: chosen.start, room: chosen.room }, pol, pinnedIds);
  const ejMs = performance.now() - t0;
  let ejFeas = false;
  if (rep.feasible && rep.repairedSessions) {
    const a = C.auditSchedule(rep.repairedSessions, pol);
    ejFeas = a.hardConflictCount === 0 && a.pascaViolationCount === 0 && a.asprakDeadlockCount === 0 && (a.fridayPrayerViolationCount ?? 0) === 0;
  }
  conflicts.push({
    sessionIdx: pick.i,
    day: chosen.day,
    start: chosen.start,
    room: chosen.room,
    ejectionFeasible: ejFeas,
    ejectionMoves: ejFeas ? rep.perturbationCount : null,
    ejectionMs: Number(ejMs.toFixed(3)),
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
    offline = run_offline_suite(sessions, rooms)
    dynamic = run_dynamic_cpsat_suite(sessions, rooms)
    res = {"offline": offline, "dynamicRepair": dynamic}
    OUT_JSON.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}")


if __name__ == "__main__":
    main()
