# ContextLens

**ContextLens: An AI-Powered Augmented Reality Assistant for Contextual Object Understanding and Troubleshooting**

ContextLens is a mobile augmented-reality troubleshooting system that combines physical-device evidence, generative AI, troubleshooting knowledge, and an explicit state-based controller.

Instead of simply scanning a device and returning a general AI answer, ContextLens maintains an active troubleshooting session, tracks unresolved conditions, determines which checks or corrective actions are currently valid, presents guidance to the user, records the result, and requires explicit verification before declaring the problem solved.

The project was developed as a research prototype for mobile immersive computing using Unity, AR Foundation, ARKit, Node.js/Express, and vision-capable generative AI.

---

## Project Overview

ContextLens follows a closed-loop troubleshooting process:

```text
Scan device
    ↓
Identify device and problem
    ↓
Collect camera or user evidence
    ↓
Update troubleshooting state
    ↓
Determine eligible checks/actions
    ↓
Select the next troubleshooting step
    ↓
Present guidance to the user
    ↓
User performs the check or correction
    ↓
Record new evidence/result
    ↓
Repeat while problems remain
    ↓
Verify the original goal
    ↓
Complete the troubleshooting session
```

The important design principle is that **troubleshooting knowledge and next-step selection policy are separated**.

All experimental controller conditions can operate on the same:

- device and task
- troubleshooting knowledge
- observations
- supported conditions
- eligibility rules
- corrective actions
- verification requirements

Only the method used to choose the next eligible step changes.

---

# Research Question

The project investigates whether an adaptive troubleshooting controller can choose more useful diagnostic steps than a fixed sequence or an equally informed AI baseline while maintaining the same underlying troubleshooting knowledge.

The system also explores whether mobile AR can keep troubleshooting guidance connected to the physical device rather than forcing users to continually switch between the device and a separate instruction source.

---

# Experimental Conditions

ContextLens implements three controller conditions.

## Condition A — Equally Informed AI Baseline

Condition A sends the current troubleshooting context to the backend AI service.

The AI receives information including:

- detected device
- active troubleshooting task
- current observations
- supported conditions
- relevant documentation
- currently eligible troubleshooting steps

The AI selects one of the eligible candidates.

Condition A does **not** receive the adaptive usefulness/effort score used by Condition C.

The returned decision is validated by Unity before it is accepted.

During final development verification, Condition A successfully contacted the live backend and selected:

```text
ht_check_incoming_audio_format
```

from the currently eligible Home Theater candidates.

---

## Condition B — Fixed-Order Controller

Condition B does not use AI ranking or adaptive scoring.

It follows a predefined deterministic troubleshooting sequence and chooses the first currently eligible step in that order.

Example Home Theater order:

```text
1. ht_check_incoming_audio_format
2. ht_action_restore_multichannel_source
3. ht_check_projected_image_geometry
4. ht_action_restore_picture_geometry
5. ht_check_listening_mode
6. ht_action_set_multichannel_mode
7. ht_check_internal_speaker_test
8. ht_action_restore_speaker_configuration
9. ht_verify_original_goal
```

Final development verification confirmed that Condition B selected:

```text
ht_check_incoming_audio_format
```

at fixed position 1 and then:

```text
ht_action_restore_multichannel_source
```

at fixed position 2 after stereo/non-multichannel evidence was recorded.

---

## Condition C — Adaptive ContextLens

Condition C evaluates the currently eligible troubleshooting steps using diagnostic usefulness and estimated effort.

A simplified representation of the adaptive policy is:

```text
Score = Diagnostic Usefulness / (1 + Effort Penalty)
```

The selector reevaluates the eligible candidates whenever new evidence or an action result changes the troubleshooting state.

This allows ContextLens to prioritize a corrective action immediately when a supported fault has already been established instead of continuing unnecessary diagnostic checks.

---

# Final Home Theater Benchmark

The primary controlled benchmark uses:

```text
Device:
Arcam FMJ + Sony SXRD Home Theater

Problem:
The picture is too small and surround sound is not working.

Goal:
Restore and verify full-size projected video and multichannel surround audio.
```

