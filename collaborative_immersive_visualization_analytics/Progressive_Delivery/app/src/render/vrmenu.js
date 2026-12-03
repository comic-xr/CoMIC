// In-headset menu for VR. The web page's panels are not visible inside VR, so
// this draws the controls on a floating panel in the scene:
//  - aim the RIGHT controller at a button and pull the trigger to press it;
//  - a small "Menu" tab expands into the full menu; "Hide" folds it back
//    (the LEFT trigger does the same and brings the menu in front of you);
//  - away from the menu, the right trigger does what the "Move" row says:
//    Still (the data stays put, walk around and through it), Fly, pick
//    a Point / Zone, or hold the trigger and sweep the ray to draw a Box or
//    a Lasso around what to select (released = selected).
// The panel is a canvas texture on a plane that lives in the user's room
// (physical space), so it stays put while the user flies through the data.
import vtkPlaneSource from '@kitware/vtk.js/Filters/Sources/PlaneSource';
import vtkMapper from '@kitware/vtk.js/Rendering/Core/Mapper';
import vtkActor from '@kitware/vtk.js/Rendering/Core/Actor';
import vtkTexture from '@kitware/vtk.js/Rendering/Core/Texture';
import vtkLineSource from '@kitware/vtk.js/Filters/Sources/LineSource';
import vtkPolyData from '@kitware/vtk.js/Common/DataModel/PolyData';

const FULL_W = 1024, FULL_H = 900, TAB_W = 380, ROW = 76, PAD = 20, CAP = 220;   // canvas sizes, row height, padding, caption width (px)
const INFO_FONT = 26, INFO_LINE = 33;                                             // live info text (same text as the web panels)
const FULL_M = 0.46, TAB_M = 0.22;                                 // panel widths in metres (full menu, small tab)
const FLY_SPEED = 1.5;                                  // metres per second (in the user's room)

const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
// rotate v by quaternion q = {x, y, z, w}
function rot(q, v) {
  const u = [q.x, q.y, q.z], s = q.w;
  const t = mul(cross(u, v), 2);
  return add(add(v, mul(t, s)), cross(u, t));
}

/**
 * view: the app view; rows(): the menu content (see main.js);
 * onPick(originWorld, dirWorld): called when the trigger hits the data in a pick mode;
 * pickMode(): current pick mode ('still' | 'fly' | 'point' | 'zone' | 'box' | 'lasso').
 * onRegion(kind, originWorld, dirsWorld, upWorld): a box or lasso was drawn with the ray.
 */
