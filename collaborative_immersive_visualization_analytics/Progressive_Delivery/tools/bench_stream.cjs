// Real network benchmark. Chrome's own network throttling gives the page a real
// link (default 20 Mbit/s down, 40 ms round trip); the loader then really
// fetches zones from the server (zone streaming). Measured on the clock:
//   whole file   : time until the whole .vtp is downloaded, read and divided
//                  (before that the old mode shows nothing but its preview)
//   ours         : zone streaming, AI order: first points, view complete, data
//   random stream: zone streaming of the whole file in random order (no view
//                  test, no distance table): time until SSIM 0.95
// SSIM is measured afterwards from the arrival order (the picture at time t =
// the points that had arrived by t), against every point.
// Needs the dev server (npm run dev), the sample prepared with
// tools/prepare_stream.mjs, and Playwright.
//   node tools/bench_stream.cjs <sample.vtp> <out.json> [runs=3] [Mbit/s=20] [rtt ms=40] [close-up zoom=6]
const { chromium } = require('playwright'); const fs = require('fs');
const ARGS = ['--enable-unsafe-webgpu', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--js-flags=--max-old-space-size=6000'];
(async () => {
  const file = process.argv[2], out = process.argv[3], RUNS = +(process.argv[4] || 3), MBPS = +(process.argv[5] || 20), RTT = +(process.argv[6] || 40), ZOOM = +(process.argv[7] || 6);
  const b = await chromium.launch({ args: ARGS });
  const throttle = async (p, on) => {
    const c = await p.context().newCDPSession(p);
    await c.send('Network.enable');
    await c.send('Network.emulateNetworkConditions', on
      ? { offline: false, latency: RTT, downloadThroughput: MBPS * 1e6 / 8, uploadThroughput: MBPS * 1e6 / 8 }
      : { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
    return c;
  };
  const errs = [];
  const result = { file, mbps: MBPS, rtt: RTT, zoom: ZOOM, runs: RUNS, whole: [], stream: [] };

  // ---- 1. the old way: download the whole file, read it, divide it (real link)
  for (let r = 0; r < RUNS; r++) {
    const p = await b.newPage({ viewport: { width: 1500, height: 900 } });
    p.setDefaultTimeout(3600000); p.on('pageerror', e => errs.push(e.message));
    await p.goto('http://localhost:5173/?renderer=webgl&stream=off'); await p.waitForTimeout(2000);
    await p.selectOption('#sampleList', file);
    await throttle(p, true);
    const t0 = Date.now();
    await p.click('#loadSample');
    await p.waitForFunction(() => /Reading/.test(document.getElementById('fileInfo').innerText), null, { polling: 50 });
    const tDownloaded = (Date.now() - t0) / 1000;
    await p.waitForFunction(() => window.vpca.loader && window.vpca.Z && window.vpca.Z.mode !== 'stream' && !document.querySelector('#pause').disabled, null, { polling: 50 });
    const tReady = (Date.now() - t0) / 1000;
    result.whole.push({ downloadedSec: tDownloaded, readyToLoadSec: tReady, fileMB: await p.evaluate(() => [...document.getElementById('sampleList').options].find(o => o.selected).text) });
    await p.close();
  }

  // ---- 2. zone streaming over the same link: ours and random streaming, overview and close-up
  for (let r = 0; r < RUNS; r++) {
    const p = await b.newPage({ viewport: { width: 1500, height: 900 } });
    p.setDefaultTimeout(3600000); p.on('pageerror', e => errs.push(e.message));
    await p.goto(`http://localhost:5173/?renderer=webgl&bandwidth=0&seed=${r}`); await p.waitForTimeout(2000);
    await p.selectOption('#sampleList', file);
    await throttle(p, true);
    const t0 = Date.now();
    await p.click('#loadSample');
    await p.waitForFunction(() => window.vpca.loader && window.vpca.Z && window.vpca.Z.mode === 'stream', null, { polling: 20 });
    const tIndex = (Date.now() - t0) / 1000;
    // the live loop starts by itself: time until the first points are drawn
    await p.waitForFunction(() => window.vpca.view.received > 0, null, { polling: 20 });
    const tFirstPoints = (Date.now() - t0) / 1000;
    await p.click('#pause');
    // reference (every point) for SSIM, fetched without the throttle, not timed
    await throttle(p, false);
    await p.evaluate(async () => { const V = window.vpca; const c = document.getElementById('colorBy'); const o = [...c.options].find(x => x.value !== 'rgb'); if (o && c.value === 'rgb') { c.value = o.value; c.dispatchEvent(new Event('change')); } window.__ref = await V.streamSrc.fetchAll(); });
    await throttle(p, true);
    const runRes = await p.evaluate(async ([zoomIn]) => {
      const V = window.vpca, view = V.view, L = V.loader, cam = view.renderer.getActiveCamera(), ref = window.__ref;
      const ci = Math.max(0, Number(document.getElementById('colorBy').value));
      const c0 = { p: cam.getPosition().slice(), f: cam.getFocalPoint().slice(), u: cam.getViewUp().slice(), a: cam.getViewAngle() };
      const setCam = (zoom) => { cam.setPosition(...c0.p); cam.setFocalPoint(...c0.f); cam.setViewUp(...c0.u); cam.setViewAngle(c0.a); if (zoom) cam.dolly(zoom); view.renderer.resetCameraClippingRange(); };
      const sleep = (ms) => new Promise(r => setTimeout(r, ms));
      const run = async (method, stopAtFull) => {
        L.reset(); L.clearCache();
        const t0 = performance.now(), timeline = [[0, 0, 0]];
        let st, next = t0;
        for (let k = 0; k < 20000; k++) {
          st = await L.tick(method, view.camera(), { ranker: V.ranker, awaitAI: false, render: false });
          timeline.push([(performance.now() - t0) / 1000, view.received, L.state.net.bytes]);
          if (method !== 'stream' ? st.upToDate : st.done) break;
          next += 100; const w = next - performance.now(); if (w > 0) await sleep(w); else next = performance.now();
        }
        const tEnd = (performance.now() - t0) / 1000, cam1 = view.camera();
        // SSIM afterwards, every 0.5 s of the timeline
        const vals = V.D.arrays[ci].data;
        const curve = [];
        for (let t = 0; t <= tEnd + 0.5; t += 0.5) {
          let n = 0, mb = 0; for (const [tt, rr, bb] of timeline) if (tt <= t) { n = rr; mb = bb / 1e6; }
          const q = V.quality(vals, { camera: cam1, refPositions: ref.positions, refValues: ref.arrays[ci].data, loadedCount: n });
          curve.push([+t.toFixed(1), +q.ssim.toFixed(4), +mb.toFixed(2)]);
          if (stopAtFull && n >= V.Z.N) break;
        }
        const hit = curve.find(c => c[1] >= 0.95);
        return { tEnd, mbEnd: L.state.net.bytes / 1e6, requests: L.state.net.requests, mbps: L.state.net.est * 8 / 1e6, t95: hit ? hit[0] : null, mb95: hit ? hit[2] : null, ssimEnd: curve[curve.length - 1][1], curve };
      };
      const res = {};
      for (const v of ['overview', 'close']) {
        res[v] = {};
        setCam(v === 'close' ? zoomIn : 0); await sleep(50);
        res[v].ai = await run('ai');
        setCam(v === 'close' ? zoomIn : 0); await sleep(50);
        res[v].stream = await run('stream', true);
        const at = (curve, sec) => { let q = curve[0][1]; for (const c of curve) if (c[0] <= sec + 1e-9) q = c[1]; return q; };
        res[v].streamAtOursEnd = at(res[v].stream.curve, res[v].ai.tEnd);
      }
      return res;
    }, [ZOOM]);
    result.stream.push({ indexSec: tIndex, firstPointsSec: tFirstPoints, ...runRes });
    await p.close();
  }
  result.errors = errs;
  fs.writeFileSync(out, JSON.stringify(result));
  const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  const sd = (a) => { const m = mean(a); return Math.sqrt(a.reduce((x, y) => x + (y - m) ** 2, 0) / Math.max(1, a.length - 1)); };
  const f = (a, d = 1) => { const v = a.filter(x => x !== null); return v.length ? `${mean(v).toFixed(d)} ± ${sd(v).toFixed(d)}` : '—'; };
  console.log(`${file}  real link ${MBPS} Mbit/s, ${RTT} ms, ${RUNS} runs`);
  console.log(`  whole file : downloaded ${f(result.whole.map(w => w.downloadedSec))} s, read + divided (ready) ${f(result.whole.map(w => w.readyToLoadSec))} s`);
  console.log(`  streaming  : index ${f(result.stream.map(s => s.indexSec), 2)} s, first points ${f(result.stream.map(s => s.firstPointsSec), 2)} s`);
  for (const v of ['overview', 'close']) {
    const A = result.stream.map(s => s[v].ai), S = result.stream.map(s => s[v].stream);
    console.log(`  ${v.padEnd(8)} ours      : SSIM 0.95 at ${f(A.map(x => x.t95))} s (${f(A.map(x => x.mb95))} MB), complete ${f(A.map(x => x.tEnd))} s, ${f(A.map(x => x.mbEnd))} MB, SSIM ${f(A.map(x => x.ssimEnd), 3)}, link ${f(A.map(x => x.mbps))} Mbit/s`);
    console.log(`  ${v.padEnd(8)} random str: SSIM 0.95 at ${f(S.map(x => x.t95))} s (${f(S.map(x => x.mb95))} MB); at the moment ours is complete SSIM ${f(result.stream.map(s => s[v].streamAtOursEnd), 3)}`);
  }
  console.log('errors', errs.slice(0, 3));
  await b.close();
})();
