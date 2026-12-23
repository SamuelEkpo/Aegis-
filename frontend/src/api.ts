// API base resolution (PWA): user-saved override > VITE_API_BASE build env > same origin.
// The override lets the installed PWA point at a reachable backend
// (e.g. http://127.0.0.1:8000 Termux on the same phone, or a deployed API URL).
const ENV_BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/+$/, '');

export function validApiBase(value: string): string | null {
  const v = value.trim().replace(/\/+$/, '');
  if (!v) return ''; // empty = use build-time default / same origin
  try {
    const u = new URL(v);
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return null;
    return v;
  } catch {
    return null;
  }
}

export function getApiBase(): string {
  const saved = localStorage.getItem('aegis_api_base');
  // A blank saved value must NOT override the deployed VITE_API_BASE:
  // that trap silently pointed the installed PWA at the static Vercel
  // origin, where every API call fails. Blank means "no override".
  if (saved) {
    const valid = validApiBase(saved);
    if (valid) return valid;
  }
  return ENV_BASE;
}

export function setApiBase(value: string): boolean {
  const valid = validApiBase(value);
  if (valid === null) return false; // never persist an invalid base
  if (!valid) localStorage.removeItem('aegis_api_base');
  else localStorage.setItem('aegis_api_base', valid);
  return true;
}

export type Token = { access_token: string; refresh_token: string; token_type: string; expires_in: number };

// Session persistence for the installed PWA: the short-lived access token
// stays in sessionStorage; the rotating refresh token is kept in
// localStorage so closing/relaunching the installed app on the phone does
// not force a fresh Google sign-in every time. The backend rotates the
// refresh token on every use and revokes the whole family if a rotated-out
// token is replayed, which bounds the damage if it ever leaks. (Residual
// risk: it is JavaScript-readable; httpOnly-cookie auth is the long-term
// fix and needs a same-site backend domain.)
export function saveTokens(t: Token) {
  sessionStorage.setItem('aegis_token', t.access_token);
  if (t.refresh_token) localStorage.setItem('aegis_refresh_token', t.refresh_token);
  localStorage.removeItem('aegis_token'); // legacy location, never used
}

export function clearTokens() {
  sessionStorage.removeItem('aegis_token');
  localStorage.removeItem('aegis_token');
  localStorage.removeItem('aegis_refresh_token');
}

export function hasSession(): boolean {
  return !!(sessionStorage.getItem('aegis_token') || localStorage.getItem('aegis_refresh_token'));
}

function friendlyError(status: number, body: string): string {
  try {
    const d = JSON.parse(body)?.detail;
    if (typeof d === 'string') return d;
    if (Array.isArray(d) && d[0]?.msg) return d[0].msg;
  } catch { /* not JSON */ }
  return body || `Request failed (${status})`;
}

async function raw(path: string, opts: RequestInit, token: string | null): Promise<Response> {
  try {
    return await fetch(getApiBase() + path, {
      ...opts,
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}), ...opts.headers },
    });
  } catch {
    throw new Error(`Cannot reach AEGIS backend at ${getApiBase() || location.origin}. Check your connection and the API base URL.`);
  }
}

