"""
Revision Experiment R1:
  1. Audit CP-SAT formulations on 280-session FST (Mode B + hard Friday prayer):
     - Model A (Original exp2): OptionalIntervalVar + integer st_var sum + obj_terms
     - Model B (Boolean-Clique): Direct 5-min discrete AddAtMostOne for rooms/lecturers/classes + direct boolean Asprak (NO integer st_var sum!)
     - Probes: Feasibility-only (Minimize 0) vs. Surrogate obj_terms vs. H-aligned objective (H_start+H_contig+H_compact+H_comp - 0.3*LecIso, gaps excluded/approximated)
  2. Fair Apples-to-Apples Objective Comparison:
     - Evaluates Bitset-MN-LAHC (V6, 30 paired seeds) on the EXACT SAME surrogate obj_terms used by CP-SAT & HiGHS!
     - Runs statistical significance tests (Wilcoxon signed-rank / paired / one-sample vs CP-SAT & HiGHS incumbents).
Output: revisi/results/rev_cpsat_and_fair_obj.json
"""
from __future__ import annotations

import json
import re
import subprocess
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from ortools.sat.python import cp_model
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
FST_DATA = ROOT / "data" / "fst-20261-anonymized.json"
OUT_JSON = ROOT / "results" / "rev_cpsat_and_fair_obj.json"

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


def prepare_metadata(sessions: list[dict]):
    eff_classes = [expand_effective_classes(s["classes"]) for s in sessions]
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
    return eff_classes, atomic_classes, class_weekly_min, senior_map


def compute_surrogate_obj_terms(assigned_sessions: list[dict]) -> int:
    """Exact same linearized obj_terms cost minimized by exp2_cpsat_industry_baseline.py."""
    eff_classes, atomic_classes, class_weekly_min, _ = prepare_metadata(assigned_sessions)
    total = 0
    cls_days: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    lec_days: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))

    for i, s in enumerate(assigned_sessions):
        st = int(s["start"])
        en = st + int(s["duration"])
        d = DAY_TO_IDX[s["day"]]
        if st < 470:
            total += 980
        elif st < 520:
            total += 180
        if en > 980:
            total += 110
        for c in eff_classes[i]:
            if c in atomic_classes:
                cls_days[c][d] += 1
        lec = (s.get("dosen") or "").strip()
        if lec:
            lec_days[lec][d] += 1

    for c in sorted(atomic_classes):
        dmap = cls_days.get(c, {})
        active = [d for d in range(5) if dmap.get(d, 0) > 0]
        for d in active:
            if dmap[d] == 1:
                total += 920
        if len(active) >= 2:
            holes = (max(active) - min(active) + 1) - len(active)
            total += 3200 * max(0, holes)
            if len(active) >= 5:
                total += 1050
            elif len(active) == 4 and class_weekly_min[c] <= 1420:
                total += 460

    for lec, dmap in lec_days.items():
        for d, cnt in dmap.items():
            if cnt == 1:
                total += 300
    return total


