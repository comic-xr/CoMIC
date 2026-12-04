# Immersive Interface for Firefighter Teleoperation

## Overview

This research paper compares two VR user interfaces by assessing the effect of information load on cognitive load using an example of firefighters. The two interfaces have been designed using Unity for the Meta Quest 2 headset.

## User Interfaces

- **Simple UI:** Shows the temperature, airflow, battery status, connection status, and the messages from the radio.
- **Detailed UI:** Consists of all Simple UI elements along with the amount of smoke, visibility, hazards, task completion, and navigation guidance.

NASA-TLX is used to measure and compare cognitive load between the two interfaces.

## How to Run

1. Clone or download this repository
2. Open Unity Hub and select Add project from disk
3. Select the `immersive_teleoperation/Immersive_Firefighter_Teleoperation` directory
4. Open the project in Unity as stated in `ProjectSettings/ProjectVersion.txt`
5. Wait for Unity to import all assets and install the required packages
6. Open the Simple UI or Detailed UI scene from the Assets folder
7. Connect the Meta Quest 2 device and launch the application with the right XR settings

## Project Structure

- `Assets/` – Scenes, scripts, UI elements, and environment assets.
- `Packages/` - Unity packages.
- `ProjectSettings/` – Unity settings.

## Contributor

Maya Elgodamy

## Acknowledgments

This project is an extension to the current virtual reality world for firefighters created by Sid and Srijan.
