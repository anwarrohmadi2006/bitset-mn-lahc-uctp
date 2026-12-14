/**
 * Saintek Schedule — Cloudflare Workers + D1 Schedule Storage API
 * Focused strictly on schedule persistence & revision history (zero R2, zero WhatsApp/Fonnte).
 */

interface SaveSchedulePayload {
  title?: string;
  semester?: string;
  notes?: string;
  sessions?: unknown[];
  nonScheduled?: unknown[];
  rooms?: unknown[];
  policy?: Record<string, unknown>;
  audit?: {
    totalSessions?: number;
    hardConflictCount?: number;
    humaneScore?: number;
    gatedHumaneScore?: number;
    balancedScore03?: number;
    hardFeasible?: boolean;
    [key: string]: unknown;
  };
}

interface VersionBodyPayload {
  expectedVersion?: number;
}

interface ScheduleSummaryRow {
  id: string;
  title: string;
  semester: string;
  notes: string;
  is_active: number;
  version?: number;
  total_sessions: number;
  conflict_count: number;
  comfort_score: number;
  created_at: string;
  updated_at: string;
}

interface ScheduleFullRow extends ScheduleSummaryRow {
  policy_json: string;
  audit_json: string;
  sessions_json: string;
  non_scheduled_json: string;
  rooms_json: string;
}

function corsHeaders(request: Request, env: Env): Record<string, string> {
  const origin = request.headers.get('Origin') || '';
  const fallbackOrigin = String((env as unknown as Record<string, unknown>).APP_PUBLIC_URL || 'https://fst-csp-demo.pages.dev');
  const allowedList = String(env.ALLOWED_ORIGINS || fallbackOrigin)
    .split(',')
    .map((s: string) => s.trim())
    .filter(Boolean);
  const allowOrigin = allowedList.includes(origin) ? origin : allowedList[0] || fallbackOrigin;

  return {
    'Access-Control-Allow-Origin': allowOrigin,
    'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Authorization',
    'Access-Control-Max-Age': '86400',
    Vary: 'Origin',
  };
}

function timingSafeEqualStr(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

function verifyWriteAuth(request: Request, env: Env & { API_WRITE_TOKEN?: string }): boolean {
  const expectedToken = env.API_WRITE_TOKEN;
  if (!expectedToken) return true; // Enforced automatically once secret API_WRITE_TOKEN is provisioned
  const authHeader = request.headers.get('Authorization') || '';
  if (!authHeader.startsWith('Bearer ')) return false;
  const provided = authHeader.slice(7).trim();
  return timingSafeEqualStr(provided, expectedToken);
}

function jsonResponse(
  data: unknown,
  request: Request,
  env: Env,
  status = 200
): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      ...corsHeaders(request, env),
    },
  });
}

