// Ours (adaptive loader + AI order) vs random order in our loader vs plain random streaming of the whole file.
// Needs the dev server (npm run dev) and Playwright. Usage: node tools/bench_vs_random.cjs <sample.vtp> <out.json> [Mbit/s=20] [close-up zoom=6] [extra flags, e.g. '&occlusion=all&seed=1']
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const file = process.argv[2], out = process.argv[3], BW = +(process.argv[4] || 20), ZOOM = +(process.argv[5] || 6), EXTRA = process.argv[6] || '';
  const b = await chromium.launch({ args: ['--enable-unsafe-webgpu', '--enable-features=Vulkan', '--use-angle=swiftshader', '--use-webgpu-adapter=swiftshader', '--enable-unsafe-swiftshader', '--js-flags=--max-old-space-size=6000'] });
  const p = await b.newPage({ viewport: { width: 1500, height: 900 } });
  p.setDefaultTimeout(3000000);
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto('http://localhost:5173/?bandwidth=' + BW + '&renderer=webgl&stream=off' + EXTRA); await p.waitForTimeout(2500);
  await p.selectOption('#sampleList', file); await p.click('#loadSample');
  await p.waitForFunction(() => window.vpca.loader && !document.querySelector('#pause').disabled, null);
  await p.click('#pause');
  // the image-quality measure colours by the first attribute's colour map (as in the report), not the scan's real colours
  await p.evaluate(() => { const c = document.getElementById('colorBy'); const o = [...c.options].find(x => x.value !== 'rgb'); if (o && c.value === 'rgb') { c.value = o.value; c.dispatchEvent(new Event('change')); } });
  const res = await p.evaluate(async ([bw, dump, zoomIn]) => {
    const V = window.vpca, view = V.view, Z = V.Z, L = V.loader, cam = view.renderer.getActiveCamera();
    const c0 = { p: cam.getPosition().slice(), f: cam.getFocalPoint().slice(), u: cam.getViewUp().slice(), a: cam.getViewAngle() };
    const setCam = (az, zoom) => { cam.setPosition(...c0.p); cam.setFocalPoint(...c0.f); cam.setViewUp(...c0.u); cam.setViewAngle(c0.a); if (az) cam.azimuth(az); if (zoom) cam.dolly(zoom); view.renderer.resetCameraClippingRange(); };
    const Q = () => +V.measureQuality().ssim.toFixed(4);
    const MAXS = 900; // 90 s cap
    const run = async (method, stopAt) => {
      const s = L.state, st0 = s.step, b0 = s.sentBytes, curve = [[0, Q()]];
      let t95 = curve[0][1] >= 0.95 ? 0 : null, mb95 = t95 === 0 ? 0 : null, t90 = curve[0][1] >= 0.9 ? 0 : null, st, steps = 0, idx = null;
      for (let k = 1; k <= MAXS; k++) {
        st = await L.tick(method, view.camera(), { ranker: V.ranker, awaitAI: true, render: false, syncVisibility: true });
        steps = k;
        if (dump && k === 20) idx = Array.from(view.arrival.subarray(0, view.received));
        const end = st.upToDate || st.done;
        if (k % 5 === 0 || end) {
          const q = Q(); curve.push([k / 10, q]);
          if (t90 === null && q >= 0.9) t90 = k / 10;
          if (t95 === null && q >= 0.95) { t95 = k / 10; mb95 = (s.sentBytes - b0) / 1e6; }
          if (stopAt && t95 !== null) break;
        }
        if (end) break;
      }
      const at = (sec) => { let v = curve[0][1]; for (const [t, q] of curve) if (t <= sec + 1e-9) v = q; return v; };
      return { t90, t95, mb95, s1: at(1), s2: at(2), s5: at(5), s10: at(10), tEnd: steps / 10, ssimEnd: curve[curve.length - 1][1], mbEnd: (s.sentBytes - b0) / 1e6, upToDate: !!(st && st.upToDate), curve, idx };
    };
    const r = { N: Z.N, L: Z.L, table: V.flags.densityTable, bpp: L.bytesPerPoint };
    for (const m of ['ai', 'random', 'stream']) {
      const stop = m === 'stream';
      L.reset(); setCam(0); await new Promise(x => setTimeout(x, 50));
      const overview = await run(m, stop, dump && m !== 'random');
      setCam(180); const turn = await run(m, stop);
      L.reset(); setCam(0, zoomIn); await new Promise(x => setTimeout(x, 50));
      const close = await run(m, stop);
      r[m] = { overview, turn, close };
    }
    r.wholeMB = L.bytesPerPoint * Z.N / 1e6; r.wholeSec = r.wholeMB * 8 / bw;
    return r;
  }, [BW, /fossil/.test(file), ZOOM]);
  res.file = file; res.bw = BW; res.errors = errs;
  fs.writeFileSync(out, JSON.stringify(res));
  const brief = (x) => ({ t90: x.t90, t95: x.t95, mb95: x.mb95 && +x.mb95.toFixed(1), s1: x.s1, s2: x.s2, s5: x.s5, tEnd: x.tEnd, ssimEnd: x.ssimEnd, mbEnd: +x.mbEnd.toFixed(1) });
  console.log(file, 'N', res.N, 'whole', res.wholeMB.toFixed(1), 'MB', res.wholeSec.toFixed(1), 's', 'table', JSON.stringify(res.table));
  for (const m of ['ai', 'random', 'stream']) for (const sc of ['overview', 'turn', 'close']) console.log(' ', m.padEnd(6), sc.padEnd(8), JSON.stringify(brief(res[m][sc])));
  console.log('errors', errs.slice(0, 3));
  await b.close();
})();
