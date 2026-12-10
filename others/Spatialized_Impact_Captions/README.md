# Exploring Spatialized Impact Captions for Immersive Comedy in Virtual Reality

**Project team:** Jialiang Gu and Shiwei Hong

PunchCap explores how timed, spatially anchored captions can augment an immersive comedy performance. This public CoMIC submission includes a desktop demonstration, reusable playback and cue code, and a project report and slides.

## Try the desktop demo

Download [`demo.html`](demo.html) and open it in a desktop browser. Select **Play**, drag the playback slider, or change the **View** angle. At 1.4 s the caption follows the right hand, and at 6.0 s it follows the left hand. The 12-second demo runs locally with generated motion and sample captions.

## Playback and caption code

- [`motion.ts`](motion.ts) contains the playback clock and orientation interpolation.
- [`pose-sampling.ts`](pose-sampling.ts) samples head and hand motion on the playback timeline, including timing offsets and tracking-gap handling.
- [`caption-timeline.ts`](caption-timeline.ts) selects active cues and resolves hand or stage anchors to scene coordinates.
- [`caption-runtime.test.ts`](caption-runtime.test.ts) exercises the implementation with synthetic frames and captions.

Run the tests from this directory with Node.js 24. No package installation is needed.

```sh
node --test caption-runtime.test.ts
```

The TypeScript modules are an extract of the PunchCap implementation. The offline HTML demo is a standalone preview of the same timing and anchoring ideas.

## Project materials

- [Caption design and sample cues](caption-cues.md)
- [Public project report](project-report.pdf)
- [Public project slides](project-slides.pdf)

## Project responsibilities

The team’s status report recorded the following planned division of work.

- **Shiwei Hong** — caption content and study preparation.
- **Jialiang Gu** — playback and configuration support, plus quantitative analysis.
- **Shared** — integration and interpretation.

The public files cover the software and the synthetic demo. The demo is a desktop preview.
