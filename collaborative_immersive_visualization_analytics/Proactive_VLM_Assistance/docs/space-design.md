# Space design (v2: DXR)

The design for the immersive Space, settled in design interviews. Terms are as defined in [GLOSSARY.md](../GLOSSARY.md); architectural decisions are in [docs/adr/](adr/). v2 replaces our own Chart pipeline with the DXR toolkit ([ADR 0004](adr/0004-charts-built-with-dxr-on-unity-2021.md)); v1, with Stages, a Shelf and generated Charts, is tagged `pre-dxr`.

The VLM agent is **out of scope** here: it is settled in its own ADRs and described in the README. The user study is still to be designed (see [Open](#open)).

## Platform

- Unity 2021.3 LTS app on a Meta Quest 2, tethered to a PC via Quest Link / Air Link ([ADR 0001](adr/0001-unity-native-tethered-quest-2.md)).
- OpenXR + XR Interaction Toolkit 2.5 ([ADR 0003](adr/0003-openxr-and-xr-interaction-toolkit.md)).
- DXR from its `standalone` branch, vendored unmodified ([ADR 0004](adr/0004-charts-built-with-dxr-on-unity-2021.md)).
- Full VR, no passthrough or mixed reality.

## Datasets and Specs

- A Dataset is a CSV file with a header row in `Assets/StreamingAssets/DxRData/`.
- Each Dataset has a folder of Specs, `Assets/StreamingAssets/DxRSpecs/<dataset>/`, written by the researchers. A Spec is a DXR JSON spec for one Chart.
- Every Spec in a folder draws that folder's Dataset; the Space holds one Chart per Spec.
- Charts draw the CSV as is: one Mark per row. Nothing is summed, binned, cleaned or sampled. A Dataset that needs any of that is fixed by hand.
- Only Charts DXR draws natively: bars, points, ticks and its other marks, in 2D or 3D. There is no Pie, Histogram, Line or summed Bar.

## Opening a Space

- `--dataset <name>` opens the Space for `DxRSpecs/<name>/`. There is no in-VR Dataset list and no `--chart`.
- One Unity scene; our code creates the Charts.

## Checking Specs

Before any Chart is built, our code checks every Spec in the folder:

- it draws the folder's Dataset, the same CSV as every other Spec, and declares itself linked (`"linked": "true"` in its `data`); DXR links Filters only between linked Charts on the same CSV;
- every value of a field DXR reads as a number is present and reads as a number the way DXR reads it (DXR's `float.Parse` would otherwise throw with no field or line). DXR reads as numbers the fields a channel marks `quantitative` or scales `linear`, `sequential` or `none` (except colours and text), those of channels it doesn't scale itself, the `opacity`, `ydirection` and `zdirection` fields whatever their type unless the Spec gives their domain, and the fields of `thresholdFilter` and `rangeFilter` Filters;
- it marks no field `temporal`: DXR has no time scale, so a temporal position fails and a temporal colour needs numbers. A Date is drawn as `ordinal` instead, one step per distinct value.

The error names the Spec, the field and the CSV line, for example "sales-revenue.json: Revenue is blank on line 21 of sales.csv". DXR's own exceptions while building a Chart are caught from Unity's log and shown as `<spec file>: <DXR's message>`.

**Any error stops the whole Space:** no Chart opens, and the error shows in VR where the Charts would be and in the Console. Nothing is silently skipped.

## Layout

- The Charts stand in an arc around the user, in Spec filename order (`01-units-revenue.json`, `02-revenue-by-date.json`, ...), each turned to face the user.
- The arc is 2.2 m out. Each Chart gets an angle in proportion to its measured width, with a fixed gap between neighbours, so they don't overlap; only if the Charts would span more than 180° does the radius grow.
- There are no Stages and no Shelf.

## Interaction

| Action | How |
|---|---|
| See a value | Point the controller ray at a Mark; DXR's tooltip shows its row |
| Filter | DXR's threshold and toggle Filters, declared in the Spec |
| Move or turn a Chart | Grab its DXR anchor |
| Move | Walk within the play area; snap turn for seated use. No teleport |
| Accept an Offer Card | A on the right controller: the agent works on it in up to 3 steps, ending in a Finding that stays on the Chart |
| Dismiss a Card | B on the right controller, which also stops the agent mid-steps; left alone, an offer fades after 15 s |

- **Filters are linked:** a Filter set on one Chart hides the same rows on every Chart in the Space. Deferred: DXR draws Filters but they can't be operated yet ([#39](https://github.com/OpenCIVAN/Proactive-VLM/issues/39)).
- **Moves are forgotten:** every session opens on the arc; to change where a Chart stands, change its place in the Spec order.
- **DXR's in-VR GUI is off:** the user can't change a Chart's mark, data or encodings, so every user sees exactly the Charts the researchers wrote.

## Open

To be settled before the study runs:

- **The VLM agent:** settled. It guides the User at Help-Needed Moments with Offer Cards, sees only what the User could see, takes nothing from the User but A or B, and runs as a localhost sidecar on a local open-weight model ([ADR 0005](adr/0005-agent-sees-only-what-the-user-could-see.md), [0006](adr/0006-agent-links-from-attention-user-records-nothing.md), [0007](adr/0007-agent-is-a-localhost-sidecar-on-an-open-model.md), [0008](adr/0008-researcher-sets-the-analysis-goal.md), [0009](adr/0009-agent-guides-at-help-needed-moments.md)). Its design is [#76](https://github.com/OpenCIVAN/Proactive-VLM/issues/76).
- **User study:** design. The agent is compared against no agent (`--condition none`), and the study's final Dataset is still to be chosen.
- **Large Datasets:** whether `hour.csv` (17,379 rows) and `online_shoppers_intention.csv` (12,330 rows) keep frame rate on Quest Link, given every DXR Mark is an XRI interactable. To be measured before deciding anything.
- **Known data problems:** `sales.csv` has two blank Revenue cells, so a Spec using Revenue fails until they are fixed by hand. `every-chart.csv` was made for the v1 Chart rules.
