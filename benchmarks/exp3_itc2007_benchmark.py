"""
Pilar 3 (JUTI SINTA 3 External Validation): Standard ITC-2007 Track 3 CB-CTT Benchmark
Tests our core algorithm (DSATUR + MN-LAHC) directly against:
  1. Google OR-Tools CP-SAT 9.15 (industry exact/CP baseline, 10 s & 60 s, 8 threads)
  2. Official Best-Known Solutions (BKS) from Bonutti et al. (2012) / Ceschia et al. (2023)
on 5 standard University of Udine CB-CTT instances: comp01, comp02, comp04, comp05, comp08.

Exact official ITC-2007 formulation:
  Hard: All lectures placed, no room clash, no teacher clash, no curriculum clash, unavailability.
  Soft: RoomCapacity (w=1 per excess student) + MinWorkingDays (w=5 per missing day)
        + CurriculumCompactness (w=2 per isolated lecture) + RoomStability (w=1 per extra room).

Output: experiment_v3_juti/results/pilar3_itc2007_results.json
"""
from __future__ import annotations

import json
import math
import random
import time
from collections import defaultdict
from pathlib import Path

from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parent.parent.parent
ITC_DIR = ROOT / "experiment_v3_juti" / "data" / "itc2007"
OUT_JSON = ROOT / "experiment_v3_juti" / "results" / "pilar3_itc2007_results.json"

# Official published BKS (Bonutti et al., Ann. Oper. Res. 2012; Ceschia et al., EJOR 2023)
BKS = {
    "comp01": 5,
    "comp02": 24,
    "comp04": 35,
    "comp05": 284,
    "comp08": 37,
}


def parse_ctt(path: Path) -> dict:
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    meta = {}
    courses = {}
    rooms = {}
    curricula = {}
    unavail = defaultdict(set)
    section = None
    for ln in lines:
        if ln == "END.":
            break
        if ln in ("COURSES:", "ROOMS:", "CURRICULA:", "UNAVAILABILITY_CONSTRAINTS:"):
            section = ln
            continue
        if section is None:
            k, v = ln.split(":", 1)
            meta[k.strip()] = v.strip()
        elif section == "COURSES:":
            cid, tid, nlec, mwd, nstud = ln.split()
            courses[cid] = {"id": cid, "teacher": tid, "lectures": int(nlec), "minDays": int(mwd), "students": int(nstud)}
        elif section == "ROOMS:":
            rid, cap = ln.split()
            rooms[rid] = int(cap)
        elif section == "CURRICULA:":
            parts = ln.split()
            curricula[parts[0]] = parts[2:]
        elif section == "UNAVAILABILITY_CONSTRAINTS:":
            cid, d, p = ln.split()
            unavail[cid].add((int(d), int(p)))

    days = int(meta["Days"])
    ppd = int(meta["Periods_per_day"])
    course_list = sorted(courses.keys())
    room_list = sorted(rooms.keys())
    curr_list = sorted(curricula.keys())
    course_currs = defaultdict(list)
    for q, clist in curricula.items():
        for c in clist:
            course_currs[c].append(q)

    return {
        "name": meta["Name"],
        "days": days,
        "ppd": ppd,
        "courses": courses,
        "courseList": course_list,
        "rooms": rooms,
        "roomList": room_list,
        "curricula": curricula,
        "currList": curr_list,
        "courseCurrs": dict(course_currs),
        "unavail": dict(unavail),
    }


