# Week 4 continuation (P2 design; handoff between Claude sessions)

Week 3 is FROZEN at `6b94373` (`docs/week3-report.md`). Do not change Week 3 results, the COCO workload/images/threshold,
or the P0/P1 experiment. Rules from Week 3 still apply: edit local first, build, test, review diff, commit as
`krxa14 <<author-email-redacted>>` with NO Co-Authored-By/Claude/Anthropic text, push, `git fetch`, verify local HEAD ==
origin/main; never `git reset --hard` / `git clean -fd`; no secrets, build output, datasets or clips in Git; evidence
labels VERIFIED / TEST VERIFIED / CODE INSPECTED / INFERRED / UNKNOWN; never invent measurements.

## ORDER AGREED WITH THE USER
1. Final Week 3 live P1 check - DONE (report section 17).
2. Freeze Week 3 - DONE (`6b94373`).
3. P2 design: 96x72 grayscale thumbnail + cheap frame-to-frame change score, NO scheduling decisions - DONE (below).
4. Collect development change scores (development footage ONLY: normal movement, stationary scenes, bottle appearances,
   head turns), save distributions, derive candidate thresholds at the 70th / 85th / 95th percentiles.
5. Implement P2: one protected slot for change-triggered frames, one fallback slot for ordinary recent frames, still one
   detector worker, dispatch alternates protected/fallback starting with protected, everything bounded.
6. Evaluate P0 vs P1 vs P2 on identical controlled workloads: event preservation, detection timing, latency,
   dropped/replaced frames, FALSE PROTECTION (e.g. head turns). Do not tune P2 on the final evaluation footage.

## STEP 3 - COMPLETE (TEST VERIFIED on JVM + VERIFIED on the Pixel; synthetic and COCO-still inputs, not footage)
- `change/LumaThumbnail.kt`: whole visible area (crop rect) STRETCHED to 96x72 by exact area averaging over the Y plane
  (no colour conversion, no letterbox; chosen because glasses frames are portrait and the same transform is applied to
  every frame). Integer floor cell mapping, rounded mean, honours row/pixel stride and crop, requires >= 96x72.
- `change/ChangeScorer.kt`: score = mean absolute difference of consecutive thumbnails in gray levels (0 = identical,
  255 = black vs white); `NO_PREVIOUS = -1.0` for the first frame / after `reset()`; two 6,912-byte thumbnails swapped, no
  allocation per call; no threshold, no scheduling. `change/FrameChange.kt`: adapter for `OwnedYuvFrame`.
- JVM `ChangeScoreTest` 10/10: constant images, exact match against an independent naive reference (incl. odd sizes),
  exact block downscale, stride/crop, invalid regions rejected, identical = 0, known values 255 / 155 / 50, monotone
  with amount of change, determinism, same scene at 504x896 and 360x640 scores < 2. Mutation-checked (rounding, abs).
- Device `ChangeScoreDeviceTest` 2/2 (Pixel 10a). Cost budget declared BEFORE the run: 504x896 idle median <= 2 ms and
  p99 <= 5 ms; under flat-out detector load median <= 4 ms and p99 <= 10 ms. Measured (3000 frames each, thumbnail +
  difference): 360x640 idle median 0.458 / p99 0.490 ms; 504x896 idle 0.834 / 0.880; 640x480 idle 0.595 / 0.633;
  504x896 under detector load 0.840 / 0.899 (max 1.261). Budget met by 2.4x-11x. Frame period is 41.7 ms.
- Sanity on the COCO workload frames through the `OwnedYuvFrame` adapter: identical consecutive frames score exactly 0
  (0 exceptions in 1,093 pairs); the 22 image changes score 45.5-95.2 (min 45.48). These are hard scene cuts, NOT a
  model of head turns or bottle appearances; no threshold is implied. COCO stills are not development footage.
- Memory is bounded by construction (CODE INSPECTED); a runtime allocation count was not measured.

## OPEN DESIGN POINTS FOR STEP 4 (decide with data, do not guess)
- The live glasses stream switched 504x896 -> 360x640 about 8 s into the session (report section 17). Thumbnails are
  comparable across sizes (JVM test: same synthetic scene scores < 2), but real footage must show whether the switch
  produces a false spike. `reset()` on resolution change is available if it does.
- Frame-to-frame difference is between CONSECUTIVE ARRIVING frames at about 21-24 fps, so slow motion yields small
  scores; whether to compare against a lagged frame is a question for the development distributions, not decided.
- Development footage must come from the glasses (user action) or recorded clips (`files/record_clip`), kept out of Git.

## STEP 4 PREPARATION - COMPLETE (TEST VERIFIED + VERIFIED on the Pixel with a MOCK stream)
- Opt-in observer, default OFF: marker `files/log_change_score` makes `LiveDetectionPipeline(logChangeScore = true)` compute
  the change score of EVERY decoded frame before admission (decoder thread, under 1 ms) and write `change_score`, `w`,
  `h` into that frame's ledger row (null score for the first frame of a session). It makes no scheduling decision, so P0/P1
  behaviour is unchanged. `FrameLedger` gained an optional `extra` member provider (absent unless enabled).
- Marker `files/record_clip` (Week 3) additionally saves the compressed stream of each session to `files/clips/` so
  alternative score definitions can be recomputed offline. Clips and logs stay out of Git.
- Tests: JVM 69/69 (new: ledger extra members), Python `tools/week4` 4/4 (`change_distribution.py`: percentiles, pooled
  thresholds, exceedance, arrival ordering, size-switch detection). Device: `ChangeObserverMockTest` OK (rows carry
  score and size when enabled, none when disabled; mock scores n=242, min 0.90, median 4.67, max 52.76; MOCK ONLY),
  regressions `LiveDetectionPipelineMockTest` 6/6 and `DeterministicInputMockTest` OK.
- `tools/week4/change_distribution.py` turns development ledgers into per-scenario distributions, pooled 70/85/95th
  percentile candidate thresholds and per-scenario exceedance rates. It selects nothing.

## DEVELOPMENT FOOTAGE PROTOCOL (needs the user and the glasses)
Five sessions of about 60 s each, one scenario per session, all with the glasses worn and the phone connected. This is
DEVELOPMENT footage only. The evaluation footage will be recorded LATER, separately, and never used to choose a threshold.
1 stationary: look at one static scene (e.g. a desk), no bottle, hold still.
2 normal movement: ordinary slow looking-around and walking, no bottle.
3 bottle appearances: bottle out of view, then brought into view for about 0.5 s and about 1.5 s, repeated about 8 times each.
4 head turns: quick left-right and up-down head turns, no bottle, about 15-20 turns.
5 hand movement and lighting change: hand waving in front of the glasses, lights on/off or window blinds, no bottle.
Sessions are mapped to scenarios by order and checked by frame count and duration.

## NEXT ACTION
Run the development sessions above, pull the frame-event files and clips, run `tools/week4/change_distribution.py`, record the
distributions in `docs/week4-dev-change-scores.md` (summary only), then choose a threshold from development data. P2 scheduling
is NOT implemented yet.

## STEP 5 - P2 IMPLEMENTED (TEST VERIFIED on the JVM only; device + glasses checks pending)
See `docs/week4-report.md`: Week 3 re-verification table, the three gaps fixed (SDK-callback arrival time, pixel-byte
accounting/enforcement, per-row memory fields), P2 design and tests, and the physical validation checklist (section 7).
Threshold is the TEMPORARY functional default 0.05 (normalized) until Week 5 picks one from development footage and writes it
to `files/p2_threshold`. Gradle could not run in that session: run `./gradlew assembleDebug testDebugUnitTest` first.