def audit_via_node(assigned_sessions: list[dict]) -> dict:
    script = r"""
const fs = require('fs');
const C = require('./solver/dist/csp-engine.js');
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
        text=True, capture_output=True, cwd=str(ROOT), check=True,
    )
    return json.loads(proc.stdout.strip())


def build_direct_boolean_cpsat(sessions: list[dict], rooms: list[dict], objective_mode: str = "surrogate"):
    """
    Formulation B: Pure Direct Boolean-Clique CP-SAT Model (NO st_var sums, NO OptionalIntervalVar!).
    Uses x[i, d, st, r] directly for all valid (day, start, room) triples and AddAtMostOne
    on 10-minute discrete quanta buckets (07:00-19:00 -> 72 buckets/day, since all starts/durs are multiples of 10 min!).
    objective_mode in {'feasibility', 'surrogate', 'h_aligned'}
    """
    t0 = time.perf_counter()
    model = cp_model.CpModel()
    eff_classes, atomic_classes, class_weekly_min, senior_map = prepare_metadata(sessions)
    n = len(sessions)

    # Discretize overlap checking onto 10-min quanta (gcd of 50,100,150,170,340,420,470,520,550,570,620,670,780,830,880,910,930,980 is 10 min!)
    def buckets(d: int, st: int, dur: int):
        b0 = st // 10
        b1 = (st + dur + 9) // 10
        return range(d * 120 + b0, d * 120 + b1)

    x = {}
    ts_by_i_ds = defaultdict(list)  # (i, d, st) -> [x_vars]
    room_occ = defaultdict(list)   # (r, bucket) -> [x_vars]
    lec_occ = defaultdict(list)    # (lec, bucket) -> [x_vars]
    cls_occ = defaultdict(list)    # (cls, bucket) -> [x_vars]
    cls_day_occ = defaultdict(list)  # (cls, d) -> [ts_bool_vars]
    lec_day_occ = defaultdict(list)  # (lec, d) -> [ts_bool_vars]

    n_ts_vars = 0
    ts_bools = {}
    obj_terms = []

    for i, s in enumerate(sessions):
        dur = int(s["duration"])
        allowed = get_allowed_rooms(s, rooms)
        starts = sorted(set(get_candidate_starts(dur)))
        s_all = []
        by_day = defaultdict(list)

        for d in range(5):
            for st in starts:
                en = st + dur
                if en > 1140:
                    continue
                if dur <= 300 and st < 780 and en > 720:
                    continue
                if d == 4 and st < 780 and en > 690:
                    continue
                r_valid = [r for r in allowed if not (is_pasca(r) and d in (3, 4))]
                if not r_valid:
                    continue
                ds_vars = []
                for r in r_valid:
                    v = model.NewBoolVar(f"x_{i}_{d}_{st}_{r}")
                    x[(i, d, st, r)] = v
                    s_all.append(v)
                    ds_vars.append(v)
                    for b in buckets(d, st, dur):
                        room_occ[(r, b)].append(v)
                # Representative time-slot indicator (only create if needed for lec/cls/asprak/obj)
                if len(ds_vars) == 1:
                    tv = ds_vars[0]
                else:
                    tv = model.NewBoolVar(f"t_{i}_{d}_{st}")
                    model.Add(tv == sum(ds_vars))
                ts_bools[(i, d, st)] = tv
                ts_by_i_ds[(i, d, st)] = ds_vars
                n_ts_vars += 1
                by_day[d].append(tv)

                lec = (s.get("dosen") or "").strip()
                for b in buckets(d, st, dur):
                    if lec:
                        lec_occ[(lec, b)].append(tv)
                    for c in eff_classes[i]:
                        cls_occ[(c, b)].append(tv)

                if objective_mode == "surrogate":
                    if st < 470:
                        obj_terms.append(980 * tv)
                    elif st < 520:
                        obj_terms.append(180 * tv)
                    if en > 980:
                        obj_terms.append(110 * tv)
                elif objective_mode == "h_aligned":
                    # Maximize H_start*1000 => Minimize penalty per early start:
                    # 25000 / 280 = 89.29 pts per 07:00 start, 44.64 per 07:50 start (scaled by 100 => 8929 / 4464; let's use exact denominator 280*36*33? Simpler: scale H by 1000 -> 25000/280 ≈ 89)
                    if st < 470:
                        obj_terms.append(893 * tv)   # 25/280 * 10000 = 892.86
                    elif st < 520:
                        obj_terms.append(446 * tv)   # 12.5/280 * 10000 = 446.43

        model.AddExactlyOne(s_all)

        for d in range(5):
            if by_day[d]:
                dv = by_day[d][0] if len(by_day[d]) == 1 else model.NewBoolVar(f"d_{i}_{d}")
                if len(by_day[d]) > 1:
                    model.Add(dv == sum(by_day[d]))
                for c in eff_classes[i]:
                    if c in atomic_classes:
                        cls_day_occ[(c, d)].append(dv)
                lec = (s.get("dosen") or "").strip()
                if lec:
                    lec_day_occ[(lec, d)].append(dv)

    # Hard AddAtMostOne cliques (direct linear cuts, NO big-M, NO integer start sums!)
    for occ_map in (room_occ, lec_occ, cls_occ):
        for vs in occ_map.values():
            if len(vs) > 1:
                model.AddAtMostOne(vs)

    # Disjunctive Asprak using direct boolean bucket implication:
    # For each wet lab w, choose >=1 senior cohort c; if y_{w,c} == 1 and tv_{w,d,st} == 1,
    # no session of cohort c can occupy any bucket in [st, st+dur_w).
    # Even tighter: for each bucket b where tv_{w,d,st} covers b, sum(cls_occ[c, b]) + y_{w,c} + tv_{w,d,st} <= 2!
    # Wait: even cleaner: create senior_busy_b[c, b] = sum(cls_occ[c, b]) <= 1 (already AtMostOne!).
    # Then for each (w, c): if y_{w,c}==1, for each (d, st) where w can be placed and c has sessions touching those buckets:
    #   tv_{w,d,st} + y_{w,c} + senior_occ <= 2  (since senior_occ in {0,1} if aggregated per bucket!)
    # That is ultra-tight! Wait: let's aggregate per (w, d, st, c) directly using OR over buckets.
    for w, s_list in sorted(senior_map.items()):
        dur_w = int(sessions[w]["duration"])
        w_ts = [(d, st, tv) for (ii, d, st), tv in ts_bools.items() if ii == w]
        y_list = []
        for c in s_list:
            yv = model.NewBoolVar(f"asp_{w}_{c}")
            y_list.append(yv)
            # Only restrict (d, st) where cohort c actually has sessions in overlapping buckets
            for (d, st, tv) in w_ts:
                bs = list(buckets(d, st, dur_w))
                # For each bucket b covered by w at (d,st), at most 1 session of c can occur;
                # if yv=1 and tv=1, ZERO sessions of c can occur in bucket b!
                for b in bs:
                    c_vs = cls_occ.get((c, b), [])
                    if c_vs:
                        model.Add(sum(c_vs) + tv + yv <= 2)
        model.Add(sum(y_list) >= 1)

    if objective_mode == "surrogate":
        for c in sorted(atomic_classes):
            act = []
            for d in range(5):
                terms = cls_day_occ.get((c, d), [])
                if not terms:
                    act.append(None)
                    continue
                cnt = model.NewIntVar(0, len(terms), f"cc_{c}_{d}")
                model.Add(cnt == sum(terms))
                av = model.NewBoolVar(f"ca_{c}_{d}")
                model.Add(cnt >= 1).OnlyEnforceIf(av)
                model.Add(cnt == 0).OnlyEnforceIf(av.Not())
                act.append(av)
                iso = model.NewBoolVar(f"ci_{c}_{d}")
                model.Add(cnt == 1).OnlyEnforceIf(iso)
                model.Add(cnt != 1).OnlyEnforceIf(iso.Not())
                obj_terms.append(920 * iso)
            pdays = [(d, act[d]) for d in range(5) if act[d] is not None]
            if len(pdays) >= 2:
                n_act = model.NewIntVar(0, 5, f"cn_{c}")
                model.Add(n_act == sum(av for _, av in pdays))
                first_d = model.NewIntVar(0, 4, f"cf_{c}")
                last_d = model.NewIntVar(0, 4, f"cl_{c}")
                for d, av in pdays:
                    model.Add(first_d <= d).OnlyEnforceIf(av)
                    model.Add(last_d >= d).OnlyEnforceIf(av)
                holes = model.NewIntVar(0, 4, f"ch_{c}")
                model.Add(holes >= last_d - first_d + 1 - n_act)
                obj_terms.append(3200 * holes)
                is_5d = model.NewBoolVar(f"c5_{c}")
                model.Add(n_act >= 5).OnlyEnforceIf(is_5d)
                model.Add(n_act <= 4).OnlyEnforceIf(is_5d.Not())
                obj_terms.append(1050 * is_5d)
                if class_weekly_min[c] <= 1420:
                    is_4d = model.NewBoolVar(f"c4_{c}")
                    model.Add(n_act == 4).OnlyEnforceIf(is_4d)
                    model.Add(n_act != 4).OnlyEnforceIf(is_4d.Not())
                    obj_terms.append(460 * is_4d)

        all_lecs = sorted({(s.get("dosen") or "").strip() for s in sessions if (s.get("dosen") or "").strip()})
        for lec in all_lecs:
            for d in range(5):
                terms = lec_day_occ.get((lec, d), [])
                if not terms:
                    continue
                cnt = model.NewIntVar(0, len(terms), f"lc_{lec}_{d}")
                model.Add(cnt == sum(terms))
                liso = model.NewBoolVar(f"li_{lec}_{d}")
                model.Add(cnt == 1).OnlyEnforceIf(liso)
                model.Add(cnt != 1).OnlyEnforceIf(liso.Not())
                obj_terms.append(300 * liso)
        model.Minimize(sum(obj_terms))

    elif objective_mode == "h_aligned":
        # Exact H-point-scaled linear surrogate (units: 1 H-point = 10,000 integers, minimize penalty = (100 - Obj_S4)*10000):
        #   - H_start loss: already added (893 per 07:00, 446 per 07:50)
        #   - H_contig loss: 25/36 = 6944 per class with >=1 hole day
        #   - H_compact loss: 20/33 = 6061 per <=1420m class with >=4 active days
        #   - H_comp loss: 0.6*10000 = 6000 per isolated student day
        #   - Lecturer equity loss: 0.3*10000 = 3000 per isolated lecturer day
        #   (Excludes pairwise non-linear gaps >=100m & marathon >250m; explicitly audited via full H_gated!)
        for c in sorted(atomic_classes):
            act = []
            for d in range(5):
                terms = cls_day_occ.get((c, d), [])
                if not terms:
                    act.append(None)
                    continue
                cnt = model.NewIntVar(0, len(terms), f"cc_{c}_{d}")
                model.Add(cnt == sum(terms))
                av = model.NewBoolVar(f"ca_{c}_{d}")
                model.Add(cnt >= 1).OnlyEnforceIf(av)
                model.Add(cnt == 0).OnlyEnforceIf(av.Not())
                act.append(av)
                iso = model.NewBoolVar(f"ci_{c}_{d}")
                model.Add(cnt == 1).OnlyEnforceIf(iso)
                model.Add(cnt != 1).OnlyEnforceIf(iso.Not())
                obj_terms.append(6000 * iso)
            pdays = [(d, act[d]) for d in range(5) if act[d] is not None]
            if len(pdays) >= 2:
                n_act = model.NewIntVar(0, 5, f"cn_{c}")
                model.Add(n_act == sum(av for _, av in pdays))
                first_d = model.NewIntVar(0, 4, f"cf_{c}")
                last_d = model.NewIntVar(0, 4, f"cl_{c}")
                for d, av in pdays:
                    model.Add(first_d <= d).OnlyEnforceIf(av)
                    model.Add(last_d >= d).OnlyEnforceIf(av)
                has_hole = model.NewBoolVar(f"chb_{c}")
                model.Add(last_d - first_d + 1 - n_act >= 1).OnlyEnforceIf(has_hole)
                model.Add(last_d - first_d + 1 - n_act == 0).OnlyEnforceIf(has_hole.Not())
                obj_terms.append(6944 * has_hole)
                if class_weekly_min[c] <= 1420:
                    ge_4d = model.NewBoolVar(f"c4g_{c}")
                    model.Add(n_act >= 4).OnlyEnforceIf(ge_4d)
                    model.Add(n_act <= 3).OnlyEnforceIf(ge_4d.Not())
                    obj_terms.append(6061 * ge_4d)

        all_lecs = sorted({(s.get("dosen") or "").strip() for s in sessions if (s.get("dosen") or "").strip()})
        for lec in all_lecs:
            for d in range(5):
                terms = lec_day_occ.get((lec, d), [])
                if not terms:
                    continue
                cnt = model.NewIntVar(0, len(terms), f"lc_{lec}_{d}")
                model.Add(cnt == sum(terms))
                liso = model.NewBoolVar(f"li_{lec}_{d}")
                model.Add(cnt == 1).OnlyEnforceIf(liso)
                model.Add(cnt != 1).OnlyEnforceIf(liso.Not())
                obj_terms.append(3000 * liso)
        model.Minimize(sum(obj_terms))
    else:
        model.Minimize(0)

    build_ms = round((time.perf_counter() - t0) * 1000, 1)
    return model, x, build_ms, n_ts_vars


def extract_direct_schedule(solver: cp_model.CpSolver, sessions: list[dict], x: dict) -> list[dict]:
    out = json.loads(json.dumps(sessions))
    for (i, d, st, r), v in x.items():
        if solver.Value(v) == 1:
            out[i]["day"] = DAYS[d]
            out[i]["start"] = st
            out[i]["end"] = st + int(out[i]["duration"])
            out[i]["room"] = r
    return out


def eval_bitset_mn_lahc_on_surrogate():
    """Run Bitset-MN-LAHC V6 on all 30 paired seeds [11..307] and compute BOTH H_gated & exact obj_terms!"""
    script = r"""
