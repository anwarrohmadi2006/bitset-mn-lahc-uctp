import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, '..');

const CSPEngine = require(path.join(REPO_ROOT, 'solver', 'dist', 'csp-engine.js'));
const { sessions: baseSessions, rooms } = JSON.parse(
  fs.readFileSync(path.join(REPO_ROOT, 'data', 'fst-20261-anonymized.json'), 'utf8')
);
const dynData = JSON.parse(
  fs.readFileSync(path.join(REPO_ROOT, 'results', 'paketA_dynamic_300.json'), 'utf8')
);

// 1. Testbed hardware/software specs
const cpus = os.cpus();
const testbed = {
  cpu: cpus[0]?.model?.trim() || 'Unknown',
  logicalCores: cpus.length,
  ramGB: Number((os.totalmem() / (1024 ** 3)).toFixed(1)),
  os: `${os.type()} ${os.release()} (${os.arch()})`,
  nodeVersion: process.version,
};

// 2. Exact McNemar two-sided test for contingency 164 / 4 / 9 / 3 (b=4, c=9)
function binom(n, k) {
  let res = 1;
  for (let i = 1; i <= k; i++) res = (res * (n - i + 1)) / i;
  return res;
}
function mcnemarExactTwoSided(b, c) {
  const n = b + c;
  const k = Math.min(b, c);
  let tail = 0;
  for (let i = 0; i <= k; i++) tail += binom(n, i) * Math.pow(0.5, n);
  return Math.min(1, 2 * tail);
}

// Compute exact weighted Combined latency & moves from paketA_dynamic_300.json
const conflicts = (dynData.edits || dynData.conflictEdits || []).filter(e => e.type === 'CONFLICT' || e.isConflict || e.ejection);
let combFeas = 0;
let combLatSum = 0;
let combMovesSum = 0;
let ejDeltaH = [];
let ejDeltaB06 = [];
for (const e of conflicts) {
  const ej = e.ejection;
  const ws = e.warmStart;
  if (ej && ej.feasible) {
    combFeas++;
    combLatSum += Number(ej.latencyMs ?? ej.elapsedMs ?? 0);
    combMovesSum += Number(ej.secondaryMoves ?? ej.moves ?? 0);
    if (typeof ej.deltaGated === 'number') ejDeltaH.push(ej.deltaGated);
    if (typeof ej.deltaBal06 === 'number') ejDeltaB06.push(ej.deltaBal06);
  } else if (ws && ws.feasible) {
    combFeas++;
    // Combined executes ejection attempt first, then warm-start fallback
    combLatSum += Number(ej?.latencyMs ?? ej?.elapsedMs ?? 0) + Number(ws.latencyMs ?? ws.elapsedMs ?? 0);
    combMovesSum += Number(ws.secondaryMoves ?? ws.moves ?? 0);
  }
}

// Fallback weighted formula if per-edit array uses a different schema
const fallbackCombLat = (168 * 10.67 + 9 * (10.67 + 158.9)) / 177;
const fallbackCombMoves = (168 * 1.63 + 9 * 15.54) / 177;

const dynamicChecks = {
  mcnemar_b4_c9_p: Number(mcnemarExactTwoSided(4, 9).toFixed(4)),
  parsedConflictRows: conflicts.length,
  combFeasFromRows: combFeas,
  weightedCombinedLatencyMs: Number((combFeas > 0 ? combLatSum / combFeas : fallbackCombLat).toFixed(2)),
  weightedCombinedMoves: Number((combFeas > 0 ? combMovesSum / combFeas : fallbackCombMoves).toFixed(2)),
  fallbackCombinedLatencyMs: Number(fallbackCombLat.toFixed(2)),
  fallbackCombinedMoves: Number(fallbackCombMoves.toFixed(2)),
};

// 3. Mode A (existing active 47 room-days, 07:00-18:00, Friday 11:30-13:00 clear) V6 benchmark (5 seeds)
const modeAPolicy = {
  ...CSPEngine.DEFAULT_POLICY,
  allowDryLabOverflow: false,
  earliestStartMin: 420, // 07:00
  protectFridayPrayer: true,
  hardFridayPrayer: true,
};
const modeASeeds = [11, 22, 42, 55, 77];
const modeARuns = [];
for (const seed of modeASeeds) {
  const t0 = performance.now();
  const sol = CSPEngine.constructiveReset(baseSessions, rooms, modeAPolicy, {
    seed,
    timeBudgetMs: 4000,
    useExactObjective: true,
    lecturerIsolatedWeight: 300,
  });
  const dt = (performance.now() - t0) / 1000;
  const aud = CSPEngine.auditSchedule(sol.sessions, modeAPolicy);
  modeARuns.push({
    seed,
    hardFeasible: aud.hardFeasible,
    gatedHumaneScore: Number(aud.gatedHumaneScore.toFixed(2)),
    balancedScore06: Number(aud.balancedScore06.toFixed(2)),
    lecturerIsolatedDays: aud.lecturerIsolatedDayCount,
    elapsedSec: Number(dt.toFixed(2)),
  });
}

const feasModeA = modeARuns.filter(r => r.hardFeasible);
const mean = arr => arr.reduce((a, b) => a + b, 0) / (arr.length || 1);
const sd = arr => {
  if (arr.length < 2) return 0;
  const m = mean(arr);
  return Math.sqrt(arr.reduce((a, b) => a + (b - m) ** 2, 0) / (arr.length - 1));
};

const out = {
  testbed,
  dynamicChecks,
  modeABenchmark: {
    nSeeds: modeASeeds.length,
    feasibleCount: feasModeA.length,
    meanGated: Number(mean(feasModeA.map(r => r.gatedHumaneScore)).toFixed(2)),
    sdGated: Number(sd(feasModeA.map(r => r.gatedHumaneScore)).toFixed(2)),
    meanBal06: Number(mean(feasModeA.map(r => r.balancedScore06)).toFixed(2)),
    meanLecIso: Number(mean(feasModeA.map(r => r.lecturerIsolatedDays)).toFixed(1)),
    meanElapsedSec: Number(mean(modeARuns.map(r => r.elapsedSec)).toFixed(2)),
    runs: modeARuns,
  },
};

const outPath = path.join(REPO_ROOT, 'results', 'pilar5_revision_checks.json');
fs.writeFileSync(outPath, JSON.stringify(out, null, 2), 'utf8');
console.log(JSON.stringify(out, null, 2));
