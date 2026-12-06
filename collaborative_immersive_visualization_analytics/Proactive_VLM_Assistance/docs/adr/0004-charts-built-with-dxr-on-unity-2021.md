# Charts are built with DXR, on Unity 2021.3

Every Chart is a DXR Vis (Sicat et al., IEEE VIS 2018) drawn from a researcher-written Spec, replacing our own pipeline of Column Type inference, Schema, Chart rules, Stages, Shelf and Filter panels. Using an established toolkit rather than our own visualization pipeline is a non-negotiable course requirement. To stay on the only DXR code that runs on OpenXR and XR Interaction Toolkit (its `standalone` branch, Unity 2021.2 with XRI 2.0), the project moved down from Unity 6000.6 to Unity 2021.3 LTS with XRI 2.5; DXR itself is vendored unmodified.

## Considered Options

- **DXR for rendering only, behind our Chart rules**: keeps automatic Chart generation from any CSV, rejected so that DXR replaces the whole pipeline rather than sitting under one of our own.
- **Port DXR forward to Unity 6 and XRI 3**: keeps the newer engine, rejected in favour of matching the Unity line DXR was tested on.
- **Add aggregate and bin transforms to DXR, or pre-aggregate into derived CSVs**: rejected; Charts draw a Dataset's CSV as is, one Mark per row.

## Consequences

- No Pie, Histogram, Line or summed Bar Charts: DXR draws one Mark per row and has no line or pie mark. A Dataset that needs summarising or cleaning is fixed by hand, not by code.
- DXR reads numbers with `float.Parse`, so a blank cell in a numeric field breaks its Chart; our code checks Specs against the CSV before DXR builds anything.
- Every Mark is an XRI interactable with a collider, so Datasets of over ~10k rows may drop frames on Quest Link. Not yet measured.
- DXR's authors tested it on an HTC Vive only. It has since been checked by hand on Quest 2 over Quest Link (#38, `docs/quest2-hand-checks.md`).
- ADR 0003 still holds, on XRI 2.x rather than 3.x. ADR 0002 still holds: DXR Marks are 3D geometry.
- The code this replaces is tagged `pre-dxr` before it is deleted.
