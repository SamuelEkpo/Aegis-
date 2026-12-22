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
