import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, clearTokens, getApiBase, hasSession, refreshSession, saveTokens, setApiBase, validApiBase } from './api';
import './style.css';

declare global { interface Window { google?: any; webkitSpeechRecognition?: any; SpeechRecognition?: any } }
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || '197397806274-kkoenbjd8cjr8ds8h394n4ilqg1f962e.apps.googleusercontent.com';
export const APP_VERSION = '2.0.0-rc1';

// PWA: register the service worker (production build only) and check for a
// newer shell on every launch so the installed app picks up updates.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js')
      .then((reg) => reg.update().catch(() => {}))
      .catch(() => { /* offline support unavailable */ });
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
    try { const h = await api.health(); setStatus(`Backend reachable: ${h.status ?? 'ok'} (${getApiBase() || location.origin})`); }
    catch (e: any) { setStatus(''); onError(e.message); }
  }
  return (
    <details className="settings">
      <summary>Backend API base URL</summary>
      <input value={value} onChange={(e) => setValue(e.target.value)} placeholder="Deployed default (blank) or http://127.0.0.1:8000" inputMode="url" />
      {!valid && <p className="err">Enter a full http(s) URL or leave blank for the deployed default.</p>}
      <button className="ghost" onClick={saveAndTest} disabled={!valid}>Save &amp; test connection</button>
      {status && <p className="hint">{status}</p>}
    </details>
  );
}