def evaluate_itc2007(inst: dict, assign: list[tuple[int, int, int]], lec_course: list[str]) -> dict:
    """Exact official ITC-2007 hard + soft evaluator."""
    days, ppd = inst["days"], inst["ppd"]
    rooms = inst["roomList"]
    rcap = inst["rooms"]
    courses = inst["courses"]
    unavail = inst["unavail"]
    curricula = inst["curricula"]

    room_occ = defaultdict(int)
    teacher_occ = defaultdict(int)
    curr_occ = defaultdict(int)
    course_occ = defaultdict(int)
    hard_v = 0

    c_days = defaultdict(set)
    c_rooms = defaultdict(set)
    curr_dp = defaultdict(set)
    s_cap = 0

    for idx, (d, p, ri) in enumerate(assign):
        cid = lec_course[idx]
        c = courses[cid]
        if (d, p) in unavail.get(cid, set()):
            hard_v += 1
        room_occ[(d, p, ri)] += 1
        teacher_occ[(d, p, c["teacher"])] += 1
        course_occ[(d, p, cid)] += 1
        for q in inst["courseCurrs"].get(cid, []):
            curr_occ[(d, p, q)] += 1
            curr_dp[(q, d)].add(p)
        c_days[cid].add(d)
        c_rooms[cid].add(ri)
        excess = c["students"] - rcap[rooms[ri]]
        if excess > 0:
            s_cap += excess

    for d_map in (room_occ, teacher_occ, curr_occ, course_occ):
        for cnt in d_map.values():
            if cnt > 1:
                hard_v += cnt - 1

    s_mwd = 0
    s_stab = 0
    for cid, c in courses.items():
        if len(c_days[cid]) < c["minDays"]:
            s_mwd += 5 * (c["minDays"] - len(c_days[cid]))
        if len(c_rooms[cid]) > 1:
            s_stab += len(c_rooms[cid]) - 1

    s_comp = 0
    for q in inst["currList"]:
        for d in range(days):
            ps = curr_dp.get((q, d), set())
            for p in ps:
                if (p - 1) not in ps and (p + 1) not in ps:
                    s_comp += 2

    return {
        "hardViolations": hard_v,
        "feasible": hard_v == 0,
        "roomCapacity": s_cap,
        "minWorkingDays": s_mwd,
        "curriculumCompactness": s_comp,
        "roomStability": s_stab,
        "totalSoft": s_cap + s_mwd + s_comp + s_stab,
    }


def solve_itc_cpsat(inst: dict, time_limit_s: float = 30.0, workers: int = 8) -> dict:
    """Exact ITC-2007 CB-CTT CP-SAT formulation."""
    t0 = time.perf_counter()
    model = cp_model.CpModel()
    days, ppd = inst["days"], inst["ppd"]
    c_list = inst["courseList"]
    r_list = inst["roomList"]
    courses = inst["courses"]
    rcap = inst["rooms"]
    unavail = inst["unavail"]
    curricula = inst["curricula"]

    # x[c, d, p, r] = 1 iff course c has a lecture at (d, p) in room r
    x = {}
    c_dp = defaultdict(list)
    r_dp = defaultdict(list)
    t_dp = defaultdict(list)
    q_dp = defaultdict(list)
    c_d = defaultdict(list)
    c_r = defaultdict(list)
    obj_terms = []

    for cid in c_list:
        c = courses[cid]
        c_vars = []
        for d in range(days):
            for p in range(ppd):
                if (d, p) in unavail.get(cid, set()):
                    continue
                for ri, rid in enumerate(r_list):
                    v = model.NewBoolVar(f"x_{cid}_{d}_{p}_{ri}")
                    x[(cid, d, p, ri)] = v
                    c_vars.append(v)
                    c_dp[(cid, d, p)].append(v)
                    r_dp[(ri, d, p)].append(v)
                    t_dp[(c["teacher"], d, p)].append(v)
                    for q in inst["courseCurrs"].get(cid, []):
                        q_dp[(q, d, p)].append(v)
                    c_d[(cid, d)].append(v)
                    c_r[(cid, ri)].append(v)
                    excess = c["students"] - rcap[rid]
                    if excess > 0:
                        obj_terms.append(excess * v)
        model.Add(sum(c_vars) == c["lectures"])

    # Hard constraints
    for vs in c_dp.values():
        if len(vs) > 1:
            model.AddAtMostOne(vs)
    for vs in r_dp.values():
        if len(vs) > 1:
            model.AddAtMostOne(vs)
    for vs in t_dp.values():
        if len(vs) > 1:
            model.AddAtMostOne(vs)
    for vs in q_dp.values():
        if len(vs) > 1:
            model.AddAtMostOne(vs)

    # Soft: MinWorkingDays (w=5) & RoomStability (w=1)
    for cid in c_list:
        c = courses[cid]
        d_used = []
        for d in range(days):
            vs = c_d.get((cid, d), [])
            if vs:
                dv = model.NewBoolVar(f"du_{cid}_{d}")
                model.AddMaxEquality(dv, vs)
                d_used.append(dv)
        deficit = model.NewIntVar(0, c["minDays"], f"mwd_{cid}")
        model.Add(deficit >= c["minDays"] - sum(d_used))
        obj_terms.append(5 * deficit)

        r_used = []
        for ri in range(len(r_list)):
            vs = c_r.get((cid, ri), [])
            if vs:
                rv = model.NewBoolVar(f"ru_{cid}_{ri}")
                model.AddMaxEquality(rv, vs)
                r_used.append(rv)
        extra_r = model.NewIntVar(0, len(r_list), f"rs_{cid}")
        model.Add(extra_r >= sum(r_used) - 1)
        obj_terms.append(extra_r)

    # Soft: CurriculumCompactness (w=2 per isolated lecture)
    for q in inst["currList"]:
        for d in range(days):
            occ = []
            for p in range(ppd):
                vs = q_dp.get((q, d, p), [])
                if vs:
                    ov = model.NewBoolVar(f"qo_{q}_{d}_{p}")
                    model.Add(ov == sum(vs))
                    occ.append(ov)
                else:
                    occ.append(None)
            for p in range(ppd):
                if occ[p] is None:
                    continue
                iso = model.NewBoolVar(f"qi_{q}_{d}_{p}")
                lhs = occ[p]
                if p > 0 and occ[p - 1] is not None:
                    lhs = lhs - occ[p - 1]
                if p + 1 < ppd and occ[p + 1] is not None:
                    lhs = lhs - occ[p + 1]
                model.Add(iso >= lhs)
                obj_terms.append(2 * iso)

    model.Minimize(sum(obj_terms))
    build_ms = round((time.perf_counter() - t0) * 1000, 1)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit_s)
    solver.parameters.num_search_workers = int(workers)
    solver.parameters.random_seed = 42
    t1 = time.perf_counter()
    status = solver.Solve(model)
    solve_ms = round((time.perf_counter() - t1) * 1000, 1)
    feas = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)

    ev = None
    if feas:
        assign = []
        lec_course = []
        for (cid, d, p, ri), v in x.items():
            if solver.Value(v) == 1:
                assign.append((d, p, ri))
                lec_course.append(cid)
        ev = evaluate_itc2007(inst, assign, lec_course)

    return {
        "timeLimitSec": time_limit_s,
        "status": solver.StatusName(status),
        "buildMs": build_ms,
        "solveMs": solve_ms,
        "objective": int(round(solver.ObjectiveValue())) if feas else None,
        "bestBound": int(round(solver.BestObjectiveBound())) if feas else None,
        "eval": ev,
    }


