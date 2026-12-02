# ContextLens: An AI-Powered Augmented Reality Assistant for Contextual Object Understanding and Troubleshooting

**Authors:** Bhuvitha Tummala, Joshitha Keetha

## Project Overview

ContextLens is a mobile augmented reality troubleshooting assistant designed to help users understand and troubleshoot physical technology devices.

The system combines an iPhone AR application, live camera evidence, a Node.js/Express backend, generative AI, device-specific troubleshooting knowledge, and an evidence-guided troubleshooting controller.

Instead of only returning an AI answer, ContextLens maintains the current troubleshooting state, chooses an appropriate next check or action, guides the user through the physical task, records the result, and verifies whether the original problem has been solved.

The main troubleshooting loop is:

**Observe → Update State → Select → Act → Verify**

## Main Components

### 1. Unity / iPhone AR Frontend

The mobile application is developed in Unity using AR Foundation and ARKit.

The frontend is responsible for:

- Live camera and AR interaction
- Device scanning
- Problem entry
- Evidence capture
- Troubleshooting UI
- Guided Action View
- Displaying the current troubleshooting step
- Recording user actions and observations
- Final goal verification

### 2. Node.js / Express Backend

The backend receives images and troubleshooting context from the mobile application.

It is responsible for:

- Receiving uploaded camera evidence
- Communicating with the vision-enabled generative AI service
- Returning structured evidence to Unity
- Supporting AI-based troubleshooting decisions
- Providing backend health and analysis endpoints

During development, a Cloudflare Tunnel was used so the iPhone could communicate with the locally running backend.

### 3. Troubleshooting Controller

The controller maintains the current troubleshooting state.

It tracks information such as:

- Selected device
- User problem and goal
- Current observations
- Completed checks
- Corrective actions
- Remaining unresolved conditions
- Verification status

The controller determines which troubleshooting checks are currently eligible and prevents invalid or outdated information from incorrectly changing the session.

### 4. Controller Policies

ContextLens supports three troubleshooting policies.

**AI Baseline**

Generative AI selects one step from the currently eligible troubleshooting steps.

**Fixed Order**

The system selects the earliest eligible step from a predefined troubleshooting sequence.

**Adaptive**

The controller compares eligible checks using diagnostic usefulness and estimated user effort and selects the highest-priority next step.

These policies use the same troubleshooting state and knowledge so their selection behavior can be compared fairly.

### 5. Knowledge Routing

ContextLens separates troubleshooting knowledge from the policy that selects the next step.

The current implementation includes device-specific troubleshooting knowledge used for controlled evaluation, including the Home Theater benchmark and Epson troubleshooting support.

The knowledge router provides the appropriate supported checks and actions to the controller for the active device/session.

### 6. Experiment Logging and Verification

ContextLens records troubleshooting events so different controller policies can be evaluated.

Logged information includes:

- Selected troubleshooting steps
- Observations
- Corrective actions
- Controller decisions
- Verification events
- Final session state

The system does not consider a performed action to automatically mean that the problem is solved. Final goal verification is required before the session is marked successful.

## Current Controlled Benchmark

The primary controlled evaluation uses a Home Theater troubleshooting scenario.

Example problem:

**The picture is too small and surround sound is not working.**

The benchmark includes checks and corrective actions for conditions such as:

- Picture sizing
- Audio source format
- Listening mode
- Speaker path/configuration

The Home Theater scenario is used as a controlled benchmark for validating the overall ContextLens architecture and comparing the AI Baseline, Fixed Order, and Adaptive controller policies.

## Project Structure

The project is divided into two major development areas:

### Mobile Application

Unity / C# implementation including:

- Device scanning
- AR interaction
- Troubleshooting state management
- Controller policies
- Knowledge routing
- Camera evidence handling
- Action View
- Verification
- Experiment logging

### Backend

Node.js / Express implementation including:

- Image upload handling
- Generative AI communication
- Structured evidence responses
- AI baseline support
- Backend API endpoints

## How to Run

### Requirements

- Unity Hub
- Compatible Unity version used by the project
- AR Foundation
- ARKit XR Plugin
- Xcode
- iPhone
- Node.js
- npm
- Internet connection for cloud-based AI analysis

### Run the Backend

1. Open the backend project folder.
2. Open a terminal in that folder.
3. Install the required Node.js packages:

```bash
npm install
```

4. Configure the required API/environment variables locally.

**Do not commit API keys or secret values to GitHub.**

5. Start the backend:

```bash
node server.js
```

6. Confirm that the backend health endpoint is available.

If testing from an iPhone outside direct local-network access, expose the backend through a secure HTTPS tunnel such as Cloudflare Tunnel.

### Run the Unity Application

1. Open Unity Hub.
2. Open the ContextLens mobile application project.
3. Allow Unity to import the required packages.
4. Open the main ContextLens scene.
5. Configure the backend URL used by the application.
6. Connect an iPhone to the Mac.
7. Build the Unity project for iOS.
8. Open the generated Xcode project.
9. Select the development team/signing configuration.
10. Build and run the application on the iPhone.
11. Allow camera permissions when prompted.

## Basic Application Flow

1. Launch ContextLens on the iPhone.
2. Scan a physical technology device.
3. Confirm the detected device.
4. Enter the troubleshooting problem.
5. Capture requested camera evidence or provide user input.
6. The troubleshooting controller updates the current state.
7. The controller selects the next eligible check or corrective action.
8. ContextLens presents the step through the troubleshooting interface and Action View.
9. Perform the requested physical action.
10. Record the result.
11. Continue until all supported unresolved conditions are cleared.
12. Perform final goal verification.
13. The session completes when the original troubleshooting goal is verified.

## Team Contributions

### Joshitha Keetha

Primary contribution to the Unity/iPhone side of ContextLens, including mobile AR interaction, device scanning, troubleshooting state and controller integration, UI, camera evidence handling, controller policies, guided Action View, final verification, and experiment logging.

### Bhuvitha Tummala

Primary contribution to the backend side of ContextLens, including the Node.js/Express service, AI integration, image/evidence processing, communication between the backend and Unity application, and supporting backend troubleshooting services.

Both team members collaborated on system integration, experimentation, testing, project design, documentation, and presentation.

## Notes

- API keys, tokens, credentials, and `.env` files were not committed.
- Generated Unity folders such as `Library`, `Temp`, `Logs`, and build output are not  committed.
- The current implementation is a research prototype.
- The Home Theater implementation is the primary controlled benchmark; broader device support is an extension of the same controller architecture.