The session tracks four main troubleshooting conditions:

```text
picture_sizing_mismatch
source_not_multichannel
listening_mode_mismatch
speaker_path_issue
```

The Home Theater knowledge catalogue contains curated diagnostic checks, corrective actions, and final verification steps.

The combined benchmark scenario is:

```text
HT5_CombinedPictureAndAudio
```

---

# Verified Adaptive Troubleshooting Flow

The final Condition C test demonstrated the following end-to-end logic:

```text
Incoming audio format check
        ↓
Stereo / non-multichannel detected
        ↓
source_not_multichannel = Present
        ↓
Restore multichannel source
        ↓
source_not_multichannel = Absent
        ↓
Projected image geometry check
        ↓
Picture sizing mismatch detected
        ↓
picture_sizing_mismatch = Present
        ↓
Restore picture geometry
        ↓
picture_sizing_mismatch = Absent
        ↓
Listening mode check
        ↓
Listening mode mismatch detected
        ↓
listening_mode_mismatch = Present
        ↓
Set multichannel listening mode
        ↓
listening_mode_mismatch = Absent
        ↓
Internal speaker test
        ↓
Speaker-path issue detected
        ↓
speaker_path_issue = Present
        ↓
Restore speaker configuration
        ↓
speaker_path_issue = Absent
        ↓
All supported conditions clear
        ↓
Final goal verification becomes eligible
        ↓
ht_verify_original_goal
        ↓
VerifiedSuccess
        ↓
SessionCompleted
```

The final Condition C run also produced an exported experiment CSV containing 34 logged entries.

---

# System Architecture

ContextLens consists of four major layers.

## 1. Mobile AR Frontend

Built with:

```text
Unity
C#
AR Foundation
ARKit XR Plugin
TextMeshPro
Xcode for iOS deployment
```

Responsibilities include:

- camera interaction
- mobile AR presentation
- device scanning
- evidence capture
- troubleshooting UI
- Action View
- experiment-condition control
- state visualization
- final verification display

---

## 2. Troubleshooting Controller

The controller maintains the active session state.

It tracks information such as:

```text
session ID
trial ID
selected device
active problem
current goal
observations
supported conditions
remaining conditions
performed actions
action results
context version
verification status
resolution status
```

The controller also prevents the system from reporting final success while supported conditions remain unresolved.

---

## 3. Knowledge Layer

ContextLens supports curated troubleshooting knowledge and a retrieval-oriented architecture.

The controlled Home Theater benchmark uses curated entries so that Conditions A, B, and C receive equivalent information.

The architecture also supports pre-indexed knowledge retrieval through the backend.

Retrieved knowledge is converted into the same troubleshooting check/action representation used by the controller.

This means ContextLens is **not designed to depend only on a single predefined dataset**.

The curated benchmark provides experimental control, while the retrieval path allows the architecture to extend beyond that benchmark.

---

## 4. Backend and Generative AI

The backend is implemented using:

```text
Node.js
Express
JavaScript
Vision-capable generative AI
HTTP/JSON
```

Important backend routes include:

```text
GET  /health
POST /scan
POST /retrieve
POST /ai-baseline
```

The backend supports:

- device/image analysis
- evidence interpretation
- knowledge retrieval
- Condition A AI-baseline decisions
- structured communication with Unity

AI responses do not directly overwrite trusted troubleshooting state.

Unity validates relevant information such as:

- session context
- context version
- eligible candidate
- active target
- current request

before accepting a response.

---

# Main Unity Components

Important scripts include:

```text
TroubleshootingController.cs

TroubleshootingSelector.cs

FixedOrderTroubleshootingSelector.cs

ContextLensExperimentModeController.cs

ContextLensExperimentLogger.cs

ContextLensKnowledgeRouter.cs

ContextLensAIBaselineController.cs

ContextLensTroubleshootingUI.cs

ContextLensTroubleshootingUIActions.cs

HomeTheaterTroubleshootingCatalogue.cs

EpsonTroubleshootingCatalogue.cs

HomeTheaterCameraEvidenceController.cs

HomeTheaterDevScenarioDriver.cs
```