export function createVRMenu({ view, rows, onPick, pickMode, onRegion = () => {} }) {
  // two pictures: the small tab and the full menu (a texture does not follow a canvas that changes size)
  const tabCanvas = document.createElement('canvas'); tabCanvas.width = TAB_W; tabCanvas.height = 120;
  const fullCanvas = document.createElement('canvas'); fullCanvas.width = FULL_W; fullCanvas.height = 1200;
  let canvas = tabCanvas, ctx = tabCanvas.getContext('2d');
  // one textured plane per picture: a vtk.js texture cannot change size once it is on the GPU
  function makePanel(cv) {
    const plane = vtkPlaneSource.newInstance({ xResolution: 1, yResolution: 1 });
    const mapper = vtkMapper.newInstance(); mapper.setInputConnection(plane.getOutputPort());
    const actor = vtkActor.newInstance({ pickable: false });
    actor.setMapper(mapper);
    const prop = actor.getProperty(); prop.setAmbient(1); prop.setDiffuse(0); prop.setSpecular(0);
    const panel = { plane, actor, texture: null, w: cv.width, h: cv.height };
    panel.setTexture = () => {                         // (re)create the texture at the canvas' size
      if (panel.texture) actor.removeTexture(panel.texture);
      panel.texture = vtkTexture.newInstance(); panel.texture.setInterpolate(true); panel.texture.setCanvas(cv);
      actor.addTexture(panel.texture); panel.w = cv.width; panel.h = cv.height;
    };
    panel.setTexture();
    return panel;
  }
  const tabP = makePanel(tabCanvas), fullP = makePanel(fullCanvas);
  let P = tabP;
  // pointer lines from the controllers; they end on the menu when they hit it
  const makeRay = (color) => {
    const src = vtkLineSource.newInstance();
    const m = vtkMapper.newInstance(); m.setInputConnection(src.getOutputPort());
    const a = vtkActor.newInstance({ pickable: false }); a.setMapper(m);
    const p = a.getProperty(); p.setColor(...color); p.setLineWidth(3); p.setAmbient(1); p.setDiffuse(0);
    a.setVisibility(false);
    return { src, a };
  };
  const rays = { right: makeRay([0.35, 0.65, 1]), left: makeRay([0.7, 0.7, 0.7]) };
  const RAY_LEN = 4;                                       // metres, when the ray hits nothing

  // box / lasso outline, drawn 1 m out along the swept rays (yellow, like the selection)
  const STROKE_M = 1.0;
  const strokePd = vtkPolyData.newInstance();
  const strokeMapper = vtkMapper.newInstance(); strokeMapper.setInputData(strokePd);
  const strokeA = vtkActor.newInstance({ pickable: false }); strokeA.setMapper(strokeMapper);
  { const p = strokeA.getProperty(); p.setColor(1, 0.85, 0.1); p.setLineWidth(3); p.setAmbient(1); p.setDiffuse(0); }
  strokeA.setVisibility(false);
  let stroke = null;                                        // {kind, o, dirs} in room coordinates while the trigger is held
  // the same frame selection.regionRay uses: forward = mean ray, up = room up
  function strokeFrame(dirs) {
    let f = [0, 0, 0]; for (const d of dirs) f = add(f, d); f = norm(f);
    let r = cross(f, [0, 1, 0]); if (Math.hypot(...r) < 1e-6) r = cross(f, [0, 0, 1]); r = norm(r);
    return { f, r, u: cross(r, f) };
  }
  function outlineDirs(st) {
    if (st.kind === 'lasso') return st.dirs.length > 1 ? [...st.dirs, st.dirs[0]] : st.dirs;
    const a = st.dirs[0], b = st.dirs[st.dirs.length - 1], { f, r, u } = strokeFrame([a, b]);
    const uv = (d) => { const z = dot(d, f) || 1e-6; return [dot(d, r) / z, dot(d, u) / z]; };
    const [a0, b0] = uv(a), [a1, b1] = uv(b);
    return [[a0, b0], [a1, b0], [a1, b1], [a0, b1], [a0, b0]].map(([x, y]) => norm(add(add(f, mul(r, x)), mul(u, y))));
  }
  function drawStroke() {
    if (!stroke || stroke.dirs.length < 1) { strokeA.setVisibility(false); return; }
    const ds = outlineDirs(stroke), n = ds.length;
    const pts = new Float32Array(3 * n), lines = new Uint32Array(n + 1);
    lines[0] = n;
    ds.forEach((d, k) => { const w = toWorld(add(stroke.o, mul(d, STROKE_M))); pts.set(w, 3 * k); lines[k + 1] = k; });
    strokePd.getPoints().setData(pts, 3); strokePd.getLines().setData(lines); strokePd.modified();
    strokeA.setVisibility(n > 1);
  }

  let session = null, ref = null, expanded = false, savedStyle = null, last = 0, redrawAt = 0;
  let CW = TAB_W, PANEL_W = TAB_M;                        // current canvas width (px) and panel width (m)
  let C = [0, -0.2, -0.6], R = [1, 0, 0], U = [0, 1, 0], H = 0.5;   // panel centre / axes in metres
  let layout = [], hover = -1, prevBtn = {}, statusText = '';

  // ---- drawing ------------------------------------------------------------
  function draw() {
    if (!expanded) {                                     // the small tab
      CW = TAB_W; PANEL_W = TAB_M;
      canvas = tabCanvas; ctx = canvas.getContext('2d');
      const h = canvas.height;
      H = PANEL_W * h / CW;
      layout = [{ x: 8, y: 8, w: CW - 16, h: h - 16, it: { text: 'Menu', action: () => { expanded = true; } } }];
      ctx.fillStyle = hover === 0 ? '#4b8bf5' : '#2d5fb8'; roundRect(0, 0, CW, h, 22); ctx.fill();
      ctx.fillStyle = '#ffffff'; ctx.font = 'bold 46px system-ui, sans-serif'; ctx.textBaseline = 'middle'; ctx.textAlign = 'center';
      ctx.fillText('\u2630  Menu', CW / 2, h / 2); ctx.textAlign = 'left';
      P = tabP; tabP.texture.modified(); tabP.actor.setVisibility(true); fullP.actor.setVisibility(false);
      return;
    }
    CW = FULL_W; PANEL_W = FULL_M;
    canvas = fullCanvas; ctx = canvas.getContext('2d');
    const content = rows();
    const h = FULL_H;                                     // fixed size: the panel does not jump between tabs
    if (canvas.height !== h) canvas.height = h;
    H = PANEL_W * h / CW;
    ctx.fillStyle = '#16181c'; ctx.fillRect(0, 0, CW, h);
    ctx.strokeStyle = '#4b8bf5'; ctx.lineWidth = 6; ctx.strokeRect(3, 3, CW - 6, h - 6);
    ctx.fillStyle = '#ffffff'; ctx.font = 'bold 40px system-ui, sans-serif'; ctx.textBaseline = 'middle';
    ctx.fillText('VPCA', PAD + 6, PAD + 30);
    ctx.fillStyle = '#b8c2d0'; ctx.font = '30px system-ui, sans-serif';
    ctx.fillText(statusText, PAD + 130, PAD + 30, CW - PAD * 2 - 140 - 180);
    layout = [{ x: CW - PAD - 170, y: PAD, w: 170, h: 58, it: { text: 'Hide', action: () => { expanded = false; } } }];
    ctx.fillStyle = hover === 0 ? '#4b8bf5' : '#2a2f37'; roundRect(CW - PAD - 170, PAD, 170, 58, 14); ctx.fill();
    ctx.fillStyle = '#ffffff'; ctx.font = 'bold 32px system-ui, sans-serif'; ctx.textAlign = 'center';
    ctx.fillText('Hide \u25BE', CW - PAD - 85, PAD + 30); ctx.textAlign = 'left';
    let y = PAD + 70;
    for (const row of content) {
      if (y > h - PAD - 20) break;
      if (row.info !== undefined) {                       // live text from the web panel, wrapped
        const lines = wrap(String(row.info || ''), CW - PAD * 2 - 16, row.maxLines || 6);
        ctx.fillStyle = '#20242b'; roundRect(PAD, y + 4, CW - PAD * 2, lines.length * INFO_LINE + 16, 12); ctx.fill();
        ctx.fillStyle = '#cfd6e0'; ctx.font = `${INFO_FONT}px system-ui, sans-serif`;
        lines.forEach((ln, k) => ctx.fillText(ln, PAD + 10, y + 12 + INFO_LINE / 2 + k * INFO_LINE));
        y += lines.length * INFO_LINE + 26;
        continue;
      }
      if (row.gap) { y += row.gap; continue; }
      ctx.fillStyle = '#9aa4b2'; ctx.font = '28px system-ui, sans-serif';
      if (!row.wide) ctx.fillText(row.label || '', PAD + 4, y + ROW / 2, CAP - 16);
      const x0 = row.wide ? PAD : PAD + CAP, wAll = CW - PAD - x0, gap = 10;
      const tot = row.items.reduce((s, it) => s + (it.w || 1), 0);
      let x = x0;
      for (const it of row.items) {
        const w = (wAll - gap * (row.items.length - 1)) * (it.w || 1) / tot;
        const idx = layout.length;
        layout.push({ x, y: y + 6, w, h: ROW - 12, it });
        if (it.text !== undefined && !it.action) {          // a plain value, not a button
          ctx.fillStyle = '#e8ecf2'; ctx.font = 'bold 30px system-ui, sans-serif'; ctx.textAlign = 'center';
          ctx.fillText(it.text, x + w / 2, y + ROW / 2, w - 8); ctx.textAlign = 'left';
        } else {
          const on = typeof it.on === 'function' ? it.on() : it.on;
          ctx.fillStyle = idx === hover ? '#4b8bf5' : on ? '#2d5fb8' : '#2a2f37';
          roundRect(x, y + 6, w, ROW - 12, 14); ctx.fill();
          ctx.fillStyle = it.disabled ? '#6b7380' : '#ffffff';
          ctx.font = `${on ? 'bold ' : ''}${row.small ? 27 : 30}px system-ui, sans-serif`; ctx.textAlign = 'center';
          ctx.fillText(it.text, x + w / 2, y + ROW / 2, w - 12); ctx.textAlign = 'left';
        }
        x += w + gap;
      }
      y += ROW;
    }
    if (fullP.h !== canvas.height) fullP.setTexture(); else fullP.texture.modified();
    P = fullP; fullP.actor.setVisibility(true); tabP.actor.setVisibility(false);
  }
  // break text into lines that fit the width (keeps the panel's own line breaks)
  function wrap(text, width, maxLines) {
    ctx.font = `${INFO_FONT}px system-ui, sans-serif`;
    const out = [];
    for (const para of text.split('\n')) {
      let line = '';
      for (const word of para.split(/\s+/)) {
        const t = line ? `${line} ${word}` : word;
        if (ctx.measureText(t).width > width && line) { out.push(line); line = word; } else line = t;
      }
      out.push(line);
    }
    const lines = out.filter((l, i) => l || i < out.length - 1);
    if (lines.length > maxLines) { lines.length = maxLines; lines[maxLines - 1] += ' …'; }
    return lines.length ? lines : [''];
  }
  function roundRect(x, y, w, h, r) {
    ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }

  // ---- placement: room (metres) -> data (world) ---------------------------
  const P2W = new Float64Array(16);
  function toWorld(p) {
    const m = P2W;
    return [m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12], m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13], m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14]];
  }
  function dirToWorld(d) { const m = P2W; return norm([m[0] * d[0] + m[4] * d[1] + m[8] * d[2], m[1] * d[0] + m[5] * d[1] + m[9] * d[2], m[2] * d[0] + m[6] * d[1] + m[10] * d[2]]); }
  function updatePlane() {
    view.renderer.getActiveCamera().getPhysicalToWorldMatrix(P2W);
    const o = sub(sub(C, mul(R, PANEL_W / 2)), mul(U, H / 2));
    P.plane.setOrigin(...toWorld(o));
    P.plane.setPoint1(...toWorld(add(o, mul(R, PANEL_W))));
    P.plane.setPoint2(...toWorld(add(o, mul(U, H))));
  }
  // show the menu to the lower left of where the user looks, turned to face
  // them, so the data in front stays clear
  function placeAt(head, fwd) {
    const f = norm([fwd[0], 0, fwd[2]]), right = norm(cross(f, [0, 1, 0]));
    C = add(add(add(head, mul(f, 0.65)), mul(right, -0.36)), [0, -0.2, 0]);
    const toPanel = norm([C[0] - head[0], 0, C[2] - head[2]]);
    R = norm(cross(toPanel, [0, 1, 0]));
    const tilt = 0.3;                                    // lean back a little, easier to read
    U = norm(add([0, Math.cos(tilt), 0], mul(toPanel, -Math.sin(tilt))));
  }
  function placeInFront(viewer) {
    const p = viewer.transform.position;
    placeAt([p.x, p.y, p.z], rot(viewer.transform.orientation, [0, 0, -1]));
  }

  function drawRay(ray, r) {
    if (!r) { ray.a.setVisibility(false); return; }
    const t = panelDistance(r.o, r.d);
    const end = add(r.o, mul(r.d, t > 0 ? t : RAY_LEN));
    ray.src.setPoint1(...toWorld(r.o)); ray.src.setPoint2(...toWorld(end));
    ray.a.setVisibility(true);
  }
  // distance along the ray to the panel, or -1 when it misses
  function panelDistance(o, d) {
    const n = cross(R, U), den = dot(d, n);
    if (Math.abs(den) < 1e-6) return -1;
    const t = dot(sub(C, o), n) / den;
    if (t <= 0) return -1;
    const local = sub(add(o, mul(d, t)), sub(sub(C, mul(R, PANEL_W / 2)), mul(U, H / 2)));
    const u = dot(local, R) / PANEL_W, v = dot(local, U) / H;
    return u >= 0 && u <= 1 && v >= 0 && v <= 1 ? t : -1;
  }

  // ---- ray against the panel ------------------------------------------------
  function hitPanel(o, d) {
    const n = cross(R, U), den = dot(d, n);
    if (Math.abs(den) < 1e-6) return -1;
    const t = dot(sub(C, o), n) / den;
    if (t <= 0) return -1;
    const hit = add(o, mul(d, t)), local = sub(hit, sub(sub(C, mul(R, PANEL_W / 2)), mul(U, H / 2)));
    const u = dot(local, R) / PANEL_W, v = dot(local, U) / H;
    if (u < 0 || u > 1 || v < 0 || v > 1) return -1;
    const px = u * CW, py = (1 - v) * canvas.height;
    return layout.findIndex(b => b.it.action && px >= b.x && px <= b.x + b.w && py >= b.y && py <= b.y + b.h);
  }
  function onPanel(o, d) {
    const n = cross(R, U), den = dot(d, n);
    if (Math.abs(den) < 1e-6) return false;
    const t = dot(sub(C, o), n) / den;
    if (t <= 0) return false;
    const local = sub(add(o, mul(d, t)), sub(sub(C, mul(R, PANEL_W / 2)), mul(U, H / 2)));
    const u = dot(local, R) / PANEL_W, v = dot(local, U) / H;
    return u >= 0 && u <= 1 && v >= 0 && v <= 1;
  }

  // ---- per-frame input ------------------------------------------------------
  function frameLoop(time, frame) {
    if (!session) return;
    session.requestAnimationFrame(frameLoop);
    const dt = last ? Math.min(0.1, (time - last) / 1000) : 0; last = time;
    const viewer = frame.getViewerPose(ref);
    if (!viewer) return;
    view.renderer.getActiveCamera().getPhysicalToWorldMatrix(P2W);
    let rightRay = null, leftRay = null, rightBtn = null, leftBtn = null;
    for (const src of session.inputSources) {
      if (!src.gamepad || !src.targetRaySpace) continue;
      const pose = frame.getPose(src.targetRaySpace, ref);
      const r = pose ? { o: [pose.transform.position.x, pose.transform.position.y, pose.transform.position.z], d: norm(rot(pose.transform.orientation, [0, 0, -1])) } : null;
      if (src.handedness === 'right') { rightRay = r; rightBtn = src.gamepad.buttons; }
      else if (src.handedness === 'left') { leftRay = r; leftBtn = src.gamepad.buttons; }
    }
    const pressed = (btns, i, key) => {
      const now = !!(btns && btns[i] && btns[i].pressed), was = !!prevBtn[key];
      prevBtn[key] = now; return now && !was;
    };
    // left trigger or X: expand / fold the menu, in front of you
    const leftToggle = pressed(leftBtn, 0, 'lt') | pressed(leftBtn, 4, 'lx');
    if (leftToggle) { expanded = !expanded; placeInFront(viewer); hover = -1; draw(); }

    let h = -1, overMenu = false;
    if (rightRay) { h = hitPanel(rightRay.o, rightRay.d); overMenu = h >= 0 || onPanel(rightRay.o, rightRay.d); }
    if (h !== hover) { hover = h; draw(); }
    const trigDown = pressed(rightBtn, 0, 'rt');
    const trigHeld = !!(rightBtn && rightBtn[0] && rightBtn[0].pressed);
    if (trigDown && hover >= 0) {
      const it = layout[hover].it;
      if (!it.disabled) { try { it.action(); } catch (e) { console.error(e); } }
      draw();
    } else if (rightRay && !overMenu) {
      const ow = toWorld(rightRay.o), dw = dirToWorld(rightRay.d), mode = pickMode();
      if (mode === 'point' || mode === 'zone') { if (trigDown) { onPick(ow, dw); draw(); } }
      else if ((mode === 'box' || mode === 'lasso') && trigDown) stroke = { kind: mode, o: rightRay.o, dirs: [rightRay.d] };
      else if (mode === 'fly' && trigHeld && dt > 0) {                  // fly where the right controller points
        const cam = view.renderer.getActiveCamera(), s = cam.getPhysicalScale(), T = cam.getPhysicalTranslation();
        const step = FLY_SPEED * s * dt;
        cam.setPhysicalTranslation(T[0] - dw[0] * step, T[1] - dw[1] * step, T[2] - dw[2] * step);
      }
    }
    // box / lasso: grow the outline while the trigger is held, select on release
    if (stroke) {
      if (trigHeld && rightRay) {
        const lastD = stroke.dirs[stroke.dirs.length - 1];
        if (stroke.kind === 'box') stroke.dirs = [stroke.dirs[0], rightRay.d];
        else if (dot(lastD, rightRay.d) < Math.cos(0.6 * Math.PI / 180)) stroke.dirs.push(rightRay.d);
      } else {
        const st = stroke; stroke = null;
        const dirs = st.kind === 'box' ? [st.dirs[0], st.dirs[st.dirs.length - 1]] : st.dirs;
        if ((st.kind === 'box' && dirs.length === 2) || (st.kind === 'lasso' && dirs.length >= 3)) {
          try { onRegion(st.kind, toWorld(st.o), dirs.map(dirToWorld), dirToWorld([0, 1, 0])); } catch (e) { console.error(e); }
        }
        draw();
      }
      drawStroke();
    } else strokeA.setVisibility(false);
    updatePlane();
    drawRay(rays.right, rightRay); drawRay(rays.left, leftRay);
    if (time > redrawAt && expanded) { redrawAt = time + 1000; draw(); }   // live status once a second
  }

  return {
    get expanded() { return expanded; },
    setStatus(t) { statusText = t; },
    // for automated tests: where the panel and its buttons are
    get stroke() { return stroke; },
    debug: () => ({ C, R, U, H, W: PANEL_W, CW, CH: canvas.height, expanded, buttons: layout.map(b => ({ text: b.it.text, x: b.x, y: b.y, w: b.w, h: b.h, action: !!b.it.action })) }),
    redraw() { if (session) draw(); },
    async start(s) {
      session = s; last = 0; prevBtn = {}; hover = -1; expanded = false;
      ref = await s.requestReferenceSpace('local');
      // the app handles all controller input in VR (menu, fly, pick)
      const interactor = view.fsrw.getInteractor();
      savedStyle = interactor.getInteractorStyle(); interactor.setInteractorStyle(null);
      placeAt([0, 0, 0], [0, 0, -1]);                    // 'local' space starts at the head
      draw(); updatePlane();
      view.renderer.addActor(tabP.actor); view.renderer.addActor(fullP.actor);
      view.renderer.addActor(rays.right.a); view.renderer.addActor(rays.left.a); view.renderer.addActor(strokeA);
      stroke = null;
      s.requestAnimationFrame(frameLoop);
    },
    stop() {
      if (!session) return;
      session = null;
      view.renderer.removeActor(tabP.actor); view.renderer.removeActor(fullP.actor);
      view.renderer.removeActor(rays.right.a); view.renderer.removeActor(rays.left.a); view.renderer.removeActor(strokeA);
      stroke = null;
      const interactor = view.fsrw.getInteractor();
      if (savedStyle) interactor.setInteractorStyle(savedStyle);
      savedStyle = null;
    },
  };
}
