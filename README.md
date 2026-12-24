
# SimVLA — Physical AI & Autonomous Robotics

### Natural Language · Multi-Robot Intelligence · Autonomous Manipulation · Machine Learning

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyBullet](https://img.shields.io/badge/Simulation-PyBullet-orange)](https://pybullet.org/)
[![Robot](https://img.shields.io/badge/Robot-Franka%20Panda-green)](https://www.franka.de/)
![Physical AI](https://img.shields.io/badge/Domain-Physical%20AI-blueviolet)
![Development](https://img.shields.io/badge/Development-300%20Phases-success)
![Version](https://img.shields.io/badge/Research%20Version-32.0-blue)
![Status](https://img.shields.io/badge/Status-Active%20Development-brightgreen)

---

## Overview

SimVLA is a simulation-based Physical AI and robotics research project designed to explore how intelligent robotic systems can interpret human instructions, perceive their environment, plan actions, coordinate multiple robots, execute manipulation tasks, recover from failures, and independently verify execution outcomes.

Originally developed as a single-arm pick-and-place simulator, SimVLA has evolved through 300 development phases into a modular multi-robot research platform incorporating natural-language control, autonomous planning, computer vision, machine learning, industrial automation, and robotic collaboration.

The project uses simulated Franka Panda robotic arms within a PyBullet physics environment.

### Core Research Objective

Bridge the gap between human intent, machine intelligence, and autonomous robotic action.

---

## Project Highlights

- 300 progressive development phases
- Natural-language-driven robotic manipulation
- Trained language-model integration
- Multi-robot collaboration and coordination
- Autonomous task planning and execution
- RGB-D perception and object localization
- Intelligent grasp selection
- Collision-aware motion planning
- Dynamic task allocation and workload balancing
- Industrial inspection and quality-control workflows
- Failure detection, recovery and replanning
- Independent scene-state verification
- Machine learning-based routing experiments
- Reinforcement learning research experiments
- Automated dataset generation
- Native robotics control dashboard
- Automated testing and benchmarking

---

## What SimVLA Can Do

| Capability | Description |
|---|---|
| Language Understanding | Converts supported natural-language instructions into structured robotic tasks |
| Object Perception | Identifies and localizes simulated objects |
| Pick and Place | Manipulates objects and transfers them between destinations |
| Multi-Object Execution | Executes sequential manipulation instructions |
| Multi-Robot Coordination | Coordinates multiple robotic arms within shared environments |
| Intelligent Scheduling | Allocates tasks according to availability and scheduling policies |
| Industrial Sorting | Classifies and routes simulated industrial components |
| Quality Inspection | Performs simulated inspection and accept/reject workflows |
| Collision Awareness | Evaluates motion constraints and environmental obstacles |
| Failure Recovery | Attempts recovery from supported manipulation failures |
| Scene Verification | Independently checks resulting simulated object states |
| Dataset Generation | Collects demonstrations and execution data for learning experiments |
| Learned Routing | Uses trained classification policies for supported routing decisions |
| Benchmarking | Evaluates execution performance, reliability and scheduling policies |

---

## System Architecture

```mermaid
flowchart TD
    A[Human Natural Language Instruction]
    B[Language Model / Command Parser]
    C[Structured Task Generation]
    D[Instruction Validation and Safety Constraints]
    E[Scene Perception and World State]
    F[Autonomous Task Planner]
    G[Multi-Robot Task Allocation]
    H[Motion and Grasp Planning]
    I[Robot A]
    J[Robot B]
    K[PyBullet Physics Environment]
    L[Independent Scene Verification]
    M{Task Verified?}
    N[Execution Complete]
    O[Failure Recovery and Replanning]
    P[Telemetry and Dataset Collection]
    Q[Learning and Policy Evaluation]
    R[Robotics Dashboard]

    A --> B --> C --> D
    D --> F
    E --> F
    F --> G --> H
    H --> I
    H --> J
    I --> K
    J --> K
    K --> L --> M
    M -->|Yes| N
    M -->|No| O
    O --> F
    N --> P
    O --> P
    P --> Q
    Q -. Evaluated Policies .-> G
    P --> R
```

---

## Development Evolution — Phases 1–300

| Phases | Engineering Focus |
|---|---|
| 01–10 | Robotics foundations, perception, language parsing and independent verification |
| 11–20 | Manipulation reliability, planning and system integration |
| 21–30 | Advanced execution, perception and multi-object workflows |
| 31–40 | Motion execution and manipulation optimization |
| 41–50 | Native robotics interface and visualization development |
| 51–60 | Industrial workflows, execution monitoring and multi-robot operations |
| 61–70 | Multi-robot planning, learned dispatch and grasp reliability |
| 71–80 | Scenario-based evaluation and obstacle-aware workflows |
| 81–90 | Collaborative manipulation, shared workspaces and task scheduling |
| 91–150 | Factory environments, continuous feeds, inspection and learning experiments |
| 151–200 | Extended robotics research and system integration |
| 201–300 | Language-model integration, learning policies, dataset generation and benchmarking |

The phase numbers represent progressive engineering objectives and grouped research milestones, rather than 300 independently certified production features.

---

## 1. Natural-Language Robot Control

SimVLA supports human instructions that are converted into structured robotic tasks.

Example instructions:

```text
Move the red cube to the blue container.

Pick up the green cube and place it in the red container.

Move the yellow object first, then move the blue object.
```

The language-control pipeline includes:

- Instruction interpretation
- Structured task generation
- Object and destination grounding
- Command validation
- Dependency-aware planning
- Execution monitoring
- Unsupported-command rejection

A trained language-model component has also been integrated and evaluated for supported instruction-following workflows.

The language model does not directly control joint movements. Validated instructions are passed to the robotic execution controller.

---

## 2. Multi-Robot Intelligence

SimVLA extends beyond single-arm manipulation by supporting coordinated robotic workflows.

### Multi-Robot Capabilities

- Parallel task execution
- Shared workspace coordination
- Robot availability tracking
- Task reservation
- Dynamic task assignment
- Workload distribution
- Shared object feeds
- Buffered handover experiments
- Multi-station inspection
- Independent task verification

Example workflow:

```text
Robot A → Inspect component → Classify → Route

Robot B → Inspect component → Classify → Route

Scheduler → Allocate available tasks

Verifier → Confirm resulting object states
```

The system explores both deterministic and learned task-dispatch policies.

---

## 3. Industrial Automation and Quality Inspection

SimVLA includes simulated industrial environments for exploring factory automation and robotic inspection.

Supported research workflows include:

- Component sorting
- Automated inspection
- Quality classification
- Accept/reject routing
- Parallel inspection stations
- Continuous component feeds
- Unavailable-station handling
- Shared robotic workspaces
- Execution traceability
- Production telemetry

Potential application areas:

| Industry | Potential Application |
|---|---|
| Manufacturing | Automated component handling |
| Warehousing | Intelligent sorting and routing |
| Automotive | Component inspection |
| Electronics | Small-part manipulation |
| Logistics | Robotic object classification |
| Research | Physical AI experimentation |

These are potential application areas, not claims of commercial deployment.

---

## 4. Vision and Environmental Perception

The perception system uses simulated camera observations to support robotic decision-making.

### Perception Components

- RGB camera observations
- Depth information
- Segmentation masks
- Object localization
- Camera-coordinate transformations
- Object position estimation
- Scene-state tracking
- Masked RGB classification experiments
- RGB-D data transfer

Perception information is used by planning and manipulation components to support task execution.

---

## 5. Autonomous Planning and Manipulation

The robotic execution pipeline includes:

- Task decomposition
- Dependency validation
- Scene preflight checks
- Grasp selection
- Inverse kinematics
- Collision-aware planning
- Robot arm control
- Gripper control
- Pick-and-place execution
- Post-action validation

The system separates task planning from low-level robot control to maintain a modular architecture.

---

## 6. Failure Detection and Recovery

Robotic execution is monitored to identify supported failure conditions.

Examples include:

- Unsuccessful grasp attempts
- Object placement failures
- Gripper release issues
- Invalid task instructions
- Unavailable robotic stations
- Failed scene verification
- Motion execution failures

Recovery components explore:

- Grasp retries
- Task reassignment
- Recovery planning
- Execution checkpoints
- Controlled stopping
- Failure reporting

Recovery attempts are evaluated through execution results rather than automatically treating retries as successful outcomes.

---

## 7. Machine Learning and Physical AI Research

SimVLA includes experimental learning components alongside conventional robotic planning and control.

| Research Area | Implementation Focus |
|---|---|
| Language Models | Structured robotic instruction generation |
| Supervised Learning | Object classification and routing |
| Imitation Learning | Learning from collected expert demonstrations |
| Reinforcement Learning | Experimental policy learning in simplified environments |
| Learned Scheduling | Data-driven task allocation experiments |
| Dataset Generation | Demonstration and execution data collection |
| Generalization | Evaluation across supported scenarios and held-out data |
| Policy Evaluation | Comparison against deterministic baselines |

The learning architecture explores how trained models can improve selected robotic decisions while retaining validated execution controllers.

Experimental learning modules are not presented as production-ready or universally generalizable policies.

---

## 8. Independent Scene Verification

A key design principle of SimVLA is the separation of action execution from outcome verification.

```mermaid
flowchart LR
    A[Robot Executes Action] --> B[Read Scene State]
    B --> C[Compare Expected and Actual State]
    C --> D{Verified?}
    D -->|Yes| E[Task Complete]
    D -->|No| F[Recovery or Failure Report]
```

Verification checks whether the intended task outcome occurred in the simulated environment.

This helps distinguish between:

- A controller reporting successful execution
- An object actually reaching its intended destination

Verification currently relies on simulated environment state rather than independent real-world sensors.

---

## 9. Robotics Control Dashboard

SimVLA includes a native desktop interface for monitoring and controlling robotic workflows.

Dashboard capabilities developed across the project include:

- Interactive 3D simulation
- Natural-language command input
- Robot status monitoring
- Scenario selection
- Task execution progress
- Multi-robot activity monitoring
- Task scheduling controls
- Inspection results
- Verification status
- Execution logs
- Benchmark and telemetry reporting

The native interface provides a centralized environment for robotics experimentation and system evaluation.

---

## 10. Testing and Research Benchmarks

SimVLA uses automated tests, simulation execution logs and benchmark experiments to evaluate individual components.

### Language Model Evaluation

Previously recorded language-control evaluation:

| Evaluation Metric | Recorded Result |
|---|---:|
| Exact instruction match | 5/8 (62.5%) |
| Valid JSON generation | 8/8 |
| Invalid-command rejection | 5/5 |
| Incorrect predictions blocked by validation | 3/3 |

These results are from a limited evaluation set and do not establish general-purpose language understanding.

### Simulation Demonstrations

Recorded demonstrations include:

- Four-component sorting workflows
- Six-component sorting workflows
- Multi-robot inspection
- Accept/reject component routing
- Independent task verification
- Invalid oversized-command rejection

### Scheduler Evaluation

An abstract scheduling experiment evaluated 2,000 episodes.

| Scheduling Policy | Mean Peak Queue |
|---|---:|
| Experimental learned scheduler | 3.88 |
| Least-loaded baseline | 3.81 |

The learned scheduler did not outperform the baseline on this metric.

Negative results are retained to support transparent research and future improvements.

### Automated Testing

The Phase 201–300 research update reported 18 passing offline tests.

Offline test results do not establish full physics reliability or real-world deployment readiness.

---

## Technology Stack

| Category | Technologies |
|---|---|
| Programming | Python |
| Robotics Simulation | PyBullet |
| Robotic Platform | Franka Panda |
| Computer Vision | RGB, Depth, Segmentation, OpenCV |
| Numerical Computing | NumPy |
| Data Processing | Pandas |
| Artificial Intelligence | Language-model integration |
| Machine Learning | Classification, policy learning and routing experiments |
| Robotics Control | Inverse kinematics and manipulation controllers |
| Planning | Task planning, dependency validation and scheduling |
| User Interface | Native Python desktop interface |
| Earlier Dashboard | FastAPI, React, TypeScript, Vite |
| Testing | Pytest |
| Development | VS Code, Git, GitHub |

---

## Getting Started

### Prerequisites

- Python 3.11 recommended
- Git
- Windows PowerShell
- VS Code recommended
- Compatible graphics environment for PyBullet GUI

### Clone the Repository

```bash
git clone https://github.com/vivekyadav3-45/SimVLA-Physical-AI.git

cd SimVLA-Physical-AI
```

### Create a Virtual Environment

```powershell
python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

### Install Dependencies

Install the dependencies specified by the selected project release.

```powershell
python -m pip install --upgrade pip

pip install -r requirements.txt
```

### Phase 201–300 Research Update

For an existing compatible SimVLA installation containing the Phase 201–300 update installer:

```powershell
.\.venv\Scripts\python.exe simvla_phase201_to_300.py
```

Launch the native research interface:

```powershell
.\.venv\Scripts\python.exe run_native320.py
```

The Phase 201–300 update is additive and requires the compatible earlier project installation.

Refer to the corresponding release documentation for additional dependencies, training commands and scenario configuration.

---

## Research Philosophy

SimVLA follows several core engineering principles:

- Separate language understanding from robot execution.
- Validate instructions before performing actions.
- Maintain independent outcome verification.
- Compare learned policies against deterministic baselines.
- Record failures alongside successful executions.
- Preserve modularity across robotics components.
- Evaluate simulation performance before considering hardware deployment.

---

## Current Limitations

SimVLA is an experimental simulation-based research project.

- No physical robotic hardware deployment has been validated.
- Natural-language support remains constrained by supported tasks.
- Learned policies require further training and evaluation.
- Collision-aware planning does not guarantee real-world safety.
- Simulated perception does not fully represent real-world sensor noise.
- Simulation performance does not guarantee physical manipulation reliability.
- Full end-to-end learned Vision-Language-Action control remains a future research objective.

The current architecture combines language-model components, perception, planning, conventional robotic controllers and experimental learning policies.

---

## Future Research Roadmap

- ROS 2 integration
- NVIDIA Isaac Sim integration
- Sim-to-real robotic transfer
- Real-world RGB-D perception
- Advanced grasp prediction
- Larger robotic demonstration datasets
- Vision-language model integration
- End-to-end VLA policy research
- Multi-robot reinforcement learning
- Digital twin integration
- Hardware-in-the-loop testing
- Real-time adaptive motion planning
- Physical robot deployment
- Comprehensive safety and reliability evaluation

---

## Project Status

| Module | Status |
|---|---|
| Robotics Simulation | Implemented |
| Natural-Language Control | Implemented within supported grammar |
| Multi-Robot Coordination | Implemented in simulation |
| Industrial Inspection | Implemented in simulation |
| Independent Verification | Implemented |
| Failure Recovery | Implemented for supported scenarios |
| Native Dashboard | Implemented |
| Language Model Training | Experimental |
| Learned Routing | Experimental |
| Reinforcement Learning | Experimental |
| End-to-End VLA Policy | Future Research |
| Physical Robot Deployment | Future Research |

---

## Collaboration

I am interested in connecting with researchers, engineers, startups and organizations working in:

- Physical AI
- Robotics and autonomous systems
- Vision-Language-Action models
- Industrial automation
- Embodied intelligence
- Robot learning
- Multi-agent systems
- AI-driven manufacturing

Technical feedback, research discussions and collaboration opportunities are welcome.

---

## Author

### Vivek Yadav

**AI & Automation Developer | Physical AI | Robotics | Python | Machine Learning**

Developing intelligent software systems at the intersection of artificial intelligence, robotic manipulation, autonomous decision-making and industrial automation.

- GitHub: https://github.com/vivekyadav3-45
- LinkedIn: https://www.linkedin.com/in/vivek-yadav-907897241/
- Repository: https://github.com/vivekyadav3-45/SimVLA-Physical-AI

---

<div align="center">

### SimVLA — From Human Intent to Autonomous Robotic Action

**Perceive. Understand. Plan. Act. Verify. Learn.**

⭐ Star this repository if you find the project interesting.

</div>
