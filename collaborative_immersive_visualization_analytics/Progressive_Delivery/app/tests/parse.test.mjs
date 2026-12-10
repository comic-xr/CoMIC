// node tests/parse.test.mjs <folder with VTK-written .vtp files + expect.json>
import fs from 'node:fs';
import path from 'node:path';
import { parseVTP } from '../src/vtp/parse.js';

const dir = process.argv[2];
const expect = JSON.parse(fs.readFileSync(path.join(dir, 'expect.json'), 'utf8'));
let failed = 0;
const close = (a, b, tol = 1e-3) => Math.abs(a - b) <= tol * Math.max(1, Math.abs(b));
for (const f of fs.readdirSync(dir).filter(f => f.endsWith('.vtp')).sort()) {
  const buf = fs.readFileSync(path.join(dir, f));
  try {
    const r = await parseVTP(buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength));
    const get = name => r.arrays.find(a => a.name === name)?.data;
    const sum = a => a.reduce((s, v) => s + v, 0);
    const checks = f.startsWith('pieces') ? [['n>=', r.n >= expect.n]] : [
      ['n', r.n === expect.n],
      ['p0', expect.p0.every((v, i) => close(r.positions[i], v))],
      ['plast', expect.plast.every((v, i) => close(r.positions[(r.n - 1) * 3 + i], v))],
      ['temperature', close(sum(get('temperature')), expect.t_sum)],
      ['velocity_x', close(sum(get('velocity_x')), expect.vel_x_sum, 1e-2)],
      ['velocity_magnitude', !!get('velocity_magnitude')],
      ['OriginalPointId', get('OriginalPointId')[4000] === 4000],
      ['cellid avg p0', close(get('cellid')[0], expect.cell_p0)],
      ['cellid p4000', close(get('cellid')[4000], expect.cell_p4000)],
    ];
    const bad = checks.filter(c => !c[1]).map(c => c[0]);
    if (bad.length) failed++;
    console.log(`${bad.length ? 'FAIL' : 'ok  '} ${f.padEnd(18)} n=${r.n} arrays=${r.arrays.map(a => a.name).join(',')} ${bad.length ? 'bad: ' + bad.join(',') : ''} [${r.info.compressor}, ${r.info.headerType}, ${r.info.byteOrder}, appended=${r.info.appended}, pieces=${r.info.pieces}]`);
  } catch (e) {
    const expected = f.startsWith('lz4');
    if (!expected) failed++;
    console.log(`${expected ? 'ok  ' : 'FAIL'} ${f.padEnd(18)} error: ${e.message}`);
  }
}
process.exit(failed ? 1 : 0);
