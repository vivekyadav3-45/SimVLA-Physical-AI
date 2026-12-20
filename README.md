# SimVLA — Physical AI & Robotics Control

**A multi-phase Vision-Language-Action (VLA) robotics project for natural-language-driven manipulation, simulation, planning, and independent task verification.**

[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![Robotics](https://img.shields.io/badge/Robotics-PyBullet-orange.svg)](https://pybullet.org/)
[![Simulation](https://img.shields.io/badge/Robot-Franka%20Panda-green.svg)](https://www.franka.de/)
[![Project](https://img.shields.io/badge/Project-30%20Phases-success.svg)]()

---

## Overview

SimVLA explores how a robot can interpret natural-language instructions, understand objects in a simulated environment, plan manipulation tasks, execute them, and independently verify the resulting scene state.

The project uses a simulated **Franka Panda robotic arm** in PyBullet and develops the system through ten progressive engineering phases.

The goal is to bridge the gap between human instructions and robotic actions through a modular software architecture.

## Project demonstration

The system supports commands such as:

```text
Move the red cube to the blue container,
then move the green cube to the red container.
```

The workflow includes:

1. Interpret the natural-language instruction.
2. Identify the requested objects and destinations.
3. Validate the task before execution.
4. Generate an ordered manipulation plan.
5. Execute pick-and-place operations.
6. Verify the resulting object positions independently.
7. Display execution status and verification results in the dashboard.

## System architecture

```mermaid
flowchart TD
    A[Human Natural Language Instruction]
    B[Language Parser]
    C[Task Planner]
    D[Dependency Validation]
    E[Scene Preflight]
    F[Robot Manipulation Controller]
    G[PyBullet Franka Panda Simulation]
    H[Independent Scene Verification]
    I[Execution Results]
    J[SimVLA Dashboard]

    A --> B --> C --> D --> E
    E --> F --> G --> H --> I --> J
```

## Development roadmap — 10 phases

| Phase | Module | Main capability |
|---|---|---|
| 01 | Simulation Environment | PyBullet environment and scene initialization |
| 02 | Robot Control | Franka Panda arm and gripper control |
| 03 | Manipulation | Pick-and-place operations |
| 04 | Vision & Perception | Camera-based object localization and manipulation |
| 05 | Language Execution | Natural-language single-task execution |
| 06 | Sequential Planning | Multi-step task parsing and execution |
| 07 | Independent Verification | Post-action scene-state verification |
| 08 | Dependency-Aware Planning | Ordered task plans and dependency validation |
| 09 | Scene-State Validation | Verification and execution reliability components |
| 10 | Integration & Evaluation | Integrated workflow and robotics dashboard |

Each phase builds on earlier capabilities while keeping the development work organized into separate phase folders.

## Key capabilities

### 1. Robotic simulation
- Franka Panda robotic arm.
- PyBullet physics simulation.
- Robot arm and gripper control.
- Simulated objects and containers.

### 2. Vision and perception
- Synthetic camera observations.
- RGB, depth and segmentation-based perception.
- Camera-coordinate transformations.
- Object localization for manipulation.

### 3. Natural-language task execution
- Natural-language manipulation instructions.
- Object and destination grounding.
- Single-task and multi-step execution.
- Sequential task handling.

### 4. Planning and validation
- Dependency-aware task planning.
- Task preflight validation.
- Ordered execution.
- Early stopping when an execution step fails.

### 5. Independent verification
- Reads simulated scene state after manipulation.
- Checks whether an object reached its intended destination.
- Reports verification results separately from controller execution.
- Supports task-level execution checkpoints.

### 6. Robotics dashboard
- Simulation viewport.
- Natural-language command input.
- Execution pipeline visualization.
- Workflow progress.
- Task-level verification results.
- System health indicators.

## Technology stack

| Area | Technologies |
|---|---|
| Programming | Python 3.11 |
| Robotics Simulation | PyBullet |
| Robot | Franka Panda |
| Vision | RGB, Depth, Segmentation |
| Planning | Python-based task and dependency planning |
| Backend | FastAPI, Uvicorn |
| Frontend | React, TypeScript, Vite |
| Testing | Pytest |
| Version Control | Git, GitHub |

## Repository structure

```text
SimVLA-Physical-AI/
│
├── docs/
├── screenshots/
├── scripts/
├── simvla/
├── tests/
│
└── SimVLA_Phase_10/
    ├── dashboard/
    │   ├── backend/
    │   └── frontend/
    ├── docs/
    ├── reports/
    ├── scripts/
    ├── simvla/
    ├── tests/
    ├── README.md
    └── PHASE10_STATUS.md
```

*The phase-specific folders contain the corresponding implementation and documentation. The structure above is a high-level overview.*

## Getting started

### Prerequisites

- Windows, Linux or macOS.
- Python 3.11.
- Git.
- Node.js and npm for the dashboard.
- VS Code (recommended).

### 1. Clone the repository

```bash
git clone https://github.com/vivekyadav3-45/SimVLA-Physical-AI.git

cd SimVLA-Physical-AI
```

### 2. Navigate to Phase 10

```bash
cd SimVLA_Phase_10
```

### 3. Create a Python environment

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the test suite

```bash
python -m pytest -v
```

### 6. Start the backend

From the Phase 10 project directory:

```bash
python -m uvicorn dashboard.backend.app:app --host 127.0.0.1 --port 8000
```

Backend health endpoint:

```text
http://127.0.0.1:8000/api/health
```

### 7. Start the frontend

Open a second terminal:

```powershell
cd dashboard/frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open the local development URL printed by Vite, normally:

```text
http://127.0.0.1:5173
```

*The dashboard and simulation must be configured to use the correct local backend and simulation services.*

## Testing and validation

The project uses Pytest for automated testing across its development phases.

Previously reported phase test results:

| Phase | Reported tests passed |
|---|---:|
| 05 | 52 |
| 06 | 59 |
| 07 | 65 |
| 08 | 4 new Phase 8 planner tests in the build environment |

These are phase-specific reported results, not a claim that all tests were run together against the final integrated repository.

The simulation also includes controller-level execution results and independent simulated scene-state verification.

## Engineering considerations and limitations

- The robot operates in a simulated PyBullet environment, not a physical robot.
- Scene verification reads simulated environment state; it is not independent physical sensor verification.
- Natural-language understanding is limited by the supported task grammar.
- Dependency-aware planning does not imply unrestricted general-purpose reasoning.
- Simulation success does not guarantee real-world manipulation success.
- Hardware deployment would require additional calibration, safety systems, perception validation and real-robot testing.

## Future improvements

- More flexible language understanding.
- Dynamic obstacle detection and avoidance.
- Improved motion planning.
- Recovery and replanning after failed actions.
- Real-time perception and feedback.
- Physical robot integration.
- More comprehensive benchmarking and evaluation.

## Author

**Vivek Yadav**

GitHub: [vivekyadav3-45](https://github.com/vivekyadav3-45)

Project: [SimVLA — Physical AI](https://github.com/vivekyadav3-45/SimVLA-Physical-AI)

---

**SimVLA — Connecting Human Instructions with Robotic Actions.**
