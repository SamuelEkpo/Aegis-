// API base resolution (PWA): user-saved override > VITE_API_BASE build env > same origin.
// The override lets the installed PWA point at a reachable backend
// (e.g. http://127.0.0.1:8000 Termux on the same phone, or a deployed API URL).
const ENV_BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/+$/, '');

export function validApiBase(value: string): string | null {
  const v = value.trim().replace(/\/+$/, '');
  if (!v) return ''; // empty = same origin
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
  if (saved !== null) {
    const valid = validApiBase(saved);
    if (valid !== null) return valid;
  }
  return ENV_BASE;
}

export function setApiBase(value: string): boolean {
  const valid = validApiBase(value);
  if (valid === null) return false; // never persist an invalid base
  localStorage.setItem('aegis_api_base', valid);
  return true;
}

export type Token = { access_token: string; refresh_token: string; token_type: string; expires_in: number };

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const t = sessionStorage.getItem('aegis_token');
  let r: Response;
  try {
    r = await fetch(getApiBase() + path, {
      ...opts,
      headers: { 'Content-Type': 'application/json', ...(t ? { Authorization: `Bearer ${t}` } : {}), ...opts.headers },
    });
  } catch {
    throw new Error(`Cannot reach AEGIS backend at ${getApiBase() || location.origin}. Check the API base URL and that the backend is running.`);
  }
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  google: (id_token: string) => req<Token>('/api/v1/auth/google', { method: 'POST', body: JSON.stringify({ id_token }) }),
  revoke: () => req<void>('/api/v1/auth/revoke', { method: 'POST' }),
  chat: (content: string) => req<any>('/api/v1/assistant/chat', { method: 'POST', body: JSON.stringify({ content }) }),
  conversations: () => req<any[]>('/api/v1/assistant/conversations'),
  tasks: () => req<any[]>('/api/v1/agent/tasks'),
  createTask: (title: string, description: string) => req<any>('/api/v1/agent/tasks', { method: 'POST', body: JSON.stringify({ title, description, risk_level: 0 }) }),
  devices: () => req<any[]>('/api/v1/devices/'),
  registerDevice: () => req<any>('/api/v1/devices/register', { method: 'POST', body: JSON.stringify({ device_name: navigator.userAgent.slice(0, 60), device_type: 'web', platform: 'web' }) }),
  tools: () => req<any>('/api/v1/tools'),
  executeTool: (tool: string, args: any = {}) => req<any>('/api/v1/tools/execute', { method: 'POST', body: JSON.stringify({ tool, arguments: args }) }),
  approvals: () => req<any>('/api/v1/tools/approvals'),
  approve: (id: string) => req<any>(`/api/v1/tools/approvals/${id}/approve`, { method: 'POST' }),
  deny: (id: string) => req<any>(`/api/v1/tools/approvals/${id}/deny`, { method: 'POST' }),
  voiceStatus: () => req<any>('/api/v1/voice/status'),
  health: () => req<any>('/health'),
};
