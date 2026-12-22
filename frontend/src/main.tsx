import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, getApiBase, setApiBase, validApiBase } from './api';
import './style.css';

declare global { interface Window { google?: any } }
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '197397806274-kkoenbjd8cjr8ds8h394n4ilqg1f962e.apps.googleusercontent.com';

// PWA: register the service worker (production build only).
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => { /* offline support unavailable */ });
  });
}

function useOnline() {
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true), off = () => setOnline(false);
    window.addEventListener('online', on); window.addEventListener('offline', off);
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off); };
  }, []);
  return online;
}

function InstallButton() {
  const [prompt, setPrompt] = useState<any>(null);
  const [installed, setInstalled] = useState(
    window.matchMedia('(display-mode: standalone)').matches || (navigator as any).standalone === true
  );
  useEffect(() => {
    const handler = (e: Event) => { e.preventDefault(); setPrompt(e); };
    const done = () => { setInstalled(true); setPrompt(null); };
    window.addEventListener('beforeinstallprompt', handler);
    window.addEventListener('appinstalled', done);
    return () => { window.removeEventListener('beforeinstallprompt', handler); window.removeEventListener('appinstalled', done); };
  }, []);
  if (installed) return null;
  if (!prompt) return <p className="hint">Install: browser menu ⋮ → “Install app” / “Add to Home screen”.</p>;
  return <button onClick={async () => { prompt.prompt(); const r = await prompt.userChoice; if (r.outcome === 'accepted') setInstalled(true); setPrompt(null); }}>Install AEGIS app</button>;
}

function ApiSettings({ onError }: { onError: (m: string) => void }) {
  const [value, setValue] = useState(getApiBase());
  const [status, setStatus] = useState('');
  const valid = validApiBase(value) !== null;
  async function saveAndTest() {
    if (!setApiBase(value)) { onError('Invalid API base URL — use e.g. http://127.0.0.1:8000 or https://your-api.example.com'); return; }
    setStatus('Testing…');
    try { const h = await api.health(); setStatus(`Backend reachable: ${h.status ?? 'ok'}`); }
    catch (e: any) { setStatus(''); onError(e.message); }
  }
  return (
    <details className="settings">
      <summary>Backend API base URL</summary>
      <input value={value} onChange={(e) => setValue(e.target.value)} placeholder="Same origin (blank) or http://127.0.0.1:8000" inputMode="url" />
      {!valid && <p className="err">Enter a full http(s) URL or leave blank for same origin.</p>}
      <button className="ghost" onClick={saveAndTest} disabled={!valid}>Save &amp; test connection</button>
      {status && <p className="hint">{status}</p>}
    </details>
  );
}

