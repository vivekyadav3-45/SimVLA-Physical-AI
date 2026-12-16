# SimVLA — Simulation-Based Physical AI & Robotics

\<p align="center">   \<strong>Building intelligent robotic manipulation through simulation, computer vision, and autonomous control.\</strong> \</p>

\<p align="center">   \<img src="[https://img.shields.io/badge/Python-3.11-blue?logo=python](https://img.shields.io/badge/Python-3.11-blue?logo=python)" alt="Python"/>   \<img src="[https://img.shields.io/badge/PyBullet-3D%20Simulation-orange](https://img.shields.io/badge/PyBullet-3D%20Simulation-orange)" alt="PyBullet"/>   \<img src="[https://img.shields.io/badge/OpenCV-Computer%20Vision-green?logo=opencv](https://img.shields.io/badge/OpenCV-Computer%20Vision-green?logo=opencv)" alt="OpenCV"/>   \<img src="[https://img.shields.io/badge/Status-Phase%204%20Development-yellow](https://img.shields.io/badge/Status-Phase%204%20Development-yellow)" alt="Project Status"/> \</p>

## Overview

**SimVLA** is a software-only Physical AI and robotics project designed to explore how intelligent robotic systems can perceive their environment, understand object locations, and perform manipulation tasks inside a physics-based simulation.

The project uses PyBullet to simulate a robotic environment featuring a Franka Panda robotic arm, objects, containers, camera-based perception, and pick-and-place operations.

The long-term objective is to develop a vision-language-action-inspired pipeline that connects visual perception, task interpretation, motion planning, and autonomous robotic execution.

## Project Objectives

- Build a realistic robotic simulation environment.
- Control a Franka Panda robotic arm using joint-level commands.
- Implement gripper control and object manipulation.
- Detect colored objects using simulated camera data.
- Convert visual detections into 3D coordinates.
- Develop autonomous pick-and-place capabilities.
- Progress toward natural-language-driven robotic actions.

## Technology Stack

| Technology   | Purpose                              |
| ------------ | ------------------------------------ |
| Python 3.11  | Core development                     |
| PyBullet     | Physics simulation                   |
| NumPy        | Numerical computation                |
| OpenCV       | Image processing and computer vision |
| pytest       | Automated testing                    |
| Franka Panda | Simulated robotic manipulator        |
| Git & GitHub | Version control                      |

## Development Progress

### Phase 1 — Simulation Environment

**Status: Completed**

- Created the PyBullet simulation environment.
- Added objects and containers.
- Configured the simulation camera.
- Captured and saved simulation images.
- Established the initial project structure.
- Validated the environment with automated tests.

### Phase 2 — Robotic Arm Control

**Status: Completed**

- Integrated the Franka Panda robotic arm.
- Implemented joint-level control.
- Added joint-limit validation.
- Implemented gripper open and close operations.
- Added robot status and control functionality.
- Validated the implementation through automated tests.

### Phase 3 — Robotic Manipulation

**Status: Completed**

- Implemented pick-and-place control.
- Developed object grasping and release operations.
- Added manipulation control logic.
- Executed a simulated task in which the robot picks up a colored object and places it into a container.
- Validated manipulation functionality through automated tests.

### Phase 4 — Vision-Guided Autonomous Manipulation

**Status: In Progress**

Implemented:

- Simulated RGB camera capture.
- Depth and segmentation data processing.
- Color-based object detection.
- Detection of red, blue, green, and yellow objects.
- Object identification using segmentation body IDs.
- Conversion of visual detections into 3D coordinates.
- Integration between perception and manipulation controllers.
- Automated test coverage for the implemented functionality.

**Remaining work:**

- Resolve joint-motion timeout during actual GUI execution.
- Verify reliable camera-guided object grasping.
- Improve motion execution and collision handling.
- Verify object placement inside the target container.
- Run complete end-to-end autonomous demonstrations.

**Testing note:** The current Phase 4 test suite has reported 41 passing tests. However, successful end-to-end GUI execution is not yet confirmed.

## Current Project Status

| Component                     | Progress    |
| ----------------------------- | ----------- |
| Simulation environment        | Completed   |
| Robotic arm integration       | Completed   |
| Joint and gripper control     | Completed   |
| Pick-and-place manipulation   | Completed   |
| Camera-based perception       | Implemented |
| Color object detection        | Implemented |
| Vision-to-action integration  | In progress |
| Reliable autonomous execution | Pending     |
| Language-based task planning  | Planned     |

## Roadmap

### Phase 5 — Motion Planning and Reliability

- Improve inverse kinematics.
- Implement safer trajectory planning.
- Improve obstacle and collision avoidance.
- Add reliable grasp verification.
- Improve manipulation success rates.

### Phase 6 — Vision-Language Integration

- Introduce natural-language task commands.
- Interpret instructions such as "pick up the red cube and place it in the blue container."
- Convert language instructions into structured robotic tasks.
- Connect task planning with perception and manipulation.

### Phase 7 — Autonomous Task Execution

- Execute multi-step manipulation tasks.
- Support multiple objects and target containers.
- Add task success verification.
- Improve recovery from failed actions.

### Phase 8 — Evaluation and Demonstration

- Measure task completion rates.
- Evaluate grasping and placement accuracy.
- Record simulation demonstrations.
- Prepare technical documentation and project demonstrations.

## Project Architecture

```text
SimVLA/
│
├── simvla/
│   ├── robot/
│   │   └── arm.py
│   │
│   ├── manipulation/
│   │   └── controller.py
│   │
│   └── perception/
│       ├── vision.py
│       └── autonomous.py
│
├── scripts/
│   ├── run_phase2.py
│   ├── run_phase3.py
│   └── run_phase4.py
│
├── tests/
│
├── requirements.txt
├── README.md
└── .gitignore
```

*Note: This is a high-level representation of the main project modules; the exact directory structure may evolve.*

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/vivekyadav3-45/SimVLA-Physical-AI.git
cd SimVLA-Physical-AI
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate on Windows:

```powershell
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the simulation

```bash
python scripts/run_phase4.py --gui
```

### 5. Run automated tests

```bash
python -m pytest -v
```

*The commands above assume the repository contains the corresponding Phase 4 files and dependencies.*

## Why This Project?

SimVLA is an exploration of Physical AI: connecting software intelligence to robotic systems that interact with a simulated physical world.

Rather than focusing only on conventional machine learning models, this project explores the complete robotics pipeline:

**Perception → Understanding → Planning → Action → Verification**

The goal is to gradually develop a modular and extensible simulation framework for intelligent robotic manipulation.

## Future Vision

The long-term vision is to evolve SimVLA into a more capable simulation-based robotic intelligence platform where users can provide instructions in natural language and observe a robot interpreting, planning, and executing those instructions autonomously.

---

**Author:** Vivek Yadav
**GitHub:** [https://github.com/vivekyadav3-45](https://github.com/vivekyadav3-45)
**Repository:** [https://github.com/vivekyadav3-45/SimVLA-Physical-AI](https://github.com/vivekyadav3-45/SimVLA-Physical-AI)

*Built as a continuous learning and engineering project in Physical AI, robotics, computer vision, and autonomous systems.*
