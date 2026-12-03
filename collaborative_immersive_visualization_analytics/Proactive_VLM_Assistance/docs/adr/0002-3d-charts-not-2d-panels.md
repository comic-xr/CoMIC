# Charts are true 3D objects, not 2D panels

Charts in a Space are rendered as physical 3D geometry (extruded bars, a pie as a disc, a 3D scatter) rather than flat 2D charts on floating panels. This deliberately goes against conventional visualization guidance — 3D bars and pies introduce occlusion and perspective distortion — because immersive 3D presentation is itself the subject of the project. Do not "fix" this by flattening Charts onto panels without revisiting this decision.

## Considered Options

- **2D panels in a gallery**: most perceptually accurate, but little different from a desktop dashboard.
- **2D panels with depth used only where it encodes data**: a compromise, rejected in favour of full 3D.