function App() {
  const [authed, setAuthed] = useState(!!sessionStorage.getItem('aegis_token'));
  const [tab, setTab] = useState('home');
  const [msg, setMsg] = useState('');
  const [items, setItems] = useState<any[]>([]);
  const [err, setErr] = useState('');
  const [state, setState] = useState('idle');
  const [reply, setReply] = useState('');
  const [approvals, setApprovals] = useState<any[]>([]);
  const online = useOnline();
  const googleBtn = useRef<HTMLDivElement>(null);

  async function onGoogleCredential(credential: string) {
    try {
      const t = await api.google(credential);
      sessionStorage.setItem('aegis_token', t.access_token); localStorage.removeItem('aegis_token');
      setErr(''); setAuthed(true);
    } catch (e: any) { setErr(e.message); }
  }

  useEffect(() => {
    if (authed || !GOOGLE_CLIENT_ID) return;
    const render = () => {
      window.google?.accounts.id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: (r: any) => onGoogleCredential(r.credential) });
      if (googleBtn.current) window.google?.accounts.id.renderButton(googleBtn.current, { theme: 'filled_blue', size: 'large', text: 'continue_with', width: 320 });
    };
    if (window.google) render();
    else {
      const s = document.createElement('script');
      s.src = 'https://accounts.google.com/gsi/client'; s.async = true;
      s.onload = render; s.onerror = () => setErr('Google sign-in failed to load');
      document.head.appendChild(s);
    }
  }, [authed]);

  async function load() {
    try { setItems(tab === 'tasks' ? await api.tasks() : tab === 'devices' ? await api.devices() : await api.conversations()); }
    catch (e: any) { setErr(e.message); }
  }
  useEffect(() => { if (authed) load(); }, [authed, tab]);

  async function send() {
    setState('thinking');
    try { const r = await api.chat(msg); setMsg(''); setState('success');
      setReply(r.assistant_message ?? 'Saved. No model provider is configured yet, so AEGIS could not generate a reply.');
      load(); }
    catch (e: any) { setErr(e.message); setState('error'); }
  }

  if (!authed) return (
    <main className="phone">
      <div className={`orb ${state}`} />
      <h1>AEGIS</h1>
      <p>Autonomous Executive &amp; General Intelligence System</p>
      {!online && <p className="err">You are offline — sign-in needs a connection.</p>}
      {err && <p className="err">{err}</p>}
      {GOOGLE_CLIENT_ID
        ? <div ref={googleBtn} aria-label="Continue with Google" className="google-btn" />
        : <><button disabled>Continue with Google</button><p className="err">Google sign-in not configured: set VITE_GOOGLE_CLIENT_ID (web client ID) and backend GOOGLE_CLIENT_ID.</p></>}
      <InstallButton />
      <ApiSettings onError={setErr} />
    </main>
  );

  return (
    <main className="phone">
      <header>
        <div className={`orb small ${state}`} />
        <div><h1>AEGIS</h1><small>{state} · {online ? 'online' : 'offline'}</small></div>
        <button className="ghost" onClick={async () => { await api.revoke().catch(() => {}); sessionStorage.removeItem('aegis_token'); localStorage.removeItem('aegis_token'); setAuthed(false); }}>Logout</button>
      </header>
      {tab === 'home' && <section><h2>How can I help?</h2><textarea value={msg} onChange={(e) => { setMsg(e.target.value); setState('listening'); }} placeholder="Ask AEGIS…" /><button onClick={send}>Send</button>{reply && <article className="reply" aria-live="polite">{reply}</article>}</section>}
      {tab === 'approvals' && <section><h2>Pending approvals</h2>
        <button className="ghost" onClick={async () => { try { setApprovals((await api.approvals()).approvals); } catch (e: any) { setErr(e.message); } }}>Refresh</button>
        {approvals.length === 0 && <p className="hint">No pending approvals. High-risk tool requests appear here for your decision.</p>}
        {approvals.map((a) => <article key={a.approval_id}><strong>{a.tool}</strong> · risk {a.risk_level}<br />
          <code>{JSON.stringify(a.arguments)}</code><br /><small>Expires {a.expires_at}</small><br />
          <button onClick={async () => { try { await api.approve(a.approval_id); setApprovals(approvals.filter((x) => x.approval_id !== a.approval_id)); } catch (e: any) { setErr(e.message); } }}>Approve &amp; execute</button>
          <button className="ghost" onClick={async () => { try { await api.deny(a.approval_id); setApprovals(approvals.filter((x) => x.approval_id !== a.approval_id)); } catch (e: any) { setErr(e.message); } }}>Deny</button></article>)}
      </section>}
      {tab === 'chat' && <section><h2>Conversations</h2>{items.map((i) => <article key={i.id}>{i.title || 'Conversation'} · {i.message_count} messages</article>)}</section>}
      {tab === 'tasks' && <section><h2>Tasks</h2><button onClick={async () => { await api.createTask('New task', 'Created from AEGIS frontend'); load(); }}>Create task</button>{items.map((i) => <article key={i.id}>{i.title} — {i.status} · risk {i.risk_level}</article>)}</section>}
      {tab === 'devices' && <section><h2>Devices</h2><button onClick={async () => { await api.registerDevice(); load(); }}>Register this device</button>{items.map((i) => <article key={i.id}>{i.device_name} — {i.device_status}</article>)}</section>}
      {err && <p className="err">{err}</p>}
      <InstallButton />
      <ApiSettings onError={setErr} />
      <nav>{['home', 'chat', 'tasks', 'devices', 'approvals'].map((t) => <button key={t} className={tab === t ? 'active' : 'ghost'} onClick={() => setTab(t)}>{t}</button>)}</nav>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