function safeJsonParse<T>(raw: string, fallback: T): T {
  try {
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function mapSummary(row: ScheduleSummaryRow) {
  return {
    id: row.id,
    title: row.title,
    semester: row.semester,
    notes: row.notes,
    isActive: row.is_active === 1,
    version: row.version ?? 1,
    totalSessions: row.total_sessions,
    conflictCount: row.conflict_count,
    comfortScore: row.comfort_score,
    createdAt: row.created_at,
    updatedAt: row.updated_at,
  };
}

function mapFullSchedule(row: ScheduleFullRow) {
  return {
    ...mapSummary(row),
    policy: safeJsonParse<Record<string, unknown>>(row.policy_json, {}),
    audit: safeJsonParse<Record<string, unknown>>(row.audit_json, {}),
    sessions: safeJsonParse<unknown[]>(row.sessions_json, []),
    nonScheduled: safeJsonParse<unknown[]>(row.non_scheduled_json, []),
    rooms: safeJsonParse<unknown[]>(row.rooms_json, []),
  };
}

const UUID_OR_ID_RE = /^[a-zA-Z0-9_-]{8,64}$/;

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const pathname = url.pathname;

    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: corsHeaders(request, env) });
    }

    try {
      // 1. Health & D1 connection status
      if (request.method === 'GET' && pathname === '/api/health') {
        const stats = await env.DB.prepare(
          'SELECT COUNT(*) AS saved_count, (SELECT id FROM saved_schedules WHERE is_active = 1 ORDER BY updated_at DESC LIMIT 1) AS active_id FROM saved_schedules'
        ).first<{ saved_count: number; active_id: string | null }>();

        return jsonResponse(
          {
            ok: true,
            service: String((env as unknown as Record<string, unknown>).SERVICE_NAME || 'fst-jadwal-api'),
            storage: 'd1',
            databaseReady: true,
            savedCount: stats?.saved_count ?? 0,
            activeScheduleId: stats?.active_id ?? null,
            timestamp: new Date().toISOString(),
          },
          request,
          env
        );
      }

      // 2. List saved schedules (metadata only — lightweight query)
      if (request.method === 'GET' && pathname === '/api/schedules') {
        const { results } = await env.DB.prepare(
          `SELECT id, title, semester, notes, is_active, version, total_sessions, conflict_count, comfort_score, created_at, updated_at
           FROM saved_schedules
           ORDER BY is_active DESC, updated_at DESC
           LIMIT 30`
        ).all<ScheduleSummaryRow>();

        return jsonResponse(
          {
            ok: true,
            count: results.length,
            schedules: results.map(mapSummary),
          },
          request,
          env
        );
      }

      // 3. Load active (or most recent) saved schedule
      if (request.method === 'GET' && pathname === '/api/schedules/active') {
        const row = await env.DB.prepare(
          `SELECT id, title, semester, notes, is_active, version, total_sessions, conflict_count, comfort_score,
                  policy_json, audit_json, sessions_json, non_scheduled_json, rooms_json, created_at, updated_at
           FROM saved_schedules
           ORDER BY is_active DESC, updated_at DESC
           LIMIT 1`
        ).first<ScheduleFullRow>();

        if (!row) {
          return jsonResponse({ ok: true, schedule: null }, request, env, 200);
        }

        return jsonResponse({ ok: true, schedule: mapFullSchedule(row) }, request, env);
      }

      // 4. Load a specific schedule by ID
      const getMatch = pathname.match(/^\/api\/schedules\/([^/]+)$/);
      if (request.method === 'GET' && getMatch) {
        const id = decodeURIComponent(getMatch[1]);
        if (!UUID_OR_ID_RE.test(id)) {
          return jsonResponse({ ok: false, error: 'ID jadwal tidak valid.' }, request, env, 400);
        }
        const row = await env.DB.prepare(
          `SELECT id, title, semester, notes, is_active, version, total_sessions, conflict_count, comfort_score,
                  policy_json, audit_json, sessions_json, non_scheduled_json, rooms_json, created_at, updated_at
           FROM saved_schedules
           WHERE id = ?`
        )
          .bind(id)
          .first<ScheduleFullRow>();

        if (!row) {
          return jsonResponse({ ok: false, error: 'Jadwal tidak ditemukan.' }, request, env, 404);
        }

        return jsonResponse({ ok: true, schedule: mapFullSchedule(row) }, request, env);
      }

      // 5. Save a new schedule snapshot into D1 (and set it active atomically)
      if (request.method === 'POST' && pathname === '/api/schedules') {
        if (!verifyWriteAuth(request, env)) {
          return jsonResponse({ ok: false, error: 'Autentikasi diperlukan untuk menyimpan jadwal.' }, request, env, 401);
        }
        const body = (await request.json()) as SaveSchedulePayload;
        if (!Array.isArray(body.sessions) || body.sessions.length === 0) {
          return jsonResponse(
            { ok: false, error: 'Data jadwal sesi tidak boleh kosong.' },
            request,
            env,
            400
          );
        }

        const id = crypto.randomUUID();
        const now = new Date().toISOString();
        const title = (body.title || 'Jadwal Kuliah FST').trim().slice(0, 120) || 'Jadwal Kuliah FST';
        const semester = (body.semester || 'Ganjil 2026/2027').trim().slice(0, 60);
        const notes = (body.notes || '').trim().slice(0, 300);
        const totalSessions = Number(body.audit?.totalSessions ?? body.sessions.length) || body.sessions.length;
        const conflictCount = Number(body.audit?.hardConflictCount ?? 0) || 0;
        const comfortScore = Number(body.audit?.gatedHumaneScore ?? body.audit?.humaneScore ?? 0) || 0;

        await env.DB.batch([
          env.DB.prepare('UPDATE saved_schedules SET is_active = 0 WHERE is_active = 1'),
          env.DB.prepare(
            `INSERT INTO saved_schedules (
              id, title, semester, notes, is_active, version, total_sessions, conflict_count, comfort_score,
              policy_json, audit_json, sessions_json, non_scheduled_json, rooms_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, 1, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
          ).bind(
            id,
            title,
            semester,
            notes,
            totalSessions,
            conflictCount,
            comfortScore,
            JSON.stringify(body.policy || {}),
            JSON.stringify(body.audit || {}),
            JSON.stringify(body.sessions),
            JSON.stringify(body.nonScheduled || []),
            JSON.stringify(body.rooms || []),
            now,
            now
          ),
        ]);

        console.log(
          JSON.stringify({
            event: 'schedule_saved_d1',
            id,
            version: 1,
            totalSessions,
            conflictCount,
            comfortScore,
          })
        );

        return jsonResponse(
          {
            ok: true,
            schedule: {
              id,
              title,
              semester,
              notes,
              isActive: true,
              version: 1,
              totalSessions,
              conflictCount,
              comfortScore,
              createdAt: now,
              updatedAt: now,
            },
          },
          request,
          env,
          201
        );
      }

      // 6. Mark a saved schedule as active (with Optimistic Concurrency Control)
      const activateMatch = pathname.match(/^\/api\/schedules\/([^/]+)\/activate$/);
      if (request.method === 'PATCH' && activateMatch) {
        if (!verifyWriteAuth(request, env)) {
          return jsonResponse({ ok: false, error: 'Autentikasi diperlukan untuk mengaktifkan jadwal.' }, request, env, 401);
        }
        const id = decodeURIComponent(activateMatch[1]);
        if (!UUID_OR_ID_RE.test(id)) {
          return jsonResponse({ ok: false, error: 'ID jadwal tidak valid.' }, request, env, 400);
        }
        const body = (await request.json().catch(() => ({}))) as VersionBodyPayload;
        const exists = await env.DB.prepare('SELECT id, version FROM saved_schedules WHERE id = ?')
          .bind(id)
          .first<{ id: string; version: number }>();
        if (!exists) {
          return jsonResponse({ ok: false, error: 'Jadwal tidak ditemukan.' }, request, env, 404);
        }
        if (typeof body.expectedVersion === 'number' && body.expectedVersion !== exists.version) {
          return jsonResponse(
            { ok: false, error: 'Konflik versi jadwal (data telah diubah pengguna lain).', currentVersion: exists.version },
            request,
            env,
            409
          );
        }

        const now = new Date().toISOString();
        const nextVersion = (exists.version ?? 1) + 1;
        await env.DB.batch([
          env.DB.prepare('UPDATE saved_schedules SET is_active = 0 WHERE is_active = 1'),
          env.DB.prepare('UPDATE saved_schedules SET is_active = 1, version = ?, updated_at = ? WHERE id = ? AND version = ?').bind(
            nextVersion,
            now,
            id,
            exists.version ?? 1
          ),
        ]);

        return jsonResponse({ ok: true, activeScheduleId: id, version: nextVersion, updatedAt: now }, request, env);
      }

      // 7. Delete a saved schedule by ID (with optional Optimistic Concurrency Control)
      const deleteMatch = pathname.match(/^\/api\/schedules\/([^/]+)$/);
      if (request.method === 'DELETE' && deleteMatch) {
        if (!verifyWriteAuth(request, env)) {
          return jsonResponse({ ok: false, error: 'Autentikasi diperlukan untuk menghapus jadwal.' }, request, env, 401);
        }
        const id = decodeURIComponent(deleteMatch[1]);
        if (!UUID_OR_ID_RE.test(id)) {
          return jsonResponse({ ok: false, error: 'ID jadwal tidak valid.' }, request, env, 400);
        }
        const body = (await request.json().catch(() => ({}))) as VersionBodyPayload;

        const target = await env.DB.prepare('SELECT id, is_active, version FROM saved_schedules WHERE id = ?')
          .bind(id)
          .first<{ id: string; is_active: number; version: number }>();
        if (!target) {
          return jsonResponse({ ok: false, error: 'Jadwal tidak ditemukan.' }, request, env, 404);
        }
        if (typeof body.expectedVersion === 'number' && body.expectedVersion !== target.version) {
          return jsonResponse(
            { ok: false, error: 'Konflik versi jadwal saat menghapus.', currentVersion: target.version },
            request,
            env,
            409
          );
        }

        await env.DB.prepare('DELETE FROM saved_schedules WHERE id = ? AND version = ?').bind(id, target.version ?? 1).run();

        if (target.is_active === 1) {
          const latest = await env.DB.prepare(
            'SELECT id FROM saved_schedules ORDER BY updated_at DESC LIMIT 1'
          ).first<{ id: string }>();
          if (latest) {
            await env.DB.prepare('UPDATE saved_schedules SET is_active = 1 WHERE id = ?')
              .bind(latest.id)
              .run();
          }
        }

        return jsonResponse({ ok: true, deletedId: id }, request, env);
      }

      return jsonResponse({ ok: false, error: 'Layanan tidak ditemukan.' }, request, env, 404);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      console.error(JSON.stringify({ event: 'worker_error', path: pathname, error: msg }));
      return jsonResponse(
        { ok: false, error: 'Terjadi kendala saat memproses permintaan penyimpanan.' },
        request,
        env,
        500
      );
    }
  },
} satisfies ExportedHandler<Env>;
