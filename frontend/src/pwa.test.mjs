import test from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
const read = (p) => fs.readFileSync(new URL(p, import.meta.url), 'utf8');

test('manifest is installable (standalone, 192+512+maskable icons)', () => {
  const m = JSON.parse(read('../public/manifest.webmanifest'));
  assert.equal(m.name, 'AEGIS');
  assert.equal(m.display, 'standalone');
  assert.equal(m.start_url, '/');
  const sizes = m.icons.map((i) => `${i.sizes}:${i.purpose}`);
  assert.ok(sizes.includes('192x192:any'));
  assert.ok(sizes.includes('512x512:any'));
  assert.ok(sizes.includes('512x512:maskable'));
});

test('service worker precaches shell, never caches API/auth', () => {
  const sw = read('../public/sw.js');
  assert.ok(sw.includes("'/index.html'") && sw.includes("'/offline.html'"));
  assert.ok(sw.includes("url.pathname.startsWith('/api/')"));
  assert.ok(sw.includes("request.method !== 'GET'"));
});

test('index.html links manifest + apple touch icon', () => {
  const html = read('../index.html');
  assert.ok(html.includes('rel="manifest"'));
  assert.ok(html.includes('apple-touch-icon'));
  assert.ok(html.includes('theme-color'));
});

test('app registers SW, offers install, configures API base', () => {
  const main = read('./main.tsx');
  assert.ok(main.includes("navigator.serviceWorker.register('/sw.js')"));
  assert.ok(main.includes('beforeinstallprompt'));
  assert.ok(main.includes('Install AEGIS app'));
  const api = read('./api.ts');
  assert.ok(api.includes('aegis_api_base'));
  assert.ok(api.includes('validApiBase'));
});

test('icons are generated at build time', () => {
  const gen = read('../scripts/gen-icons.mjs');
  for (const f of ['icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png'])
    assert.ok(gen.includes(f));
});

test('audit: token in sessionStorage only, security headers, no dead code', () => {
  const main = read('./main.tsx'), api = read('./api.ts');
  assert.ok(api.includes("sessionStorage.setItem('aegis_token'"));
  assert.ok(!main.includes("localStorage.setItem('aegis_token'"));
  assert.ok(!api.includes("localStorage.setItem('aegis_token'"));
  assert.ok(api.includes("sessionStorage.getItem('aegis_token'"));
  const v = JSON.parse(read('../vercel.json'));
  const global = v.headers.find((h) => h.source === '/(.*)').headers;
  const keys = Object.fromEntries(global.map((h) => [h.key, h.value]));
  assert.ok(keys['Content-Security-Policy'].includes("frame-ancestors 'none'"));
  assert.ok(keys['Strict-Transport-Security'].includes('max-age=31536000'));
  assert.equal(keys['X-Frame-Options'], 'DENY');
  assert.ok(!fs.existsSync(new URL('./App.tsx', import.meta.url)));
  assert.ok(!fs.existsSync(new URL('./providers', import.meta.url)));
});

test('audit2: approval UI, chat reply rendered, no client approved flag', () => {
  const main = read('./main.tsx'), api = read('./api.ts');
  assert.ok(main.includes('Pending approvals') && main.includes('Approve &amp; execute'));
  assert.ok(main.includes('r.assistant_message'));
  assert.ok(!api.includes('approved'));
  assert.ok(api.includes('/approvals/'));
});

test('v0.4: installed PWA session persists via rotating refresh token', () => {
  const main = read('./main.tsx'), api = read('./api.ts');
  assert.ok(api.includes("localStorage.setItem('aegis_refresh_token'"));
  assert.ok(api.includes('/api/v1/auth/refresh'));
  assert.ok(api.includes('refreshing')); // single-flight guard vs replay revocation
  assert.ok(main.includes('refreshSession()')); // silent restore on relaunch
  assert.ok(main.includes('clearTokens()')); // logout clears both tokens
  assert.ok(!api.includes("localStorage.setItem('aegis_token'")); // access token never persisted
});

test('v0.4: blank API base cannot override deployed backend', () => {
  const api = read('./api.ts');
  assert.ok(api.includes("localStorage.removeItem('aegis_api_base')"));
  assert.ok(api.includes('if (saved)'));
});

test('v0.4: voice input/TTS, conversation continuity, provider status', () => {
  const main = read('./main.tsx'), api = read('./api.ts');
  assert.ok(main.includes('webkitSpeechRecognition'));
  assert.ok(main.includes('speechSynthesis'));
  assert.ok(main.includes('Microphone permission denied'));
  assert.ok(api.includes('conversation_id'));
  assert.ok(main.includes('setConversationId(r.id)'));
  assert.ok(api.includes('/api/v1/assistant/providers'));
  assert.ok(main.includes('No model provider configured'));
});

test('phase5: memory tab wired to memory API, honest lexical label', () => {
  const main = read('./main.tsx'), api = read('./api.ts');
  assert.ok(main.includes("'memory'") && main.includes('Save memory'));
  assert.ok(main.includes('lexical (BM25)'));
  assert.ok(api.includes('/api/v1/memory/memories'));
  assert.ok(api.includes('/api/v1/memory/outcomes/stats'));
});

test('phase6: devices tab pairing/handoff/notifications wired, no shell', () => {
  const main = read('./main.tsx'), api = read('./api.ts');
  assert.ok(main.includes('Pair phone (new code)'));
  assert.ok(main.includes('Session handoff (web ↔ phone)'));
  assert.ok(main.includes('Revoke device'));
  assert.ok(main.includes('no Windows/desktop client'));
  assert.ok(api.includes('/api/v1/devices/pairing-codes'));
  assert.ok(api.includes('/api/v1/devices/handoffs/redeem'));
  assert.ok(api.includes('/api/v1/notifications'));
  assert.ok(api.includes('fingerprint_hash')); // raw install id never sent
  assert.ok(!api.includes('shell'));
});
