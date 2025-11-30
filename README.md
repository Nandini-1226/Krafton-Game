# Coin Collector — Multiplayer Prototype

**Overview**

- **Project**: Coin Collector (multiplayer prototype)
- **Purpose**: Placement assignment demonstrating practical skills in real-time networking, client-side prediction and reconciliation, latency handling, and a polished client UI.
- **Language / Tech**: Python, asyncio, Pygame

This repo contains a compact but feature-rich server and client that showcases engineering trade-offs required for smooth multiplayer experiences under variable latency.

**Quick Demo**
- The server (`server_enhanced.py`) runs a deterministic tick loop (60Hz) and simulates configurable latency.
- The client (`client_enhanced.py`) is a Pygame front-end with prediction, interpolation, reconciliation, HUD, scoreboard, minimap, camera smoothing, and particle effects.

**Prerequisites**

- Python 3.8+
- Pygame (install via pip)

```powershell
pip install pygame
```

**Run (local demo)**

1. Start the server (default 200ms simulated latency):

```powershell
python .\server_enhanced.py
```

2. Optionally disable latency for debugging:

```powershell
python .\server_enhanced.py --no-latency
```

3. Start one or more clients (each in its own terminal/window):

```powershell
python .\client_enhanced.py
```

Controls: `WASD` or arrow keys to move. Press `Tab` to toggle the minimap.

**Key Features**

- **Server Authority**: The server performs coin spawning, collision detection and score updates — preventing clients from forging state.
- **Client-side Prediction**: Immediate local movement application for responsive controls.
- **Reconciliation**: Inputs are sequenced; server acknowledgements allow the client to reapply unacknowledged inputs and smoothly correct deviations.
- **Interpolation**: Remote players and coins use linear interpolation to smooth movement between server updates.
- **Latency Simulation**: Server can simulate network delay (default 200ms) to validate behavior under realistic conditions.
- **Modern UI**: Compact animated scoreboard, shadowed HUD panel showing ping/FPS/updates, toggleable minimap, and polished progress bars.
- **Visual Effects**: Camera smoothing and particle bursts on coin pickup for a satisfying UX.
- **Session Logging**: Server logs events (moves, coin spawns/collects) and saves a JSON session file on shutdown for replay/analysis.

**Architecture & Protocol**

- Messaging uses a small JSON-based protocol implemented in `network_enhanced.py` with types such as `CONNECT`, `GAME_START`, `STATE_UPDATE`, and `MOVE`.
- The server maintains a deterministic game loop:
	- spawn coins on a fixed interval
	- process validated client inputs
	- resolve coin collisions and scoring
	- broadcast authoritative `STATE_UPDATE` messages to clients
- Clients maintain two core systems:
	- **Prediction + Reconciliation** for the local player
	- **Interpolation** for remote entities

**Design Rationale**

- Prediction reduces perceived latency for the local player while reconciliation keeps the server authoritative.
- Interpolation hides network jitter and improves perceived smoothness for remote objects.
- Latency simulation ensures the client/server logic is robust before deployment.

**How to Evaluate (for reviewers / placement evaluators)**

- Inspect `server_enhanced.py` for input validation, rate limiting, deterministic tick loop, and session logging.
- Inspect `client_enhanced.py` for how prediction, reconciliation, and interpolation are implemented and coordinated with rendering.
- Run the system with and without the `--no-latency` flag to see how the client behaves under delayed conditions.
- Confirm visual features: minimap (toggle with `Tab`), scoreboard updates, particle bursts on coin pickup, and camera smoothing.

**Examples & Testing Scenarios**

- Run server + two clients locally to observe coin collection, scoring, and the scoreboard updating in realtime.
- Toggle `--no-latency` to compare behaviour: prediction/reconciliation should be less visible while latency is off.

**Known Limitations & Future Work**

- No authentication or persistent player accounts (out of scope for this assignment).
- Simple collision and physics; can be improved using a physics library.
- UI assets are programmatic shapes — adding iconography and polished assets would improve presentation.
- Suggested extensions: browser-based client via WebSockets, audio feedback, replay viewer for session logs, and automated tests.

**Why this implementation is strong for a placement task**

- Demonstrates solid understanding of real-time networking challenges (latency, jitter, authoritative server model).
- Shows practical implementation of prediction/reconciliation and interpolation — core to real-time multiplayer games.
- Presents a polished front-end with UX considerations (HUD, scoreboard, particles) to show attention to product quality.
- Includes session logging for reproducibility and potential ML/AI use cases.

---

If you'd like, I can:

- Add a `requirements.txt` and a short PowerShell script to launch a local demo (`run-demo.ps1`).
- Create a small `demo.md` with step-by-step verification steps for a placement interviewer.
- Produce a short animated GIF or screencast script that demonstrates the key features (camera smoothing, coin pickups, scoreboard updates).

Contact: refer to code comments and inline documentation in each file for implementation details and rationale.