def solve_itc_mn_lahc(inst: dict, time_limit_s: float = 10.0, seed: int = 42) -> dict:
    """Our lean core (DSATUR + MN-LAHC L=65 + SA reheating) adapted directly to standard ITC-2007 CB-CTT."""
    rng = random.Random(seed)
    t0 = time.perf_counter()
    days, ppd = inst["days"], inst["ppd"]
    n_rooms = len(inst["roomList"])
    r_list = inst["roomList"]
    rcap = [inst["rooms"][r] for r in r_list]
    courses = inst["courses"]
    unavail = inst["unavail"]
    c_currs = inst["courseCurrs"]

    # Build lecture list
    lec_course: list[str] = []
    for cid in inst["courseList"]:
        for _ in range(courses[cid]["lectures"]):
            lec_course.append(cid)
    n_lecs = len(lec_course)

    # Precompute course indices & conflicts
    c_to_idx = {c: i for i, c in enumerate(inst["courseList"])}
    q_to_idx = {q: i for i, q in enumerate(inst["currList"])}
    t_list = sorted({c["teacher"] for c in courses.values()})
    t_to_idx = {t: i for i, t in enumerate(t_list)}

    lec_ci = [c_to_idx[cid] for cid in lec_course]
    lec_ti = [t_to_idx[courses[cid]["teacher"]] for cid in lec_course]
    lec_qs = [[q_to_idx[q] for q in c_currs.get(cid, [])] for cid in lec_course]
    lec_stud = [courses[cid]["students"] for cid in lec_course]
    lec_unavail = [unavail.get(cid, set()) for cid in lec_course]

    n_courses = len(inst["courseList"])
    n_teachers = len(t_list)
    n_currs = len(inst["currList"])
    n_slots = days * ppd

    # Occupancy tables
    room_slot = [[-1] * n_rooms for _ in range(n_slots)]
    t_busy = [[0] * n_slots for _ in range(n_teachers)]
    c_busy = [[0] * n_slots for _ in range(n_courses)]
    q_busy = [[0] * n_slots for _ in range(n_currs)]

    # Stage 1: Constructive DSATUR-style hardest-first (with randomized restarts on dead-end)
    assign = [(-1, -1, -1)] * n_lecs
    valid_slots_per_c = [
        [d * ppd + p for d in range(days) for p in range(ppd) if (d, p) not in unavail.get(cid, set())]
        for cid in inst["courseList"]
    ]

    placed_all = False
    for attempt in range(40):
        for s in range(n_slots):
            for r in range(n_rooms):
                room_slot[s][r] = -1
        for i in range(n_teachers):
            for s in range(n_slots):
                t_busy[i][s] = 0
        for i in range(n_courses):
            for s in range(n_slots):
                c_busy[i][s] = 0
        for i in range(n_currs):
            for s in range(n_slots):
                q_busy[i][s] = 0

        order = list(range(n_lecs))
        order.sort(key=lambda i: (len(valid_slots_per_c[lec_ci[i]]), -len(lec_qs[i]), rng.random()))
        ok = True
        for i in order:
            ci, ti, qs, st = lec_ci[i], lec_ti[i], lec_qs[i], lec_stud[i]
            best_cand = None
            best_sc = 10**9
            for sl in valid_slots_per_c[ci]:
                if t_busy[ti][sl] or c_busy[ci][sl]:
                    continue
                if any(q_busy[q][sl] for q in qs):
                    continue
                for r in range(n_rooms):
                    if room_slot[sl][r] != -1:
                        continue
                    cap_pen = max(0, st - rcap[r])
                    sc = cap_pen * 10 + rng.random() * 2.0
                    if sc < best_sc:
                        best_sc = sc
                        best_cand = (sl, r)
            if best_cand is None:
                ok = False
                break
            sl, r = best_cand
            room_slot[sl][r] = i
            t_busy[ti][sl] = 1
            c_busy[ci][sl] = 1
            for q in qs:
                q_busy[q][sl] = 1
            assign[i] = (sl // ppd, sl % ppd, r)
        if ok:
            placed_all = True
            break

    if not placed_all:
        return {"feasible": False, "elapsedMs": round((time.perf_counter() - t0) * 1000, 1), "totalSoft": None}

    # Fast soft-cost tracker
    c_day_cnt = [[0] * days for _ in range(n_courses)]
    c_room_cnt = [[0] * n_rooms for _ in range(n_courses)]
    for i, (d, p, r) in enumerate(assign):
        ci = lec_ci[i]
        c_day_cnt[ci][d] += 1
        c_room_cnt[ci][r] += 1

    c_min_days = [courses[cid]["minDays"] for cid in inst["courseList"]]

    def full_soft_cost():
        sc = 0
        for i, (d, p, r) in enumerate(assign):
            ex = lec_stud[i] - rcap[r]
            if ex > 0:
                sc += ex
        for ci in range(n_courses):
            du = sum(1 for x in c_day_cnt[ci] if x > 0)
            if du < c_min_days[ci]:
                sc += 5 * (c_min_days[ci] - du)
            ru = sum(1 for x in c_room_cnt[ci] if x > 0)
            if ru > 1:
                sc += ru - 1
        for q in range(n_currs):
            qb = q_busy[q]
            for d in range(days):
                base = d * ppd
                for p in range(ppd):
                    if qb[base + p]:
                        left = qb[base + p - 1] if p > 0 else 0
                        right = qb[base + p + 1] if p + 1 < ppd else 0
                        if not left and not right:
                            sc += 2
        return sc

    cur_cost = full_soft_cost()
    best_cost = cur_cost
    best_assign = list(assign)

    # Stage 2: MN-LAHC (L = 65) + geometric SA reheating across 3 core neighborhoods (single move, room change, Kempe/pair swap)
    L = 65
    lahc = [cur_cost] * L
    T0, T = 2.5, 2.5
    alpha = 0.9997
    iters = 0
    stagnant = 0

    while (time.perf_counter() - t0) < time_limit_s:
        iters += 1
        op = rng.random()
        if op < 0.60:
            # Neighborhood 1: Single-lecture relocation to free feasible (slot, room)
            i = rng.randrange(n_lecs)
            ci, ti, qs = lec_ci[i], lec_ti[i], lec_qs[i]
            od, op_, or_ = assign[i]
            osl = od * ppd + op_
            vslots = valid_slots_per_c[ci]
            nsl = vslots[rng.randrange(len(vslots))]
            nr = rng.randrange(n_rooms)
            if nsl == osl and nr == or_:
                continue
            if room_slot[nsl][nr] != -1:
                continue
            if nsl != osl:
                if t_busy[ti][nsl] or c_busy[ci][nsl] or any(q_busy[q][nsl] for q in qs):
                    continue
            # Apply tentatively
            nd, np_ = nsl // ppd, nsl % ppd
            room_slot[osl][or_] = -1
            room_slot[nsl][nr] = i
            if nsl != osl:
                t_busy[ti][osl] = 0; t_busy[ti][nsl] = 1
                c_busy[ci][osl] = 0; c_busy[ci][nsl] = 1
                for q in qs:
                    q_busy[q][osl] = 0; q_busy[q][nsl] = 1
            c_day_cnt[ci][od] -= 1; c_day_cnt[ci][nd] += 1
            c_room_cnt[ci][or_] -= 1; c_room_cnt[ci][nr] += 1
            assign[i] = (nd, np_, nr)
            nc = full_soft_cost()
            v_idx = iters % L
            accept = (nc <= cur_cost) or (nc <= lahc[v_idx]) or (rng.random() < math.exp(-(nc - cur_cost) / max(0.05, T)))
            if accept:
                cur_cost = nc
                if nc < best_cost:
                    best_cost = nc
                    best_assign = list(assign)
                    stagnant = 0
                else:
                    stagnant += 1
            else:
                # Rollback
                assign[i] = (od, op_, or_)
                room_slot[nsl][nr] = -1
                room_slot[osl][or_] = i
                if nsl != osl:
                    t_busy[ti][nsl] = 0; t_busy[ti][osl] = 1
                    c_busy[ci][nsl] = 0; c_busy[ci][osl] = 1
                    for q in qs:
                        q_busy[q][nsl] = 0; q_busy[q][osl] = 1
                c_day_cnt[ci][nd] -= 1; c_day_cnt[ci][od] += 1
                c_room_cnt[ci][nr] -= 1; c_room_cnt[ci][or_] += 1
                stagnant += 1
            lahc[v_idx] = cur_cost
        else:
            # Neighborhood 2: Pair swap between 2 lectures
            i = rng.randrange(n_lecs)
            j = rng.randrange(n_lecs)
            if i == j or lec_ci[i] == lec_ci[j]:
                continue
            ci, ti, qsi = lec_ci[i], lec_ti[i], lec_qs[i]
            cj, tj, qsj = lec_ci[j], lec_ti[j], lec_qs[j]
            di, pi, ri = assign[i]
            dj, pj, rj = assign[j]
            si, sj = di * ppd + pi, dj * ppd + pj
            if si == sj:
                # Pure room swap at same slot — always hard-feasible!
                room_slot[si][ri] = j; room_slot[si][rj] = i
                c_room_cnt[ci][ri] -= 1; c_room_cnt[ci][rj] += 1
                c_room_cnt[cj][rj] -= 1; c_room_cnt[cj][ri] += 1
                assign[i] = (di, pi, rj); assign[j] = (dj, pj, ri)
                nc = full_soft_cost()
                v_idx = iters % L
                accept = (nc <= cur_cost) or (nc <= lahc[v_idx]) or (rng.random() < math.exp(-(nc - cur_cost) / max(0.05, T)))
                if accept:
                    cur_cost = nc
                    if nc < best_cost:
                        best_cost = nc; best_assign = list(assign); stagnant = 0
                    else:
                        stagnant += 1
                else:
                    room_slot[si][ri] = i; room_slot[si][rj] = j
                    c_room_cnt[ci][rj] -= 1; c_room_cnt[ci][ri] += 1
                    c_room_cnt[cj][ri] -= 1; c_room_cnt[cj][rj] += 1
                    assign[i] = (di, pi, ri); assign[j] = (dj, pj, rj)
                    stagnant += 1
                lahc[v_idx] = cur_cost
            else:
                if (dj, pj) in lec_unavail[i] or (di, pi) in lec_unavail[j]:
                    continue
                # Remove both temporarily to test swap feasibility cleanly
                t_busy[ti][si] = 0; c_busy[ci][si] = 0
                for q in qsi: q_busy[q][si] = 0
                t_busy[tj][sj] = 0; c_busy[cj][sj] = 0
                for q in qsj: q_busy[q][sj] = 0
                ok_swap = (
                    not t_busy[ti][sj] and not c_busy[ci][sj] and not any(q_busy[q][sj] for q in qsi)
                    and not t_busy[tj][si] and not c_busy[cj][si] and not any(q_busy[q][si] for q in qsj)
                )
                if not ok_swap:
                    t_busy[ti][si] = 1; c_busy[ci][si] = 1
                    for q in qsi: q_busy[q][si] = 1
                    t_busy[tj][sj] = 1; c_busy[cj][sj] = 1
                    for q in qsj: q_busy[q][sj] = 1
                    continue
                # Commit tentatively
                t_busy[ti][sj] = 1; c_busy[ci][sj] = 1
                for q in qsi: q_busy[q][sj] = 1
                t_busy[tj][si] = 1; c_busy[cj][si] = 1
                for q in qsj: q_busy[q][si] = 1
                room_slot[si][ri] = j; room_slot[sj][rj] = i
                c_day_cnt[ci][di] -= 1; c_day_cnt[ci][dj] += 1
                c_day_cnt[cj][dj] -= 1; c_day_cnt[cj][di] += 1
                c_room_cnt[ci][ri] -= 1; c_room_cnt[ci][rj] += 1
                c_room_cnt[cj][rj] -= 1; c_room_cnt[cj][ri] += 1
                assign[i] = (dj, pj, rj); assign[j] = (di, pi, ri)
                nc = full_soft_cost()
                v_idx = iters % L
                accept = (nc <= cur_cost) or (nc <= lahc[v_idx]) or (rng.random() < math.exp(-(nc - cur_cost) / max(0.05, T)))
                if accept:
                    cur_cost = nc
                    if nc < best_cost:
                        best_cost = nc; best_assign = list(assign); stagnant = 0
                    else:
                        stagnant += 1
                else:
                    t_busy[ti][sj] = 0; c_busy[ci][sj] = 0
                    for q in qsi: q_busy[q][sj] = 0
                    t_busy[tj][si] = 0; c_busy[cj][si] = 0
                    for q in qsj: q_busy[q][si] = 0
                    t_busy[ti][si] = 1; c_busy[ci][si] = 1
                    for q in qsi: q_busy[q][si] = 1
                    t_busy[tj][sj] = 1; c_busy[cj][sj] = 1
                    for q in qsj: q_busy[q][sj] = 1
                    room_slot[si][ri] = i; room_slot[sj][rj] = j
                    c_day_cnt[ci][dj] -= 1; c_day_cnt[ci][di] += 1
                    c_day_cnt[cj][di] -= 1; c_day_cnt[cj][dj] += 1
                    c_room_cnt[ci][rj] -= 1; c_room_cnt[ci][ri] += 1
                    c_room_cnt[cj][ri] -= 1; c_room_cnt[cj][rj] += 1
                    assign[i] = (di, pi, ri); assign[j] = (dj, pj, rj)
                    stagnant += 1
                lahc[v_idx] = cur_cost

        T = max(0.05, T * alpha)
        if stagnant > 15000:
            T = T0
            stagnant = 0

    ev = evaluate_itc2007(inst, best_assign, lec_course)
    return {
        "seed": seed,
        "iters": iters,
        "elapsedMs": round((time.perf_counter() - t0) * 1000, 1),
        "eval": ev,
    }


def main():
    out = {"instances": []}
    for name in ("comp01", "comp02", "comp04", "comp05", "comp08"):
        inst = parse_ctt(ITC_DIR / f"{name}.ctt")
        n_lecs = sum(c["lectures"] for c in inst["courses"].values())
        print(f"\n=== ITC-2007 {name} ({inst['name']}: {len(inst['courseList'])} courses, {n_lecs} lectures, {len(inst['roomList'])} rooms, BKS={BKS[name]}) ===")
        cp10 = solve_itc_cpsat(inst, 10.0, 8)
        cp60 = solve_itc_cpsat(inst, 60.0, 8)
        print(f"  CP-SAT 10s: {cp10['status']} obj={cp10['objective']} bnd={cp10['bestBound']} | 60s: {cp60['status']} obj={cp60['objective']} bnd={cp60['bestBound']}")
        mn_runs = [solve_itc_mn_lahc(inst, 10.0, s) for s in (11, 22, 42)]
        mn_costs = [r["eval"]["totalSoft"] for r in mn_runs if r.get("eval") and r["eval"]["feasible"]]
        mn_best = min(mn_costs) if mn_costs else None
        mn_mean = round(sum(mn_costs) / len(mn_costs), 2) if mn_costs else None
        print(f"  MN-LAHC 10s (3 seeds): best={mn_best} mean={mn_mean} costs={mn_costs}")
        out["instances"].append({
            "id": name,
            "name": inst["name"],
            "courses": len(inst["courseList"]),
            "lectures": n_lecs,
            "rooms": len(inst["roomList"]),
            "bks": BKS[name],
            "cpsat10s": cp10,
            "cpsat60s": cp60,
            "mnLahc10s": {"best": mn_best, "mean": mn_mean, "runs": mn_runs},
        })
    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved -> {OUT_JSON}")


if __name__ == "__main__":
    main()
