# SimVLA Professional Operator Dashboard

A separate React + TypeScript operator interface for the existing Phase 1–10 Python/PyBullet project. The dashboard does not edit or replace the existing phase implementations.

## Architecture
- Frontend: React 18, TypeScript, Vite, Lucide icons.
- Local API: FastAPI + Uvicorn.
- Simulation: existing Phase 8 planner, Phase 9 executor, Phase 7 scene verifier, Phase 4 vision-guided controller and PyBullet environment.
- Camera: the backend captures the existing PyBullet synthetic RGB camera and streams JPEG frames to the browser.
- Reports: execution report is saved to `reports/dashboard_phase9_latest.json` in the Phase 10 project root.

## Windows setup
Open two VS Code terminals from the `SimVLA_Phase_10` root.

Terminal 1 — backend:
```powershell
python -m pip install -r dashboard/backend/requirements.txt
python -m uvicorn dashboard.backend.app:app --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend:
```powershell
cd dashboard/frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173`.

## First run
The browser UI starts in standby. Use the prefilled two-step command or type a supported instruction and press **Run simulation**. The backend uses PyBullet DIRECT mode and serves a synthetic RGB camera snapshot to the browser after the motion sequence completes. It does not launch the separate PyBullet ExampleBrowser window.

## Controls
- Run simulation: starts a validated Phase 9 task in the local Python service.
- Reset: resets the simulation scene after the current run has finished.
- Camera refresh: requests a fresh camera frame.
- Execution details: displays the current JSON execution state.

## Safety and limitations
- This is a local simulation dashboard, not hardware control.
- Start/reset actions are disabled while a task is running.
- The API binds to localhost only; do not expose it publicly.
- The camera endpoint provides a post-run overview snapshot using a dedicated wide-angle, Z-up dashboard camera. The calibrated Phase 4 perception camera is not modified, preserving its vision coordinate transforms. This is a snapshot, not a live high-frame-rate video stream. This avoids concurrent access to the PyBullet client while manipulation is executing.
- Metrics are based on simulated scene state and must not be represented as real-world robot performance.
- If the API reports that the camera is unavailable, check the backend terminal before retrying.