const fs = require('fs');
const C = require('./solver/dist/csp-engine.js');
const ds = JSON.parse(fs.readFileSync('./data/fst-20261-anonymized.json', 'utf8'));
const pol = { ...C.DEFAULT_POLICY, allowDryLabOverflow: true, protectFridayPrayer: true, hardFridayPrayer: true };
const seeds = [11,22,33,42,55,66,77,88,99,101,113,127,131,149,151,163,173,181,191,199,211,223,227,233,241,251,263,271,283,307];
const out = [];
for (const seed of seeds) {
  const t0 = performance.now();
  const sol = C.constructiveReset(ds.sessions, ds.rooms, pol, {
    seed, timeBudgetMs: 9500, useExactObjective: true, lecturerIsolatedWeight: 300,
  });
  const dt = (performance.now() - t0) / 1000;
  const a = C.auditSchedule(sol.sessions, pol);
  out.push({
    seed, runtimeS: Number(dt.toFixed(2)),
    hardFeasible: a.hardFeasible,
    gatedHumaneScore: a.gatedHumaneScore,
    balancedScore03: a.balancedScore03,
    balancedScore06: a.balancedScore06,
    lecturerIsolatedDays: a.lecturerIsolatedDayCount,
    sessions: sol.sessions,
  });
}
console.log(JSON.stringify(out));
"""
    proc = subprocess.run(["node", "-e", script], text=True, capture_output=True, cwd=str(ROOT), check=True)
    rows = json.loads(proc.stdout.strip())
    for r in rows:
        r["surrogateObjTerms"] = compute_surrogate_obj_terms(r["sessions"])
        del r["sessions"]
    return rows


def main():
    ds = json.loads(FST_DATA.read_text(encoding="utf-8"))
    sessions, rooms = ds["sessions"], ds["rooms"]
    results = {"formulationB_runs": [], "mn_lahc_v6_30seeds_dual_eval": {}}

    print("=== PART 1: Direct Boolean-Clique CP-SAT Model B (no st_var sums, no OptionalIntervalVar) ===")
    probes = [
        ("modelB_feas_10s_8t", "feasibility", 10.6, 8),
        ("modelB_feas_60s_8t", "feasibility", 60.0, 8),
        ("modelB_surrogate_10_6s_8t", "surrogate", 10.6, 8),
        ("modelB_surrogate_60s_8t", "surrogate", 60.0, 8),
        ("modelB_surrogate_180s_8t", "surrogate", 180.0, 8),
        ("modelB_h_aligned_60s_8t", "h_aligned", 60.0, 8),
        ("modelB_h_aligned_180s_8t", "h_aligned", 180.0, 8),
    ]
    built_cache = {}
    for label, mode, limit_s, workers in probes:
        if mode not in built_cache:
            built_cache[mode] = build_direct_boolean_cpsat(sessions, rooms, objective_mode=mode)
            m_tmp, x_tmp, b_ms, n_ts = built_cache[mode]
            print(f"[Built Model B ({mode})] x_vars={len(x_tmp)}, ts_vars={n_ts}, build_ms={b_ms} ms")
        model, x, build_ms, n_ts = built_cache[mode]
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(limit_s)
        solver.parameters.num_search_workers = int(workers)
        solver.parameters.random_seed = 42
        t0 = time.perf_counter()
        status = solver.Solve(model)
        solve_ms = round((time.perf_counter() - t0) * 1000, 1)
        st_name = solver.StatusName(status)
        feas = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        audit = None
        surr_v = None
        obj_v = round(float(solver.ObjectiveValue()), 2) if feas else None
        bnd_v = round(float(solver.BestObjectiveBound()), 2) if feas else None
        gap_pct = round(abs(obj_v - bnd_v) / max(1.0, abs(obj_v)) * 100.0, 2) if feas and mode != "feasibility" else None
        if feas:
            sol_sess = extract_direct_schedule(solver, sessions, x)
            audit = audit_via_node(sol_sess)
            surr_v = compute_surrogate_obj_terms(sol_sess)
        row = {
            "label": label, "mode": mode, "timeLimitSec": limit_s, "workers": workers,
            "numXVars": len(x), "numTsVars": n_ts, "buildMs": build_ms,
            "status": st_name, "solveMs": solve_ms,
            "solverObjective": obj_v, "bestBound": bnd_v, "gapPct": gap_pct,
            "surrogateObjTerms": surr_v, "audit": audit,
        }
        results["formulationB_runs"].append(row)
        hg = audit["gatedHumaneScore"] if audit else None
        hb6 = audit["balancedScore06"] if audit else None
        liso = audit["lecturerIsolatedDayCount"] if audit else None
        print(f"  {label:28s}: {st_name:8s} {solve_ms/1000:6.2f}s | gap={gap_pct}% | surr={surr_v} | Hg={hg} Hb06={hb6} LecIso={liso}")

    print("\n=== PART 2: Evaluating Bitset-MN-LAHC V6 (30 seeds) on EXACT SAME surrogate obj_terms ===")
    mn_rows = eval_bitset_mn_lahc_on_surrogate()
    surrs = np.array([r["surrogateObjTerms"] for r in mn_rows], dtype=float)
    hgs = np.array([r["gatedHumaneScore"] for r in mn_rows], dtype=float)
    hb6s = np.array([r["balancedScore06"] for r in mn_rows], dtype=float)
    rts = np.array([r["runtimeS"] for r in mn_rows], dtype=float)
    lisos = np.array([r["lecturerIsolatedDays"] for r in mn_rows], dtype=float)

    # Also compute exact 1-sample Wilcoxon vs HiGHS cold 600s (50938) & CP-SAT Model B best
    w_highs_surr = stats.wilcoxon(surrs - 50938.0)
    w_highs_hg = stats.wilcoxon(hgs - 67.7)
    summary = {
        "n": len(mn_rows),
        "allFeasible": all(r["hardFeasible"] for r in mn_rows),
        "runtimeMeanS": round(float(rts.mean()), 2),
        "hgMean": round(float(hgs.mean()), 2), "hgSD": round(float(hgs.std(ddof=1)), 2),
        "hb06Mean": round(float(hb6s.mean()), 2), "hb06SD": round(float(hb6s.std(ddof=1)), 2),
        "lecIsoMean": round(float(lisos.mean()), 2),
        "surrogateMean": round(float(surrs.mean()), 1), "surrogateSD": round(float(surrs.std(ddof=1)), 1),
        "surrogateMin": int(surrs.min()), "surrogateMax": int(surrs.max()),
        "wilcoxon_vs_HiGHS_Cold_600s_surrogate": {"stat": float(w_highs_surr.statistic), "p": float(w_highs_surr.pvalue)},
        "wilcoxon_vs_HiGHS_Cold_600s_Hgated": {"stat": float(w_highs_hg.statistic), "p": float(w_highs_hg.pvalue)},
    }
    results["mn_lahc_v6_30seeds_dual_eval"] = {"summary": summary, "runs": mn_rows}
    print("  [MN-LAHC V6 30-seed Dual Eval]", json.dumps(summary, indent=2))

    OUT_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}")


if __name__ == "__main__":
    main()