// Single-flight refresh: parallel 401s (and React StrictMode double
// effects) must share ONE refresh call, because the backend treats a
// second use of the same refresh token as replay and revokes the family.
let refreshing: Promise<boolean> | null = null;
export function refreshSession(): Promise<boolean> {
  if (refreshing) return refreshing;
  const rt = localStorage.getItem('aegis_refresh_token');
  if (!rt) return Promise.resolve(false);
  refreshing = (async () => {
    try {
      const r = await raw('/api/v1/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token: rt }) }, null);
      if (!r.ok) { clearTokens(); return false; }
      saveTokens(await r.json());
      return true;
    } catch {
      return false; // network blip: keep tokens, let the caller surface it
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

async function req<T>(path: string, opts: RequestInit = {}, retry = true): Promise<T> {
  const r = await raw(path, opts, sessionStorage.getItem('aegis_token'));
  if (r.status === 401 && retry && !path.startsWith('/api/v1/auth/')) {
    if (await refreshSession()) return req<T>(path, opts, false);
  }
  if (!r.ok) throw new Error(friendlyError(r.status, await r.text()));
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  google: (id_token: string) => req<Token>('/api/v1/auth/google', { method: 'POST', body: JSON.stringify({ id_token, device_label: navigator.userAgent.slice(0, 60), platform: 'web' }) }),
  sessions: () => req<any>('/api/v1/auth/sessions'),
  revokeSession: (id: string) => req<void>(`/api/v1/auth/sessions/${id}`, { method: 'DELETE' }),
  emergencyStop: () => req<any>('/api/v1/tools/emergency-stop', { method: 'POST' }),
  emergencyResume: () => req<any>('/api/v1/tools/emergency-stop/resume', { method: 'POST' }),
  emergencyStatus: () => req<any>('/api/v1/tools/emergency-stop'),
  revoke: () => req<void>('/api/v1/auth/revoke', { method: 'POST' }),
  chat: (content: string, conversationId?: string | null) =>
    req<any>('/api/v1/assistant/chat', { method: 'POST', body: JSON.stringify({ content, ...(conversationId ? { conversation_id: conversationId } : {}) }) }),
  // Phase 2 streaming chat (SSE). onDelta fires per token chunk; resolves
  // with the full reply. Throws on transport/provider error so the caller
  // can fall back to non-streaming chat() only if nothing was received.
  chatStream: async (content: string, conversationId: string | null | undefined,
                     onDelta: (text: string) => void) => {
    const body = JSON.stringify({ content, ...(conversationId ? { conversation_id: conversationId } : {}) });
    let r = await raw('/api/v1/assistant/chat/stream', { method: 'POST', body }, sessionStorage.getItem('aegis_token'));
    if (r.status === 401 && await refreshSession()) {
      r = await raw('/api/v1/assistant/chat/stream', { method: 'POST', body }, sessionStorage.getItem('aegis_token'));
    }
    if (!r.ok || !r.body) throw new Error(friendlyError(r.status, await r.text().catch(() => '')));
    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '', full = '', provider: string | null = null, model: string | null = null;
    let convId: string | null = conversationId ?? null, stored = false;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split('\n\n');
      buffer = frames.pop() ?? '';
      for (const frame of frames) {
        const line = frame.split('\n').find((l) => l.startsWith('data:'));
        if (!line) continue;
        let ev: any;
        try { ev = JSON.parse(line.slice(5).trim()); } catch { continue; }
        if (ev.type === 'delta') { full += ev.content ?? ''; provider = ev.provider ?? provider; model = ev.model ?? model; onDelta(full); }
        else if (ev.type === 'done') { convId = ev.conversation_id ?? convId; provider = ev.provider ?? provider; model = ev.model ?? model; }
        else if (ev.type === 'stored') { stored = true; convId = ev.conversation_id ?? convId; }
        else if (ev.type === 'error') throw new Error(ev.detail || 'Model provider unavailable');
      }
    }
    return { assistant_message: full || null, provider, model, id: convId, stored };
  },
  conversations: () => req<any[]>('/api/v1/assistant/conversations'),
  providers: () => req<any[]>('/api/v1/assistant/providers'),
  tasks: () => req<any[]>('/api/v1/agent/tasks'),
  createTask: (title: string, description: string) => req<any>('/api/v1/agent/tasks', { method: 'POST', body: JSON.stringify({ title, description, steps: [{ tool_name: 'get_system_status' }] }) }),
  runTask: (id: string) => req<any>(`/api/v1/agent/tasks/${id}/run`, { method: 'POST' }),
  devices: () => req<any[]>('/api/v1/devices/'),
  registerDevice: async () => {
    // Stable per-install fingerprint: only its sha256 leaves the browser.
    let installId = localStorage.getItem('aegis_install_id');
    if (!installId) { installId = crypto.randomUUID(); localStorage.setItem('aegis_install_id', installId); }
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('aegis-device-fp:' + installId));
    const fingerprint_hash = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
    return req<any>('/api/v1/devices/register', { method: 'POST', body: JSON.stringify({ device_name: navigator.userAgent.slice(0, 60), device_type: 'web', platform: 'web', fingerprint_hash }) });
  },
  // Phase 6 device ecosystem: pairing, revoke, commands, handoff, inbox.
  createPairingCode: () => req<any>('/api/v1/devices/pairing-codes', { method: 'POST', body: JSON.stringify({ platform: 'android', permissions: ['notify', 'status', 'sync'] }) }),
  revokeDevice: (id: string) => req<any>(`/api/v1/devices/${id}/revoke`, { method: 'POST' }),
  queueDeviceCommand: (id: string, command_type: string, payload: any = {}, confirmed = false) =>
    req<any>(`/api/v1/devices/${id}/commands`, { method: 'POST', body: JSON.stringify({ command_type, payload, confirmed }) }),
  deviceCommands: (id: string) => req<any[]>(`/api/v1/devices/${id}/commands`),
  createHandoff: (conversationId?: string | null) => req<any>('/api/v1/devices/handoffs', { method: 'POST', body: JSON.stringify({ source_platform: 'web', target_platform: 'android', ...(conversationId ? { conversation_id: conversationId } : {}) }) }),
  redeemHandoff: (code: string) => req<any>('/api/v1/devices/handoffs/redeem', { method: 'POST', body: JSON.stringify({ code }) }),
  notifications: () => req<any>('/api/v1/notifications'),
  markNotificationRead: (id: string) => req<any>(`/api/v1/notifications/${id}/read`, { method: 'POST' }),
  markAllNotificationsRead: () => req<any>('/api/v1/notifications/read-all', { method: 'POST' }),
  jobs: () => req<any[]>('/api/v1/devices/jobs'),
  tools: () => req<any>('/api/v1/tools'),
  executeTool: (tool: string, args: any = {}) => req<any>('/api/v1/tools/execute', { method: 'POST', body: JSON.stringify({ tool, arguments: args }) }),
  approvals: () => req<any>('/api/v1/tools/approvals'),
  approve: (id: string) => req<any>(`/api/v1/tools/approvals/${id}/approve`, { method: 'POST' }),
  deny: (id: string) => req<any>(`/api/v1/tools/approvals/${id}/deny`, { method: 'POST' }),
  // Phase 4 engineering workspace
  projects: () => req<any[]>('/api/v1/engineering/projects'),
  createProject: (name: string, description: string) => req<any>('/api/v1/engineering/projects', { method: 'POST', body: JSON.stringify({ name, description }) }),
  uploadProjectFile: (id: string, path: string, content: string) => req<any>(`/api/v1/engineering/projects/${id}/files`, { method: 'POST', body: JSON.stringify({ files: [{ path, content }] }) }),
  scanProject: (id: string) => req<any>(`/api/v1/engineering/projects/${id}/scan`, { method: 'POST' }),
  projectFindings: (id: string) => req<any[]>(`/api/v1/engineering/projects/${id}/findings`),
  projectNotes: (id: string) => req<any[]>(`/api/v1/engineering/projects/${id}/notes`),
  addProjectNote: (id: string, kind: string, title: string) => req<any>(`/api/v1/engineering/projects/${id}/notes`, { method: 'POST', body: JSON.stringify({ kind, title }) }),
  // Phase 5 memory (lexical BM25 search; no embeddings claimed)
  memories: () => req<any[]>('/api/v1/memory/memories'),
  searchMemories: (q: string) => req<any>(`/api/v1/memory/memories/search?q=${encodeURIComponent(q)}`),
  createMemory: (content: string, kind: string) => req<any>('/api/v1/memory/memories', { method: 'POST', body: JSON.stringify({ content, kind, source: 'pwa' }) }),
  deleteMemory: (id: string) => req<void>(`/api/v1/memory/memories/${id}`, { method: 'DELETE' }),
  exportMemories: () => req<any>('/api/v1/memory/memories/export'),
  outcomeStats: () => req<any>('/api/v1/memory/outcomes/stats'),
  voiceStatus: () => req<any>('/api/v1/voice/status'),
  voiceCommand: (transcript: string) => req<any>('/api/v1/voice/command', { method: 'POST', body: JSON.stringify({ transcript }) }),
  // Phase 7 specialists / MCP / Sentinel / proactive (rule-based, policy-routed)
  specialists: () => req<any>('/api/v1/agents'),
  setSpecialistEnabled: (key: string, enabled: boolean) => req<any>(`/api/v1/agents/${key}`, { method: 'PATCH', body: JSON.stringify({ enabled }) }),
  agentRuns: () => req<any>('/api/v1/agents/runs'),
  mcpTools: () => req<any>('/api/v1/mcp/tools'),
  agentCard: () => req<any>('/api/v1/a2a/agent-card'),
  sentinelDashboard: () => req<any>('/api/v1/sentinel/dashboard'),
  proactiveChecks: () => req<any>('/api/v1/proactive/checks'),
  proactiveEvaluate: () => req<any>('/api/v1/proactive/evaluate', { method: 'POST' }),
  health: () => req<any>('/health'),
};
