// Repeated benchmark: ours (AI order) vs random order vs random streaming, each
// run with several seeds. Seed s changes the random orders AND turns the camera
// by a few degrees (0, +12, -12, +24, -24 ...), so every method, ours included,
// gets a spread. Prints mean ± standard deviation and writes every run to JSON.
// Needs the dev server (npm run dev) and Playwright.
//   node tools/bench_seeds.cjs <sample.vtp> <out.json> [seeds=5] [Mbit/s=20] [close-up zoom=6] [extra flags]
// Time is emulated (100 ms loader steps at the given bandwidth), so the numbers
// do not depend on how fast the test machine draws. The image-quality measure
// colours by the first attribute's colour map, as in the report.
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const file = process.argv[2], out = process.argv[3], SEEDS = +(process.argv[4] || 5), BW = +(process.argv[5] || 20), ZOOM = +(process.argv[6] || 6), EXTRA = process.argv[7] || '';
  const b = await chromium.launch({ args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan', '--use-angle=swiftshader', '--use-webgpu-adapter=swiftshader', '--enable-unsafe-swiftshader', '--js-flags=--max-old-space-size=6000'] });
  const p = await b.newPage({ viewport: { width: 1500, height: 900 } });
  p.setDefaultTimeout(6000000);
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://localhost:5173/?bandwidth=' + BW + '&renderer=webgl&stream=off' + EXTRA); await p.waitForTimeout(2500);
  await p.selectOption('#sampleList', file); await p.click('#loadSample');
  await p.waitForFunction(() => window.vpca.loader && !document.querySelector('#pause').disabled, null);
  await p.click('#pause');
  await p.evaluate(() => { const c = document.getElementById('colorBy'); const o = [...c.options].find(x => x.value !== 'rgb'); if (o && c.value === 'rgb') { c.value = o.value; c.dispatchEvent(new Event('change')); } });
  const runs = await p.evaluate(async ([seeds, zoomIn]) => {
    const V = window.vpca, view = V.view, L = V.loader, cam = view.renderer.getActiveCamera();
    const c0 = { p: cam.getPosition().slice(), f: cam.getFocalPoint().slice(), u: cam.getViewUp().slice(), a: cam.getViewAngle() };
    const setCam = (az, zoom) => { cam.setPosition(...c0.p); cam.setFocalPoint(...c0.f); cam.setViewUp(...c0.u); cam.setViewAngle(c0.a); if (az) cam.azimuth(az); if (zoom) cam.dolly(zoom); view.renderer.resetCameraClippingRange(); };
    const Q = () => +V.measureQuality().ssim.toFixed(4);
    const MAXS = 900;
    const run = async (method) => {
      const s = L.state, b0 = s.sentBytes, curve = [[0, Q()]];
      let t95 = curve[0][1] >= 0.95 ? 0 : null, mb95 = t95 === 0 ? 0 : null, st, steps = 0;
      for (let k = 1; k <= MAXS; k++) {
        st = await L.tick(method, view.camera(), { ranker: V.ranker, awaitAI: true, render: false, syncVisibility: true });
        steps = k;
        const end = st.upToDate || st.done;
        if (k % 5 === 0 || end) {
          const q = Q(); curve.push([k / 10, q]);
          if (t95 === null && q >= 0.95) { t95 = k / 10; mb95 = (s.sentBytes - b0) / 1e6; }
          if (method === 'stream' && t95 !== null) break;
        }
        if (end) break;
      }
      return { t95, mb95, tEnd: steps / 10, ssimEnd: curve[curve.length - 1][1], mbEnd: (s.sentBytes - b0) / 1e6, curve };
    };
    const at = (curve, sec) => { let v = curve[0][1]; for (const [t, q] of curve) if (t <= sec + 1e-9) v = q; return v; };
    const AZ = [0, 12, -12, 24, -24, 36, -36, 48, -48, 60];
    const runs = [];
    for (let sd = 0; sd < seeds; sd++) {
      V.flags.seed = sd;
      const az = AZ[sd % AZ.length];
      const r = { seed: sd, az };
      for (const view_ of ['overview', 'close']) {
        r[view_] = {};
        for (const m of ['ai', 'random', 'stream']) {
          L.reset(); setCam(az, view_ === 'close' ? zoomIn : 0); await new Promise(x => setTimeout(x, 30));
          r[view_][m] = await run(m);
        }
        // how good random streaming looks at the moment ours is complete
        r[view_].streamAtOursEnd = at(r[view_].stream.curve, r[view_].ai.tEnd);
      }
      runs.push(r);
    }
    return runs;
  }, [SEEDS, ZOOM]);
  const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  const sd = (a) => { const m = mean(a); return Math.sqrt(a.reduce((x, y) => x + (y - m) ** 2, 0) / Math.max(1, a.length - 1)); };
  const summary = {};
  for (const v of ['overview', 'close']) {
    summary[v] = {};
    for (const m of ['ai', 'random', 'stream']) {
      const t = runs.map(r => r[v][m].t95), done = t.filter(x => x !== null);
      summary[v][m] = {
        t95: done.length ? [mean(done), sd(done)] : null, reached: `${done.length}/${runs.length}`,
        mb95: done.length ? [mean(runs.filter(r => r[v][m].t95 !== null).map(r => r[v][m].mb95)), sd(runs.filter(r => r[v][m].t95 !== null).map(r => r[v][m].mb95))] : null,
        tEnd: [mean(runs.map(r => r[v][m].tEnd)), sd(runs.map(r => r[v][m].tEnd))],
        ssimEnd: [mean(runs.map(r => r[v][m].ssimEnd)), sd(runs.map(r => r[v][m].ssimEnd))],
        mbEnd: [mean(runs.map(r => r[v][m].mbEnd)), sd(runs.map(r => r[v][m].mbEnd))],
      };
    }
    const sa = runs.map(r => r[v].streamAtOursEnd);
    summary[v].streamAtOursEnd = [mean(sa), sd(sa)];
    summary[v].streamWorseRuns = `${runs.filter(r => r[v].streamAtOursEnd < r[v].ai.ssimEnd).length}/${runs.length}`;
  }
  fs.writeFileSync(out, JSON.stringify({ file, bw: BW, zoom: ZOOM, extra: EXTRA, seeds: SEEDS, summary, runs, errors: errs }));
  const f = (x, d = 1) => x ? `${x[0].toFixed(d)} ± ${x[1].toFixed(d)}` : '—';
  console.log(`${file}  (${SEEDS} seeds, ${BW} Mbit/s)`);
  for (const v of ['overview', 'close']) {
    for (const m of ['ai', 'random', 'stream']) {
      const s = summary[v][m];
      console.log(`  ${v.padEnd(8)} ${m.padEnd(6)} to SSIM 0.95: ${f(s.t95)} s (${s.reached}), ${f(s.mb95)} MB · done ${f(s.tEnd)} s, SSIM ${f(s.ssimEnd, 3)}, ${f(s.mbEnd)} MB`);
    }
    console.log(`  ${v.padEnd(8)} random streaming at the moment ours is done: SSIM ${f(summary[v].streamAtOursEnd, 3)} (worse than ours in ${summary[v].streamWorseRuns})`);
  }
  console.log('errors', errs.slice(0, 3));
  await b.close();
})();
