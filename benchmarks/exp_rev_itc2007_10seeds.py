"""
Revision Experiment R3: Multi-Seed (n = 10) ITC-2007 CB-CTT Evaluation
Runs 10 independent seeds [11,22,33,42,55,66,77,88,99,101] per instance on comp01, comp02, comp04, comp05, comp08
(10 s cap, same standalone Python MN-LAHC prototype as exp3_itc2007_benchmark.py) in parallel across 5 workers.
Reports: feasible k/10, mean, SD, median, IQR, best, worst, and runtime.
Output: revisi/results/rev_itc2007_10seeds.json
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from exp3_itc2007_benchmark import BKS, ITC_DIR, parse_ctt, solve_itc_mn_lahc

INSTANCES = ["comp01", "comp02", "comp04", "comp05", "comp08"]
SEEDS = [11, 22, 33, 42, 55, 66, 77, 88, 99, 101]


def run_instance_10(name: str) -> tuple[str, dict]:
    inst = parse_ctt(ITC_DIR / f"{name}.ctt")
    runs = []
    for seed in SEEDS:
        res = solve_itc_mn_lahc(inst, time_limit_s=10.0, seed=seed)
        runs.append({"seed": seed, **res})
    feas = [
        r["eval"]["totalSoft"]
        for r in runs
        if r.get("eval") and r["eval"].get("feasible") and r["eval"].get("totalSoft") is not None
    ]
    if feas:
        arr = np.array(feas, dtype=float)
        summary = {
            "bks": BKS[name],
            "feasibleCount": len(feas),
            "totalSeeds": len(SEEDS),
            "best": int(arr.min()),
            "worst": int(arr.max()),
            "mean": round(float(arr.mean()), 1),
            "sd": round(float(arr.std(ddof=1)), 1) if len(arr) > 1 else 0.0,
            "median": round(float(np.median(arr)), 1),
            "q25": round(float(np.percentile(arr, 25)), 1),
            "q75": round(float(np.percentile(arr, 75)), 1),
            "gapBestVsBksAbs": int(arr.min() - BKS[name]),
            "gapBestVsBksPct": round(float((arr.min() - BKS[name]) / BKS[name] * 100.0), 1),
        }
    else:
        summary = {
            "bks": BKS[name],
            "feasibleCount": 0,
            "totalSeeds": len(SEEDS),
            "best": None, "worst": None, "mean": None, "sd": None,
            "median": None, "q25": None, "q75": None,
            "gapBestVsBksAbs": None, "gapBestVsBksPct": None,
        }
    return name, {"summary": summary, "runs": runs}


def main():
    print("[R3] Running 10-seed ITC-2007 CB-CTT (5 instances x 10 seeds x 10 s, 5 parallel workers)...")
    results = {}
    with ProcessPoolExecutor(max_workers=5) as ex:
        for name, data in ex.map(run_instance_10, INSTANCES):
            results[name] = data
            s = data["summary"]
            print(f"  {name}: feas={s['feasibleCount']}/10 | best={s['best']} med={s['median']} mean={s['mean']}+/-{s['sd']} worst={s['worst']} | BKS={s['bks']}")
    out_path = ROOT / "results" / "rev_itc2007_10seeds.json"
    out_path.write_text(json.dumps({"seeds": SEEDS, "timeLimitSec": 10.0, "instances": results}, indent=2), encoding="utf-8")
    print(f"Saved -> {out_path}")


if __name__ == "__main__":
    main()
