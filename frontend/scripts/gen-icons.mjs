// Generates PWA PNG icons at build time (repo stays text-only; no binary assets).
// Pure Node: zlib deflate + hand-rolled PNG chunks. Draws the AEGIS orb.
import { deflateSync } from 'node:zlib';
import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const outDir = join(dirname(fileURLToPath(import.meta.url)), '..', 'public');
mkdirSync(outDir, { recursive: true });

const crcTable = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});
const crc32 = (buf) => {
  let c = 0xffffffff;
  for (const b of buf) c = crcTable[(c ^ b) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
};
const chunk = (type, data) => {
  const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
  const body = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(body));
  return Buffer.concat([len, body, crc]);
};

function png(size, pixel) {
  const raw = Buffer.alloc(size * (1 + size * 4));
  for (let y = 0; y < size; y++) {
    const row = y * (1 + size * 4);
    raw[row] = 0; // filter: none
    for (let x = 0; x < size; x++) {
      const [r, g, b, a] = pixel(x / size, y / size);
      const o = row + 1 + x * 4;
      raw[o] = r; raw[o + 1] = g; raw[o + 2] = b; raw[o + 3] = a;
    }
  }
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0); ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8; ihdr[9] = 6; // 8-bit RGBA
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw, { level: 9 })),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

const lerp = (a, b, t) => a + (b - a) * t;
const mix = (c1, c2, t) => c1.map((v, i) => Math.round(lerp(v, c2[i], t)));
const NAVY = [5, 9, 20], DEEP = [30, 58, 138], VIOLET = [139, 92, 246],
  BLUE = [37, 99, 235], CYAN = [34, 211, 238], CORE = [224, 242, 254];

// orbScale < 1 leaves maskable safe-zone padding.
const orb = (orbScale) => (u, v) => {
  const x = (u - 0.5) / orbScale, y = (v - 0.5) / orbScale;
  const d = Math.hypot(x, y);
  // orbit ring (ellipse)
  const ring = Math.abs(Math.hypot(x / 0.46, (y - 0.1) / 0.16) - 1);
  if (ring < 0.035 && d > 0.3) return [...CYAN, 255];
  if (d > 0.46) return [...NAVY, 255];
  let c;
  if (d > 0.38) c = mix(VIOLET, DEEP, (d - 0.38) / 0.08);
  else if (d > 0.28) c = mix(BLUE, VIOLET, (d - 0.28) / 0.1);
  else if (d > 0.16) c = mix(CYAN, BLUE, (d - 0.16) / 0.12);
  else c = mix(CORE, CYAN, d / 0.16);
  // specular highlight
  const h = Math.hypot(x + 0.14, y + 0.16);
  if (h < 0.07) c = mix([255, 255, 255], c, h / 0.07);
  return [...c, 255];
};

for (const [file, size, scale] of [
  ['icon-192.png', 192, 1],
  ['icon-512.png', 512, 1],
  ['icon-maskable-512.png', 512, 0.78],
  ['apple-touch-icon.png', 180, 1],
]) {
  writeFileSync(join(outDir, file), png(size, orb(scale)));
  console.log('wrote', file);
}
