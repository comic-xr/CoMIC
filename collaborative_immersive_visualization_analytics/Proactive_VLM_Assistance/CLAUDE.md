## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues (OpenCIVAN/Proactive-VLM) via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-label vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one glossary (`GLOSSARY.md`) + `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Unity PlayMode tests

You run the Unity PlayMode suites yourself, the live categories included (`Live`, `Demo`): an acceptance criterion naming a PlayMode category or a demo take is yours to run and verify, on the simulated rig, with no headset. Each category's `Unity.exe -runTests` command and what it needs are in README.md, in its own section ("Demo video" for `Demo`). The usual setup for a live one: start Docker Desktop, `docker compose up --build -d` from the repo root, and set `RECORDINGS` in the shell to `.env`'s value. In a worktree, copy the main checkout's `Library/` in first to cut the import.

Your shell has no interactive window station, so a category that needs the editor's window (`Demo`) fails there with "requires an interactive window station". Run it in the User's desktop session instead: write the `RECORDINGS` line and the `Unity.exe` command into a `.cmd` in the scratchpad, run it with `schtasks /create /tn <name> /tr <cmd> /sc once /st 23:59 /it /f` then `schtasks /run /tn <name>`, wait for its `-testResults` file, and `schtasks /delete /tn <name> /f` when done. A Demo take's Cards are the model's own, so retake a failed one (about five tries) before suspecting the code.
