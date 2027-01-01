/**
 * Revision Experiment R2B:
 *   1. Internal solver lecturer-equity weight calibration: w_lec in {0, 95, 200, 300, 450, 600}
 *      (n = 10 paired seeds, 6.0 s budget, Obj_S4) -> Pareto trade-off H_gated vs LecIso & H_bal,0.6.
 *   2. Active Policy Mode A (47 room-days, 07:00-18:00, hard Friday prayer) validation on n = 15 paired seeds.
 *   3. Internal penalty-scale perturbation: weightScale in {0.7, 1.0, 1.3} (n = 10 paired seeds, 6.0 s).
 * Output: revisi/results/rev_internal_weight_sweep.json
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

const C = require(path.join(ROOT, 'solver', 'dist', 'csp-engine.js'));
const { sessions: baseSessions, rooms } = JSON.parse(
  fs.readFileSync(path.join(ROOT, 'data', 'fst-20261-anonymized.json'), 'utf8')
);
const modeB = { ...C.DEFAULT_POLICY, allowDryLabOverflow: true, protectFridayPrayer: true, hardFridayPrayer: true };
const modeA = { ...C.DEFAULT_POLICY, allowDryLabOverflow: false, preferredMinStart: 420, protectFridayPrayer: true, hardFridayPrayer: true };

const SEEDS_10 = [11, 22, 33, 42, 55, 66, 77, 88, 99, 101];
const SEEDS_15 = [11, 22, 33, 42, 55, 66, 77, 88, 99, 101, 113, 127, 131, 149, 151];

function meanSd(arr) {
  const m = arr.reduce((a, b) => a + b, 0) / arr.length;
  const v = arr.reduce((a, b) => a + (b - m) ** 2, 0) / Math.max(1, arr.length - 1);
  return { mean: Number(m.toFixed(2)), sd: Number(Math.sqrt(v).toFixed(2)) };
}

console.log('[R2B] 1. Internal w_lec sweep (n=10 seeds, 6.0 s, Obj_S4)...');
const wLecSweep = [];
for (const wl of [0, 95, 200, 300, 450, 600]) {
  const hgs = [], hb03 = [], hb06 = [], liso = [], ciso = [];
  for (const seed of SEEDS_10) {
    const sol = C.constructiveReset(baseSessions, rooms, modeB, {
      seed, timeBudgetMs: 6000, useExactObjective: true, lecturerIsolatedWeight: wl,
    });
    const a = C.auditSchedule(sol.sessions, modeB);
    hgs.push(a.gatedHumaneScore);
    hb03.push(a.balancedScore03);
    hb06.push(a.balancedScore06);
    liso.push(a.lecturerIsolatedDayCount);
    ciso.push(a.isolatedDayCount);
  }
  const row = { w_lec: wl, n: 10, hg: meanSd(hgs), hb03: meanSd(hb03), hb06: meanSd(hb06), lecIso: meanSd(liso), clsIso: meanSd(ciso), rawHg: hgs, rawHb06: hb06, rawLecIso: liso };
  wLecSweep.push(row);
  console.log(`  w_lec=${String(wl).padStart(3)}: Hg=${row.hg.mean}+/-${row.hg.sd} | Hb06=${row.hb06.mean}+/-${row.hb06.sd} | LecIso=${row.lecIso.mean} | ClsIso=${row.clsIso.mean}`);
}

console.log('\n[R2B] 2. Global weightScale sweep ({0.7, 1.0, 1.3}, n=10 seeds, 6.0 s, w_lec=300)...');
const scaleSweep = [];
for (const ws of [0.7, 1.0, 1.3]) {
  const hgs = [], hb06 = [], liso = [];
  for (const seed of SEEDS_10) {
    const sol = C.constructiveReset(baseSessions, rooms, modeB, {
      seed, timeBudgetMs: 6000, useExactObjective: true, lecturerIsolatedWeight: 300, weightScale: ws,
    });
    const a = C.auditSchedule(sol.sessions, modeB);
    hgs.push(a.gatedHumaneScore);
    hb06.push(a.balancedScore06);
    liso.push(a.lecturerIsolatedDayCount);
  }
  const row = { weightScale: ws, n: 10, hg: meanSd(hgs), hb06: meanSd(hb06), lecIso: meanSd(liso), rawHg: hgs, rawHb06: hb06 };
  scaleSweep.push(row);
  console.log(`  scale=${ws}: Hg=${row.hg.mean}+/-${row.hg.sd} | Hb06=${row.hb06.mean}+/-${row.hb06.sd} | LecIso=${row.lecIso.mean}`);
}

console.log('\n[R2B] 3. Active Mode A validation (n=15 seeds, 4.0 s, preferredMinStart=420)...');
const maRuns = [];
for (const seed of SEEDS_15) {
  const t0 = performance.now();
  const sol = C.constructiveReset(baseSessions, rooms, modeA, {
    seed, timeBudgetMs: 4000, useExactObjective: true, lecturerIsolatedWeight: 300,
  });
  const dt = (performance.now() - t0) / 1000;
  const a = C.auditSchedule(sol.sessions, modeA);
  maRuns.push({
    seed, runtimeS: Number(dt.toFixed(2)), hardFeasible: a.hardFeasible,
    hg: a.gatedHumaneScore, hb06: a.balancedScore06, lecIso: a.lecturerIsolatedDayCount,
    early0840: a.earlyBefore0840Count,
  });
}
const modeASummary = {
  n: 15,
  feasibleCount: maRuns.filter((r) => r.hardFeasible).length,
  runtimeMeanS: meanSd(maRuns.map((r) => r.runtimeS)).mean,
  hg: meanSd(maRuns.map((r) => r.hg)),
  hb06: meanSd(maRuns.map((r) => r.hb06)),
  lecIso: meanSd(maRuns.map((r) => r.lecIso)),
  early0840Mean: meanSd(maRuns.map((r) => r.early0840)).mean,
};
console.log('  Mode A (n=15):', JSON.stringify(modeASummary));

const out = { wLecSweep, weightScaleSweep: scaleSweep, modeA15Seeds: { summary: modeASummary, runs: maRuns } };
const outPath = path.join(ROOT, 'results', 'rev_internal_weight_sweep.json');
fs.writeFileSync(outPath, JSON.stringify(out, null, 2));
console.log(`Saved -> ${outPath}`);