These scripts separate state management, knowledge, evidence capture, controller policy, experiment logging, and UI behavior.

---

# Development Setup

## Requirements

### Unity / iOS

```text
Unity 6
Unity Hub
AR Foundation
ARKit XR Plugin
TextMeshPro
Xcode
iPhone
```

### Backend

```text
Node.js
npm
Express
AI API credentials
Internet connection
```

### Recommended Development Tools

```text
VS Code
Git
GitHub / GitHub Desktop
```

---

# Backend Setup

Open a terminal on the machine running the backend.

Example Windows development path:

```powershell
cd C:\Users\bhuvi\Documents\GitHub\ContextLens\backend
```

Install dependencies if this is the first run:

```powershell
npm install
```

Start the backend:

```powershell
node server.js
```

The local backend runs on:

```text
http://localhost:3000
```

Test:

```text
http://localhost:3000/health
```

A successful health check should return a response indicating that the ContextLens backend is running.

---

# Remote iPhone Access

During development, a secure tunnel was used so the iPhone could access the backend running on the development laptop.

The public tunnel URL may change depending on the active tunnel session.

When the tunnel URL changes, update the corresponding backend URLs used by the Unity components.

Examples include URLs for:

```text
/scan
/retrieve
/ai-baseline
```

Never commit private API keys or `.env` secrets to GitHub.

---

# Running ContextLens in Unity

## 1. Start the Backend

Start:

```powershell
node server.js
```

Make sure `/health` is working before testing backend-dependent features.

---

## 2. Start the Tunnel

Start the development tunnel used by your backend setup.

Confirm that the public `/health` endpoint is reachable.

---

## 3. Open the Unity Project

Open the ContextLens project using Unity Hub.

Open the main ContextLens scene.

Wait for Unity to finish compiling.

The Console should contain:

```text
0 red errors
```

Yellow Editor/XR warnings may appear when ARKit hardware services are unavailable in the Unity Editor.

---

## 4. Enter Play Mode

Click:

```text
▶ Play
```

The scan interface should appear.

---

# Development Home Theater Test

The project contains development context-menu commands for validating the controller without manually editing serialized state.

A typical Condition C test begins by starting the Home Theater session and selecting the next step using the active experiment condition.

Expected initial adaptive candidates include:

```text
ht_check_incoming_audio_format
ht_check_projected_image_geometry
```

The adaptive controller can then react to recorded evidence and update the next eligible step.

---

# Experiment Logging

ContextLens contains an experiment logger for recording important controller events.

Examples include:

```text
SessionStarted
ConditionSelected
StepSelected
ObservationRecorded
ActionAttempted
ActionResultObserved
VerificationStarted
VerificationCompleted
SessionCompleted
SystemEvent
```

Logs can be exported as CSV for later evaluation.

The CSV output captures information such as:

```text
participant
condition
trial/session
context version
event
selected step
timing
state transitions
verification outcome
```

---

# Final Verification

ContextLens does not treat a successful corrective action as automatic proof that the user's original problem is solved.

Final verification becomes eligible only after the tracked supported conditions are cleared.

For the Home Theater benchmark:

```text
picture_sizing_mismatch = Absent
source_not_multichannel = Absent
listening_mode_mismatch = Absent
speaker_path_issue = Absent
```

After these conditions are clear, the system can select:

```text
ht_verify_original_goal
```

A successful verification results in:

```text
VerificationCompleted
VerifiedSuccess
SessionCompleted
IsResolved = true
```

This explicit verification requirement prevents the system from reporting success only because it generated reasonable instructions.

---

# Key Contributions

ContextLens demonstrates:

- mobile AR-based troubleshooting
- physical-device evidence collection
- explicit troubleshooting state
- shared eligibility rules
- three comparable controller policies
- adaptive next-check selection
- deterministic fixed-order selection
- an equally informed AI baseline
- retrieval-oriented troubleshooting knowledge
- corrective-action tracking
- evidence invalidation
- protection against stale AI responses
- experiment logging
- live Action View
- explicit final-goal verification