function App() {
  const [authed, setAuthed] = useState(hasSession());
  const [restoring, setRestoring] = useState(hasSession() && !sessionStorage.getItem('aegis_token'));
  const [tab, setTab] = useState('home');
  const [msg, setMsg] = useState('');
  const [items, setItems] = useState<any[]>([]);
  const [err, setErr] = useState('');
  const [state, setState] = useState('idle');
  const [reply, setReply] = useState('');
  const [replyMeta, setReplyMeta] = useState('');
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [halted, setHalted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [providers, setProviders] = useState<any[] | null>(null);
  const [projName, setProjName] = useState('');
  const [projFilePath, setProjFilePath] = useState('');
  const [projFileBody, setProjFileBody] = useState('');
  const [projDetail, setProjDetail] = useState<any>(null);
  const [noteTitle, setNoteTitle] = useState('');
  const [memText, setMemText] = useState('');
  const [memKind, setMemKind] = useState('conversation');
  const [memQuery, setMemQuery] = useState('');
  const [memStats, setMemStats] = useState<any>(null);
  const [pairingCode, setPairingCode] = useState<any>(null);
  const [handoffCode, setHandoffCode] = useState<any>(null);
  const [handoffInput, setHandoffInput] = useState('');
  const [notes, setNotes] = useState<any>(null);
  const [agents, setAgents] = useState<any>(null);
  const [speak, setSpeak] = useState(false);
  const [listening, setListening] = useState(false);
  const online = useOnline();
  const googleBtn = useRef<HTMLDivElement>(null);
  const recognition = useRef<any>(null);
  const voiceSupported = !!(window.SpeechRecognition || window.webkitSpeechRecognition);

  // Relaunch of the installed PWA: access token is gone with the old
  // session, so silently rotate the refresh token before showing sign-in.
  useEffect(() => {
    if (!restoring) return;
    refreshSession().then((ok) => { setAuthed(ok); setRestoring(false); });
  }, [restoring]);

  async function onGoogleCredential(credential: string) {
    setBusy(true);
    try {
      saveTokens(await api.google(credential));
      setErr(''); setAuthed(true);
    } catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  }

  useEffect(() => {
    if (authed || restoring || !GOOGLE_CLIENT_ID) return;
    const render = () => {
      window.google?.accounts.id.initialize({ client_id: GOOGLE_CLIENT_ID, callback: (r: any) => onGoogleCredential(r.credential) });
      if (googleBtn.current) window.google?.accounts.id.renderButton(googleBtn.current, {
        theme: 'filled_blue', size: 'large', text: 'continue_with',
        width: Math.min(320, Math.max(240, window.innerWidth - 64)),
      });
    };
    if (window.google) render();
    else {
      const s = document.createElement('script');
      s.src = 'https://accounts.google.com/gsi/client'; s.async = true;
      s.onload = render; s.onerror = () => setErr('Google sign-in failed to load — check your connection and reload.');
      document.head.appendChild(s);
    }
  }, [authed, restoring]);

  async function load() {
    try {
      if (tab === 'tasks') setItems(await api.tasks());
      else if (tab === 'devices') { setItems(await api.devices()); setSessions((await api.sessions()).sessions); setHalted((await api.emergencyStatus()).execution_halted); setNotes(await api.notifications().catch(() => null)); }
      else if (tab === 'chat') setItems(await api.conversations());
      else if (tab === 'approvals') setApprovals((await api.approvals()).approvals);
      else if (tab === 'projects') setItems(await api.projects());
      else if (tab === 'memory') { setItems(await api.memories()); setMemStats(await api.outcomeStats().catch(() => null)); }
      else if (tab === 'agents') { setAgents({ specialists: (await api.specialists()).specialists, dashboard: await api.sentinelDashboard().catch(() => null), mcp: await api.mcpTools().catch(() => null), card: await api.agentCard().catch(() => null), proactive: await api.proactiveChecks().catch(() => null) }); }
    } catch (e: any) {
      if (/invalid|expired|unauthor/i.test(e.message)) { clearTokens(); setAuthed(false); }
      setErr(e.message);
    }
  }
  useEffect(() => { if (authed && !restoring) load(); }, [authed, restoring, tab]);

  useEffect(() => {
    if (!authed || restoring) return;
    api.providers().then(setProviders).catch(() => setProviders(null));
  }, [authed, restoring]);

  function speakText(text: string) {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
  }

  async function send(text?: string) {
    const content = (text ?? msg).trim();
    if (!content || busy) return;
    setBusy(true); setState('thinking'); setErr('');
    try {
      let streamed = '';
      let r: any;
      try {
        r = await api.chatStream(content, conversationId, (t) => { streamed = t; setReply(t); });
      } catch (streamErr) {
        if (streamed) throw streamErr; // partial reply: never resend/splice
        r = await api.chat(content, conversationId);
      }
      if (r.id) setConversationId(r.id); // keep one conversation, not one per message
      setMsg(''); setState('success');
      const answer = r.assistant_message ?? 'Saved. No model provider is configured yet, so AEGIS could not generate a reply.';
      setReply(answer);
      setReplyMeta(r.provider ? `${r.provider} · ${r.model}` : 'stored only — no provider configured');
      if (speak && r.assistant_message) speakText(r.assistant_message);
    } catch (e: any) { setErr(e.message); setState('error'); }
    finally { setBusy(false); }
  }

  function toggleVoice() {
    if (listening) { recognition.current?.stop(); return; }
    const Ctor = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Ctor) { setErr('Voice input is not supported in this browser — type instead.'); return; }
    const rec = new Ctor();
    rec.lang = 'en-NG'; rec.interimResults = false; rec.maxAlternatives = 1;
    rec.onresult = (e: any) => {
      const transcript = e.results?.[0]?.[0]?.transcript ?? '';
      if (transcript) { setMsg(transcript); send(transcript); }
    };
    rec.onerror = (e: any) => {
      setListening(false); setState('error');
      setErr(e.error === 'not-allowed'
        ? 'Microphone permission denied — allow it in Chrome site settings, then tap Voice again.'
        : `Voice input failed (${e.error || 'unknown'}). Try again or type.`);
    };
    rec.onend = () => { setListening(false); setState((s) => (s === 'listening' ? 'idle' : s)); };
    recognition.current = rec;
    setErr(''); setListening(true); setState('listening');
    try { rec.start(); } catch { setListening(false); setErr('Voice input could not start — try again.'); }
  }

  async function logout() {
    await api.revoke().catch(() => {});
    clearTokens(); setAuthed(false); setConversationId(null); setReply(''); setReplyMeta('');
  }

  if (restoring) return (
    <main className="phone"><div className="orb thinking" /><h1>AEGIS</h1><p className="hint">Restoring your session…</p></main>
  );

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
      {busy && <p className="hint">Signing you in…</p>}
      <InstallButton />
      <ApiSettings onError={setErr} />
      <p className="hint">v{APP_VERSION}</p>
    </main>
  );

  const providerReady = providers?.some((p) => p.configured);
  return (
    <main className="phone">
      <header>
        <div className={`orb small ${state}`} />
        <div><h1>AEGIS</h1><small>{state} · {online ? 'online' : 'offline'} · v{APP_VERSION}</small></div>
        <button className="ghost" onClick={logout}>Logout</button>
      </header>
      {providers !== null && !providerReady && (
        <p className="hint">No model provider configured on the backend yet — messages are stored, replies start once NVIDIA/Gemini keys are set in Railway.</p>
      )}
      {tab === 'home' && <section><h2>How can I help?</h2>
        <textarea value={msg} onChange={(e) => { setMsg(e.target.value); setState('listening'); }}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }}
          placeholder="Ask AEGIS…" rows={3} />
        <button onClick={() => send()} disabled={busy || !msg.trim()}>{busy ? 'Thinking…' : 'Send'}</button>
        <button className="ghost" onClick={toggleVoice}>{listening ? 'Stop listening' : voiceSupported ? '🎙 Voice' : '🎙 Voice (unsupported here)'}</button>
        <label className="hint"><input type="checkbox" checked={speak} onChange={(e) => setSpeak(e.target.checked)} /> Speak replies aloud</label>
        {conversationId && <button className="ghost" onClick={() => { setConversationId(null); setReply(''); setReplyMeta(''); }}>New conversation</button>}
        {reply && <article className="reply" aria-live="polite">{reply}{replyMeta && <><br /><small>{replyMeta}</small></>}</article>}
      </section>}
      {tab === 'approvals' && <section><h2>Pending approvals</h2>
        <button className="ghost" onClick={load}>Refresh</button>
        {approvals.length === 0 && <p className="hint">No pending approvals. High-risk tool requests appear here for your decision.</p>}
        {approvals.map((a) => <article key={a.approval_id}><strong>{a.tool}</strong> · risk {a.risk_level}<br />
          <code>{JSON.stringify(a.arguments)}</code><br /><small>Expires {a.expires_at}</small><br />
          <button onClick={async () => { try { await api.approve(a.approval_id); setApprovals(approvals.filter((x) => x.approval_id !== a.approval_id)); } catch (e: any) { setErr(e.message); } }}>Approve &amp; execute</button>
          <button className="ghost" onClick={async () => { try { await api.deny(a.approval_id); setApprovals(approvals.filter((x) => x.approval_id !== a.approval_id)); } catch (e: any) { setErr(e.message); } }}>Deny</button></article>)}
      </section>}
      {tab === 'chat' && <section><h2>Conversations</h2>{items.length === 0 && <p className="hint">No conversations yet.</p>}{items.map((i) => <article key={i.id} onClick={() => { setConversationId(i.id); setTab('home'); }}>{i.title || 'Conversation'} · {i.message_count} messages<br /><small>Tap to continue this conversation</small></article>)}</section>}
      {tab === 'tasks' && <section><h2>Tasks</h2><button onClick={async () => { try { await api.createTask('New task', 'Created from AEGIS frontend'); load(); } catch (e: any) { setErr(e.message); } }}>Create task</button>{items.map((i) => <article key={i.id}>{i.title} — {i.status} · risk {i.risk_level}{i.error ? ` · ${i.error}` : ''}<br /><button className="ghost" onClick={async () => { try { await api.runTask(i.id); load(); } catch (e: any) { setErr(e.message); } }}>Run / resume</button></article>)}</section>}
      {tab === 'projects' && <section><h2>Engineering projects</h2>
        <p className="hint">Register a project, upload text files into its confined sandbox, then run the Codebase X-Ray + Sentinel scan. Repo URLs are recorded only — nothing is cloned or fetched.</p>
        <input value={projName} onChange={(e) => setProjName(e.target.value)} placeholder="Project name" />
        <button disabled={!projName.trim()} onClick={async () => { try { await api.createProject(projName.trim(), ''); setProjName(''); load(); } catch (e: any) { setErr(e.message); } }}>Create project</button>
        {items.length === 0 && <p className="hint">No projects yet.</p>}
        {items.map((i) => <article key={i.id}><strong>{i.name}</strong>{i.scanned && i.summary ? ` — ${i.summary.file_count} files, ${i.summary.total_lines} lines, ${i.summary.endpoint_count} endpoints, ${i.summary.finding_count} findings` : ' — not scanned yet'}<br />
          <button className="ghost" onClick={async () => { try { const r = await api.scanProject(i.id); setProjDetail({ project: r.project, profile: r.profile, findings: await api.projectFindings(i.id), notes: await api.projectNotes(i.id) }); load(); } catch (e: any) { setErr(e.message); } }}>Scan (X-Ray + Sentinel)</button>
          <button className="ghost" onClick={async () => { try { setProjDetail({ project: i, profile: null, findings: await api.projectFindings(i.id), notes: await api.projectNotes(i.id) }); } catch (e: any) { setErr(e.message); } }}>View findings &amp; DNA</button>
        </article>)}
        {projDetail && <article><h3>{projDetail.project.name}</h3>
          {projDetail.profile && <p className="hint">Languages: {Object.keys(projDetail.profile.languages).join(', ') || 'none'} · TODO/FIXME: {projDetail.profile.tech_debt.todo_fixme_count} · Circular deps: {projDetail.profile.circular_dependencies.length} · Unpinned deps: {projDetail.profile.dependency_intelligence.unpinned_count} (vulnerability status unknown — no SCA feed)</p>}
          <h4>Sentinel findings ({projDetail.findings.length})</h4>
          {projDetail.findings.length === 0 && <p className="hint">No findings from the last scan.</p>}
          {projDetail.findings.slice(0, 20).map((f: any) => <p key={f.id} className="hint">[{f.severity}] {f.rule} — {f.file}:{f.line} ({f.status})</p>)}
          <h4>Project DNA notes</h4>
          {projDetail.notes.map((n: any) => <p key={n.id} className="hint">[{n.kind}] {n.title}</p>)}
          <input value={noteTitle} onChange={(e) => setNoteTitle(e.target.value)} placeholder="Add a DNA note (convention / decision / known issue)" />
          <button className="ghost" disabled={!noteTitle.trim()} onClick={async () => { try { await api.addProjectNote(projDetail.project.id, 'note', noteTitle.trim()); setNoteTitle(''); setProjDetail({ ...projDetail, notes: await api.projectNotes(projDetail.project.id) }); } catch (e: any) { setErr(e.message); } }}>Add note</button>
          <h4>Upload a file to this project</h4>
          <input value={projFilePath} onChange={(e) => setProjFilePath(e.target.value)} placeholder="path e.g. src/main.py" />
          <textarea value={projFileBody} onChange={(e) => setProjFileBody(e.target.value)} placeholder="File content (text)" rows={4} />
          <button className="ghost" disabled={!projFilePath.trim()} onClick={async () => { try { await api.uploadProjectFile(projDetail.project.id, projFilePath.trim(), projFileBody); setProjFilePath(''); setProjFileBody(''); } catch (e: any) { setErr(e.message); } }}>Upload file</button>
        </article>}
      </section>}
      {tab === 'memory' && <section><h2>Memory</h2>
        <p className="hint">Long-term memory, stored server-side so it syncs between this PWA and your phone. Search is lexical (BM25) with provenance — no embeddings yet. Secret-looking content is rejected.</p>
        <input value={memQuery} onChange={(e) => setMemQuery(e.target.value)} placeholder="Search memories…" />
        <button className="ghost" onClick={async () => { try { setItems((await api.searchMemories(memQuery)).results); } catch (e: any) { setErr(e.message); } }}>Search</button>
        <button className="ghost" onClick={load}>Show all</button>
        <textarea value={memText} onChange={(e) => setMemText(e.target.value)} placeholder="Remember this…" rows={3} />
        <select value={memKind} onChange={(e) => setMemKind(e.target.value)}>
          {['conversation', 'project', 'procedural', 'preference', 'decision', 'outcome'].map((k) => <option key={k} value={k}>{k}</option>)}
        </select>
        <button disabled={!memText.trim()} onClick={async () => { try { await api.createMemory(memText.trim(), memKind); setMemText(''); load(); } catch (e: any) { setErr(e.message); } }}>Save memory</button>
        {items.length === 0 && <p className="hint">No memories yet.</p>}
        {items.map((i) => <article key={i.id}><strong>[{i.kind}]</strong> {i.title || ''}<br />{i.content}<br />
          <small>{i.provenance?.source} · {i.provenance?.created_by} · confidence {i.confidence} · v{i.version}{typeof i.score === 'number' && i.score > 0 ? ` · score ${i.score.toFixed(2)}` : ''}</small><br />
          <button className="ghost" onClick={async () => { try { await api.deleteMemory(i.id); load(); } catch (e: any) { setErr(e.message); } }}>Delete</button></article>)}
        {memStats && <p className="hint">Verified outcomes recorded: {memStats.total_records}{memStats.success_rate !== null ? ` · success rate ${(memStats.success_rate * 100).toFixed(0)}%` : ' · no verified outcomes yet'}</p>}
      </section>}
      {tab === 'agents' && <section><h2>Agents &amp; Sentinel</h2>
        <p className="hint">Specialist assignment is deterministic rule-based orchestration; every tool call still goes through policy/approval. MCP calls are policy-routed; A2A federation is partial (card + approval-gated inbox, no external execution). Wake word is not implemented — voice is manual, and approvals are never granted by voice.</p>
        {!agents && <p className="hint">Loading specialists…</p>}
        {agents && agents.specialists.map((a: any) => <article key={a.key}><strong>{a.title}</strong> — {a.enabled ? 'enabled' : 'disabled'} · budget {a.budget.max_steps} steps<br />
          <small>{a.capabilities.join(', ')} · scope: {a.permission_scope.join(', ')}</small><br />
          <button className="ghost" onClick={async () => { try { await api.setSpecialistEnabled(a.key, !a.enabled); load(); } catch (e: any) { setErr(e.message); } }}>{a.enabled ? 'Disable' : 'Enable'}</button></article>)}
        {agents?.dashboard && <article><h3>Sentinel dashboard</h3><p className="hint">{agents.dashboard.findings_total} findings · open critical/high: {agents.dashboard.open_critical_high} · by kind: {JSON.stringify(agents.dashboard.by_kind)} · vulnerability status unknown (no SCA feed)</p></article>}
        {agents?.mcp && <p className="hint">MCP tool manifest: {agents.mcp.tools.length} policy-routed tools. A2A: {agents.card?.federation_status}. Proactive checks run on demand only (no background daemon).</p>}
        <button className="ghost" onClick={async () => { try { const r = await api.proactiveEvaluate(); setErr(''); alert(`Proactive checks evaluated: ${r.created_count} new notification(s), ${r.deduped_count} deduped.`); } catch (e: any) { setErr(e.message); } }}>Run proactive checks now</button>
      </section>}
      {tab === 'devices' && <section><h2>Devices &amp; sessions</h2>
        <p className="hint">Web PWA + Galaxy A32 only — no Windows/desktop client. Pair the phone with a single-use code; commands are allowlisted (notify / status / sync / open-app request), never shell or accessibility automation.</p>
        <button onClick={async () => { try { await api.registerDevice(); load(); } catch (e: any) { setErr(e.message); } }}>Register this device</button>
        <button className="ghost" onClick={async () => { try { setPairingCode(await api.createPairingCode()); } catch (e: any) { setErr(e.message); } }}>Pair phone (new code)</button>
        {pairingCode && <article><strong>Pairing code: {pairingCode.code}</strong><br /><small>Enter on the phone within 10 minutes — single use, shown once. Permissions: {pairingCode.permissions.join(', ')}</small></article>}
        {items.length === 0 && <p className="hint">No devices registered yet.</p>}
        {items.map((i) => <article key={i.id}><strong>{i.device_name}</strong> — {i.platform} · {i.device_status}{i.online ? ' · online' : ''} · trust {i.trust_level}{i.paired ? ' · paired' : ''}<br />
          <small>Permissions: {(i.permissions || []).join(', ') || 'none'} · last seen {i.last_seen_at || 'never'}{i.battery_percent != null ? ` · battery ${i.battery_percent}%` : ''}</small><br />
          {i.device_status !== 'revoked' && <>
            <button className="ghost" onClick={async () => { try { await api.queueDeviceCommand(i.id, 'get_status'); setErr(''); } catch (e: any) { setErr(e.message); } }}>Request status</button>
            <button className="ghost" onClick={async () => { try { await api.queueDeviceCommand(i.id, 'notify', { title: 'AEGIS', body: 'Hello from your command centre' }); setErr(''); } catch (e: any) { setErr(e.message); } }}>Send notification</button>
            <button className="ghost" onClick={async () => { try { await api.revokeDevice(i.id); load(); } catch (e: any) { setErr(e.message); } }}>Revoke device</button>
          </>}
        </article>)}
        <h3>Session handoff (web ↔ phone)</h3>
        <button className="ghost" onClick={async () => { try { setHandoffCode(await api.createHandoff(conversationId)); } catch (e: any) { setErr(e.message); } }}>Hand off to phone</button>
        {handoffCode && <article><strong>Handoff code:</strong> <code>{handoffCode.code}</code><br /><small>Single use, 10 minutes. Transfers the conversation reference only — never credentials.</small></article>}
        <input value={handoffInput} onChange={(e) => setHandoffInput(e.target.value)} placeholder="Paste a handoff code from the other device" />
        <button className="ghost" disabled={!handoffInput.trim()} onClick={async () => { try { const r = await api.redeemHandoff(handoffInput.trim()); if (r.conversation_id) { setConversationId(r.conversation_id); setTab('home'); } setHandoffInput(''); } catch (e: any) { setErr(e.message); } }}>Redeem handoff</button>
        <h3>Notifications{notes ? ` (${notes.unread_count} unread)` : ''}</h3>
        {notes && notes.notifications.length === 0 && <p className="hint">No notifications yet. Task completions and approval requests land here.</p>}
        {notes && notes.notifications.map((n: any) => <article key={n.id}><strong>[{n.kind}]</strong> {n.title}{n.body ? <><br /><small>{n.body}</small></> : ''}{!n.read && <><br /><button className="ghost" onClick={async () => { try { await api.markNotificationRead(n.id); load(); } catch (e: any) { setErr(e.message); } }}>Mark read</button></>}</article>)}
        {notes && notes.unread_count > 0 && <button className="ghost" onClick={async () => { try { await api.markAllNotificationsRead(); load(); } catch (e: any) { setErr(e.message); } }}>Mark all read</button>}
        <h3>Signed-in sessions</h3>
        {sessions.map((x) => <article key={x.session_id}>{x.device_label || 'Unknown device'} · {x.platform || ''}{x.current ? ' · this device' : ''}
          {!x.current && <button className="ghost" onClick={async () => { try { await api.revokeSession(x.session_id); load(); } catch (e: any) { setErr(e.message); } }}>Sign out</button>}</article>)}
        <h3>Emergency stop</h3>
        <p className="hint">{halted ? 'Tool execution is HALTED for your account.' : 'Tool execution is active.'}</p>
        {halted
          ? <button onClick={async () => { try { await api.emergencyResume(); load(); } catch (e: any) { setErr(e.message); } }}>Resume execution</button>
          : <button onClick={async () => { try { await api.emergencyStop(); load(); } catch (e: any) { setErr(e.message); } }}>Halt all tool execution</button>}
      </section>}
      {err && <p className="err">{err}</p>}
      <InstallButton />
      <ApiSettings onError={setErr} />
      <nav>{['home', 'chat', 'tasks', 'projects', 'memory', 'agents', 'devices', 'approvals'].map((t) => <button key={t} className={tab === t ? 'active' : 'ghost'} onClick={() => setTab(t)}>{t}</button>)}</nav>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
