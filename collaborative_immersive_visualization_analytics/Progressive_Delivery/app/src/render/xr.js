// VR mode (WebXR) for a Meta Quest or any OpenXR headset.
//
// vtk.js renders WebXR through its WebGL back end only. The app runs on WebGPU;
// entering VR switches the same scene to WebGL (view.useWebGL) and exiting
// switches it back (view.usePrimary), so nothing is reloaded. The page must be
// opened in a browser that has WebXR: Chrome/Edge on the PC with Quest Link or
// Air Link, or the Quest Browser. (Standard Electron builds have no WebXR runtime.)
//
// While in VR the headset pose drives the vtk camera, so the progressive
// loader ranks zones by where the user is actually looking.
// Controls: hold the right trigger to fly where the right controller points.
import vtkWebXRRenderWindowHelper from '@kitware/vtk.js/Rendering/WebXR/RenderWindowHelper';
import { XrSessionTypes } from '@kitware/vtk.js/Rendering/WebXR/RenderWindowHelper/Constants';

// world "up" axis of the data -> vtk physical up/north (north = the way the user faces)
const AXES = {
  z: { up: [0, 0, 1], north: [0, 1, 0] },
  y: { up: [0, 1, 0], north: [0, 0, -1] },
  x: { up: [1, 0, 0], north: [0, 0, 1] },
};

/** 'ok' | 'no-webxr' | 'no-headset' */
export async function xrSupport() {
  if (!navigator.xr) return 'no-webxr';
  try { return (await navigator.xr.isSessionSupported('immersive-vr')) ? 'ok' : 'no-headset'; }
  catch { return 'no-headset'; }
}

export function createXR(view) {
  let helper = null, session = null, onEnd = () => {}, last = null;

  // Put the dataset centre `distance` metres in front of the user, slightly
  // below eye level, scaled so its largest side is `sizeM` metres.
  function place({ bmin, bmax, sizeM, up }) {
    const cam = view.renderer.getActiveCamera();
    const ax = AXES[up] || AXES.z;
    cam.setPhysicalViewUp(...ax.up);
    cam.setPhysicalViewNorth(...ax.north);
    const C = [0, 1, 2].map(a => (bmin[a] + bmax[a]) / 2);
    const extent = Math.max(bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2]) || 1;
    const s = extent / sizeM;                                  // world units per metre
    const P = [0, -0.25, -(sizeM / 2 + 0.6)];                  // where the centre should appear (metres)
    // physical = R (world + T) / s  ->  T = s R^T P - C
    const right = [ax.north[1] * ax.up[2] - ax.north[2] * ax.up[1], ax.north[2] * ax.up[0] - ax.north[0] * ax.up[2], ax.north[0] * ax.up[1] - ax.north[1] * ax.up[0]];
    const RtP = [0, 1, 2].map(j => right[j] * P[0] + ax.up[j] * P[1] - ax.north[j] * P[2]);
    cam.setPhysicalScale(s);
    cam.setPhysicalTranslation(...RtP.map((v, j) => s * v - C[j]));
    cam.setClippingRange(0.05 * s, 100 * s);
    last = { bmin, bmax, sizeM, up };
  }

  return {
    get active() { return !!session; },

    // Must be called directly from a click handler (browsers require a user gesture).
    enter(opts, onEnded) {
      if (session) return Promise.resolve();
      onEnd = onEnded || (() => {});
      const req = navigator.xr.requestSession('immersive-vr');
      return req.then(async (s) => {
        session = s;
        const glView = view.useWebGL();   // VR draws with WebGL; same scene, nothing reloaded
        // a fresh helper per session, and remember the scene's actors so the
        // controller rays it adds can be removed afterwards
        // controller rays are drawn by the VR menu (vtk.js draws them wrongly when the data's up axis is not Y)
        helper = vtkWebXRRenderWindowHelper.newInstance({ renderWindow: glView, drawControllersRay: false });
        view.xrActive = true;
        s.addEventListener('end', async () => {
          if (!session) return;
          session = null; view.xrActive = false;
          try { await helper.stopXR(); } catch { /* already ended */ }
          for (const a of view.renderer.getActors()) if (!view.isOwn(a)) view.renderer.removeActor(a);   // controller rays, menu
          view.usePrimary();              // back to WebGPU
          onEnd();
        });
        try {
          await helper.enterXR(s);       // sets up the XR layer and the per-eye render loop
          place(opts);
        } catch (e) {
          await s.end().catch(() => {});
          throw e;
        }
      });
    },

    // re-place without leaving VR (size or up axis changed)
    replace(opts) { if (session) place({ ...last, ...opts }); },

    async exit() { if (session) await session.end().catch(() => {}); },
    get session() { return session; },
  };
}
