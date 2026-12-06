# Quest 2 hand checks

What the automated tests can't see, checked by hand on a Quest 2 over Quest Link with the Oculus Touch Controller profile. Each change that touches XR adds its own section, named by its issue. Run every section's checks before a study session, and file anything that fails as its own issue. Run the opt-in live test then too (`LiveProactiveTests`; README, "Live test"), which no default run does: it is what covers the Space with the real sidecar and model, under `proactive` on the fixture `cars` Space, on the simulated rig.

Unless a section says otherwise, open a Space with several Specs, such as `--dataset Iris`, and give `--recordings <dir>` so the session folder is easy to find.

## The DXR Space (#38)

Carried over from [#38](https://github.com/OpenCIVAN/Proactive-VLM/issues/38), where it was first checked.

- [ ] The Space opens in full VR on Quest 2 over Quest Link (ADR 0001, ADR 0003)
- [ ] Walking within the play area works, and the right thumbstick snap turns
- [ ] Both controllers show a ray
- [ ] Pointing a ray at a Mark shows its row's values (DXR tooltip)
- ~~Setting a Filter on one Chart hides the same rows on every Chart in the Space~~ (deferred to [#39](https://github.com/OpenCIVAN/Proactive-VLM/issues/39); not part of this check)
- [ ] Grabbing a Chart's anchor moves and turns it
- [ ] Restarting the session puts every Chart back on the same arc
- [ ] DXR's in-VR editing GUI doesn't appear on any Chart

## Mark hovers, Chart grabs and controller buttons (#49)

Every check of what `events.jsonl` logs as the User hovers, grabs and presses runs on the simulated rig in the PlayMode suite (`HandCheckTests`; README, "PlayMode suite"): hovers with either ray, a fast sweep, a ray through a cluster in the 3D Chart, both rays on one Chart, the first grab DXR ignores and a second that moves and turns the Chart, trigger and grip on each hand, and a trigger held 3 s. So do the tooltips each hover shows, the grab moving the Chart, the colour XRI picks for each ray, and the colour each ray draws, blue over a Mark and red over nothing, probed in captures (`CaptureCheckTests`; README, "Capture pixel probes"). Nothing is left to check by hand.

## Head pose, Charts in view and the faced Chart (#50)

What `charts_in_view`, `chart_faced` and `head.csv` log as the head turns, tilts and walks, and after a Chart is carried somewhere new, is checked on the simulated rig in the PlayMode suite (`HeadViewHandCheckTests`; README, "PlayMode suite"), and the frame time it costs, turning from Chart to Chart in the Iris Space, by the frame-time tests (README, "Frame-time tests"). Nothing is left to check by hand.

## Captures of the User's view (#53)

Which moments are captured, under which name, with which `capture_taken`, the `capture` each `chart_visit` names, and what each capture shows (upright and not mirrored, the tooltip, the blue ray on the Mark rather than the red ray where it pointed later) are checked on the simulated rig in the PlayMode suite, by probing the captures' pixels (`CaptureCheckTests`; README, "Capture pixel probes"). The Left Eye Check, that a Visit's start capture and a Dwell's are the middle band of the left eye's own image, its full width, from the same place, upright and not mirrored, with the tooltip and the blue ray in the same place, runs on OpenXR's Mock Runtime, outside batch mode (`LeftEyeCheckTests`; README, "The left eye"). Frame time with captures on, and on the frames a capture is taken, is checked by the frame-time tests (README, "Frame-time tests").

The Left Eye Check's reading of the left eye's image (a slice of the eye texture, its rows flipped where textures start at the top) is checked only on the Mock Runtime, on Direct3D 11 in the editor. Quest Link's own runtime, its eyes' asymmetric projections as the capture cuts them to its frame, and how Link lays out its eye textures are not, so the check stays on the headset:

- [ ] Over Quest Link, select `View Capture` under `Main Camera` in the Hierarchy once the Space runs and tick **Left Eye Check**, so each capture also saves the left eye's own image beside it as `<name>-left-eye.jpg`. Turn to a Chart with a ray resting on one of its Marks, its tooltip up, and hold still for about 2 s: `V<n>-start-left-eye.jpg` is the whole of what the left eye saw, upright and not mirrored, and `V<n>-start.jpg` is its middle band, its full width, from the same place, with the tooltip and the blue ray in the same place

## The agent's sidecar (#57)

First written for the linking agent's `--condition template`, which is gone ([ADR 0009](adr/0009-agent-guides-at-help-needed-moments.md)); the checks now run under `proactive`. Against a fake sidecar on the simulated rig, the PlayMode suite checks the rest of what was checked here (`SidecarHandCheckTests` and `SidecarTests`; README, "The fake sidecar"): the error, and no session folder, when the sidecar can't be reached or refuses the session; `session.json`'s `condition`, `sidecar` and `model`; a Help-Needed Moment captured, posted and answered, in that order, with its `agent_request` and `agent_response`; the moment's `captures/H<n>.jpg` showing the same view as the Visit's `-start.jpg`, by their pixels; a slow sidecar waited for without holding up the Space; the Space closing while the sidecar holds its answer; and `status` 0 with an `error` once the sidecar stops mid-session. The request the fake is given there is what `triggers.jsonl` holds; what the real sidecar answers and writes is checked by its own tests (README, "Sidecar tests"). Frame time with the sidecar called at Help-Needed Moments, against the fake, is checked by the frame-time tests (README, "Frame-time tests"). Where the two real processes meet, the Space's health check and moments answered by the real sidecar, which writes `triggers.jsonl`, is checked by the opt-in live test, with the model server as well (`LiveProactiveTests`; README, "Live test"). Nothing is left to check by hand.

## Cards above the faced Chart, with haptic, fade and B to dismiss (#58)

Against a fake sidecar on the simulated rig, the PlayMode suite checks the rest of what was checked here (`CardHandCheckTests`; README, "The simulated rig" and "The fake sidecar"): where a Card stands, over the faced Chart's middle, its panel 8 cm above everything the Chart draws and covering none of it as the head sees it, upright and turned to the head as the User walks to either side; `card_shown` straight after the `agent_response`, with its Card and the Chart's Spec file; its text, its `card_text` wrapped; one haptic impulse, to the hand that did the second Dwell, as it shows, with `card_shown`'s `hand`; B dismissing it at once, and B with no Card logging nothing; the trigger doing nothing to it while the grip still grabs a Chart's anchor; the fade after about 14 s, with `card_ignored`; `stale` when the User turns away and back while the sidecar holds its answer; and the Card's panel in a capture taken while it shows, and not in one taken before. `OfferHandCheckTests` checks a moment while an offer shows (`card_showing`) and the model staying silent (`model_silent`), each showing nothing new. What's left is what only the headset shows.

Start the model server and the sidecar (README, "The model server") and launch with `--dataset Iris --condition proactive`. Cards are described in the README, "Cards". Dwell on a row of a Chart (rest a ray on a Mark for about 2 s and move it off into empty space), then hold still until an offer shows; staying silent is often the model's answer, so pause again if none does.

- [ ] A Card's text is sharp and easy to read from where you stand, and still as you walk to one side
- [ ] Do the Dwell with the left ray: the pulse on the left controller as the Card appears is felt once, brief and not startling; likewise on the right with the right ray

## A rings a Card's cited row (#59): removed

A ringing the row a Card cited went with the linking agent (#91, [ADR 0009](adr/0009-agent-guides-at-help-needed-moments.md)), and is in `pre-proactive`. A now accepts an Offer Card (#84, below). Nothing is left to check.

## The model server, with the Space in Quest Link (#48)

Start the model server and the sidecar (`docker compose up --build`; the README, "The model server") and wait for the sidecar's `Application startup complete`, then the Space with `--dataset Iris --condition proactive`. The frame-time tests (README, "Frame-time tests") time the app's own frames in batch mode, with no headset and no frame presented, so they can't see Quest Link's compositor, or the eyes' rendering sharing the GPU with the model; these checks stay by hand.

- [ ] Frame time with the model loaded: in the Oculus Debug Tool's Performance HUD, app frame time and dropped frames while turning from Chart to Chart and dwelling on Marks are no worse than under `--condition none` with the model server stopped. If they are, say so on #45, with the numbers; the step down is Qwen3.5-4B (`MODEL=Qwen/Qwen3.5-4B` in `.env`)
- [ ] Frame time while the model answers: no visible hitch as an offer is asked for and shown, with `agent_response` `latency` in `events.jsonl` noted for a few Help-Needed Moments
- [ ] Offers under `proactive`: after a few Dwells on one Chart and a pause, an offer the model wrote shows above the faced Chart; its `triggers.jsonl` line has `raw_output`, `finish_reason` `stop` and every check `passed`

The opt-in live test (`LiveProactiveTests`; README, "Live test") covers that the chain answers, not this: it also passes when a Card is suppressed, whatever the `finish_reason`, and doesn't check where a Card stands.

## A runs the agent's steps, ending in a Finding on the Chart (#84)

Against a fake sidecar on the simulated rig, the PlayMode suite checks the rest of what was checked here (`StepsHandCheckTests`; README, "The agent's steps"): A accepting the offer showing, with `offer_accepted`; three steps posted, each once the Chart Projection the last looked at was saved, with a line for each on the Card; the Finding below the faced Chart, parented to it, its leader line from the note's top to the Chart's bottom front edge, staying after the Card fades and moving with its Chart; no offer asked for while the agent works; and a failed step, or a third with no Finding, telling the User. What's left is what only the headset shows, with the real model.

Start the model server, the sidecar and the Space with `--dataset Iris --condition proactive`. Pause on a Chart until an offer shows, and press A.

- [ ] The step lines on the Card are easy to read from where you stand while they change, and the wait for each step is noted (`agent_response` `latency`)
- [ ] The Finding's title and label are easy to read from where you stand and from across the arc, and its leader line shows which Chart it belongs to
- [ ] With two or three Findings on one Chart, and one on a neighbour, the notes don't cover each other or a Chart, and don't get in the way of reading the Charts

## B stops the agent mid-steps (#85)

Against a fake sidecar on the simulated rig, the PlayMode suite checks all of this (`StepsHandCheckTests`; README, "The agent's steps"): B while a step's answer is held back taking the Card down, with `card_dismissed` then `agent_stopped` naming that step; no more steps posted; the late answer logged as `agent_response` and nothing else, and no Finding; and B once the run has ended only dismissing its Card. What's left is what only the headset shows.

- [ ] B mid-steps, with the real model, takes the Card down at once, and nothing appears on the Chart afterwards