---

# Why the Controller Matters

The main research contribution is not simply generating AR instructions.

The important question is:

> Given the current evidence and troubleshooting state, which valid check or corrective action should happen next?

The controller provides an explicit place to answer this question.

This separates:

```text
WHAT the system knows
```

from:

```text
HOW the next troubleshooting step is selected
```

As a result, different policies can be compared using the same troubleshooting information.

---

# Current Limitations

The current prototype has several limitations.

## Limited Device Coverage

Only selected consumer-device scenarios have detailed troubleshooting mappings.

Supporting a completely new device requires appropriate troubleshooting knowledge, checks, actions, and evidence mappings.

## Internet Dependency

Cloud-assisted AI and retrieval operations require network connectivity.

The troubleshooting state can remain local, but the current prototype does not provide a completely offline AI workflow.

## Retrieval Coverage

The retrieval architecture is implemented, but the controlled Home Theater experiment deliberately uses curated knowledge so that controller conditions can be compared fairly.

## Hidden Faults

The camera cannot safely determine internal or non-visible hardware faults.

The system therefore depends on user observations or other diagnostic evidence for hidden conditions.

## Security and Privacy

The prototype was developed for research rather than production deployment.

A production system would require additional authentication, encryption, access control, storage controls, and privacy protections.

## Evaluation Scale

The final development validation demonstrates the controller behavior and end-to-end architecture, but a larger repeated user study would be required for statistically supported claims that one policy is superior to another.

---

# Future Work

Future development can include:

- broader device support
- larger troubleshooting knowledge bases
- stronger retrieval
- voice-based evidence input
- offline knowledge caching
- uncertainty-aware adaptive scoring
- learned troubleshooting policies
- improved persistent AR anchoring
- multi-object tracking
- larger controlled experiments
- user studies comparing Conditions A, B, and C
- additional XR/headset support

---

# Technologies

| Area | Technology |
|---|---|
| Mobile application | Unity |
| Programming language | C# |
| AR framework | AR Foundation |
| iOS AR | ARKit |
| iOS build | Xcode |
| Backend | Node.js / Express |
| Backend language | JavaScript |
| AI | Vision-capable generative AI |
| Communication | HTTP / JSON |
| Knowledge | Curated catalog + retrieval path |
| Experiment data | CSV logging |
| Version control | Git / GitHub |

---

# Repository Notes

Before committing or sharing the project, do not include private files such as:

```text
.env
API keys
private credentials
temporary tunnel credentials
Unity generated cache folders
node_modules
```

Use `.gitignore` to keep generated and private files out of the repository.

---

# Project Status

The final prototype currently demonstrates:

```text
✓ Unity mobile AR frontend
✓ iPhone deployment
✓ device scanning
✓ backend communication
✓ generative AI integration
✓ troubleshooting session state
✓ Home Theater knowledge catalogue
✓ knowledge retrieval path
✓ Condition A AI baseline
✓ Condition B fixed-order selector
✓ Condition C adaptive selector
✓ corrective-action state updates
✓ experiment logging
✓ final verification
✓ Condition C end-to-end VerifiedSuccess
✓ CSV experiment export
```

Final development verification also confirmed:

```text
Condition A:
Live AI-baseline request returned and accepted a valid eligible step.

Condition B:
Fixed-order controller followed the predefined Home Theater ordering.

Condition C:
Adaptive controller completed the combined picture-and-audio troubleshooting scenario and reached VerifiedSuccess.
```

---

# Authors

**Bhuvitha Tummala**  
Department of Computer Science  
George Mason University

**Joshitha Keetha**  
Department of Computer Science  
George Mason University

---

# Academic Project

ContextLens was developed as a research prototype for coursework in mobile immersive computing.

The project is intended to explore evidence-guided AR troubleshooting, controller-policy design, and interaction between physical-device evidence and AI-assisted reasoning. It is not intended to replace professional repair or diagnostic services for safety-critical systems.
