# Unity native app, tethered to a PC via Quest Link

Proactive-VLM is a Unity application targeting the Meta Quest 2, run tethered through Quest Link / Air Link rather than as a standalone APK or a WebXR page. Unity was chosen as the target engine; tethering was chosen because the VLM, the CSV files and the rendering budget all live on the PC, which removes the need for a network server and keeps 3D Charts within frame-rate on Quest 2's weak mobile GPU.

## Considered Options

- **WebXR**: zero-install and trivial CSV loading, rejected in favour of Unity.
- **Standalone Quest build**: portable, but requires a remote server for both Datasets and the VLM, and caps rendering at mobile-GPU levels.

## Consequences

- A PC with a Link-capable GPU is required for every session.
- A standalone build is still possible later, but will need a transport for Datasets and agent calls that does not exist today.
