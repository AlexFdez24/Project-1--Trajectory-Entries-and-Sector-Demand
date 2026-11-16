# Project 1 — Trajectory, Entries and Sector Demand

## Overview

Trajectory, Entries and Sector Demand is an academic project for analyzing air traffic within a configurable airspace. It combines sector geometry, airspace configurations, opening schedules, flight trajectories and sector capacities to determine when aircraft enter and leave operational sectors and how demand compares with available capacity.

The application provides an interactive **2D/3D desktop interface** for inspecting sectors, exploring traffic over time, identifying overloaded periods and exporting reproducible results to CSV.

### Main features

- **2D airspace map:** display operational sectors, inspect their information, select flight levels, zoom, pan and fit the view to the sector area.
- **Interactive 3D visualization:** explore sector volumes, rotate the view through 360° horizontally, switch between Top / Tilted / Side views, and adjust visualization settings.
- **3D vertical sections:** draw a section between two points to inspect sector intersections by distance and flight level.
- **Trajectory entry detection:** calculate sector entry and exit times, durations and reentries while accounting for the active airspace configuration.
- **Sector demand monitoring:** count entries within configurable sliding time windows and compare them with time-scaled sector capacity.
- **Timeline and playback:** navigate through the selected day, animate traffic and inspect configuration changes.
- **Entry Details and Flight Inspector:** examine entries for a specific sector and inspect individual flight trajectories.
- **Hotspot Explorer:** identify time windows where sector demand exceeds available capacity.
- **CSV exports:** export detected entries and sector demand for either the selected window or a broader time range.

## Requirements

- **Python 3.14** (recommended development version).
- **OpenGL 2.1+** and compatible graphics drivers to use the 3D view. The 2D mode can still be used if 3D is unavailable.
- Internet access is **optional** for the application itself, but needed to fetch OpenStreetMap tiles that have not already been cached.

The `requirements.txt` file includes the Python packages used by the project:

| Package      | Purpose                                |
| ------------ | -------------------------------------- |
| `PySide6`    | Desktop graphical interface            |
| `Shapely`    | Sector geometry and spatial operations |
| `NumPy`      | Numerical processing                   |
| `pyqtgraph`  | Interactive 3D visualization           |
| `PyOpenGL`   | OpenGL rendering support               |
| `pytest`     | Automated tests                        |
| `pytest-cov` | Code coverage reports                  |

## Installation

**1. Download or clone the repository** and open a terminal in the project root (the folder containing `main.py` and `requirements.txt`).

**2. Create and activate a virtual environment.**

**macOS / Linux**

```bash
python3.14 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell)**

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**3. Install the dependencies.**

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**4. Launch the application** from the project root.

```bash
python main.py
```

## Getting started

### 1. Load input files

When the application starts, the **Files** tab is shown.

1. Click **Default files** to select the example files included in `data/`, or browse to your own compatible input files.
2. Click **Load data**.
3. Once processing is complete, the **Overview**, **Entry details** and **Export results** tabs become available.

The supplied dataset includes the following inputs:

| Type  | Example file                  | Role                                       |
| ----- | ----------------------------- | ------------------------------------------ |
| `ARE` | `sectors_1608.are`            | Airblock geometry                          |
| `SLS` | `sectors_1608.sls`            | Elementary sector definitions              |
| `SPC` | `Airspace_1608.spc`           | Collapsed / operational sector definitions |
| `CFG` | `Configuration_1608.cfg`      | Airspace configurations                    |
| `COS` | `OpeningScheme_1608.cos`      | Sector opening and configuration schedule  |
| `SO6` | `20160728Initial_initial.so6` | Flight trajectory segments                 |
| `CSV` | `capacity_sector_level.csv`   | Sector capacity information                |
| `TXT` | `accs.txt`                    | ACC selection / filtering                  |

### 2. Configure the analysis

In **Overview**, select the date, time, centre and flight level, and adjust the entry-detection and demand parameters.

| Parameter              | Initial value | Meaning                                                    |
| ---------------------- | ------------: | ---------------------------------------------------------- |
| Minimum time in sector |        `30 s` | Minimum qualifying sector stay                             |
| Reentry time           |        `60 s` | Interval used by the detector to handle reentries          |
| Window                 |      `60 min` | Duration of the demand counting interval                   |
| Step                   |       `5 min` | Time increment for demand sampling and timeline navigation |
| Flight level           |       `FL350` | Altitude level shown in the sector views                   |

For the example dataset, a useful analysis scenario is **28 July 2016 at 10:00**, using the parameter values above. The selected date and time can be changed in the interface.

### 3. Explore the results

**Overview**

- Inspect the operational sector map and its demand/capacity indicators.
- Click a sector to open its information card.
- Navigate the timeline manually or use **Play**.
- Open **Hotspot Explorer** to investigate periods of high demand.
- View **Configuration changes** along the timeline.

**2D / 3D**

- Switch between modes using the **2D** and **3D** controls.
- In 3D, open **Options** to configure visible flight levels, terrain, traffic, trails and sector flights.
- Choose **Top**, **Tilted** or **Side** for preset camera angles.
- Drag the 3D scene to orbit, use the mouse wheel to zoom, and right-drag to pan.
- Use **Section** to define a vertical cross-section of the airspace.

**Entry details**

- Select a sector to view its detected entries and relevant timing information.
- Double click a trajectory to open **Flight Inspector** to inspect a specific flight and its route through a sector.

### 4. Export the results

Open **Export results** to generate CSV files using the current calculation parameters.

| Export option          | Content                                                                              |
| ---------------------- | ------------------------------------------------------------------------------------ |
| **All entries CSV**    | Every detected sector entry in the loaded trajectory dataset                         |
| **Window entries CSV** | Entries whose entry time belongs to the selected window                              |
| **Daily demand CSV**   | Sector demand sampled throughout the selected day, according to the configured step  |
| **Window demand CSV**  | Sector demand for the currently selected date, time, centre, flight level and window |

Entry exports include trajectory identifier, date, sector, entry time, exit time and duration in seconds. Demand exports include sector, window bounds, entry count, capacity, usage percentage and overload status.

The CSV files use **semicolon (`;`) delimiters**.

## Calculation principles

### Sector entry detection

Trajectories are analyzed against sector geometry and the active opening/configuration schedule. The detector identifies relevant sector stays and produces entry and exit timestamps and durations, taking into account the configured minimum stay and reentry intervals.

### Demand and capacity

Demand for a sector is the number of detected entries whose **entry timestamps** belong to the selected half-open interval:

```text
[window start, window start + window duration)
```

The supplied sector capacities are hourly. For a window of `W` minutes, the application scales capacity as:

```text
Window capacity = Hourly capacity × W / 60
Usage (%)       = Entries / Window capacity × 100
```

A sector is marked **overloaded** when usage is strictly greater than 100%. If capacity is missing or zero, a meaningful usage percentage cannot be calculated.

## Project structure

```text
.
├── main.py                       # Application entry point
├── requirements.txt              # Python dependencies
├── pytest.ini                    # Test discovery and markers
├── assets/
│   └── app_icon.png              # Application icon
├── data/                         # Example inputs
├── src/
│   ├── parsers/                  # Input file readers
│   ├── models/                   # Airspace, trajectory, entry and demand data
│   ├── services/                 # Detection, demand, exports and 3D scene
│   └── gui/                      # Main window, maps and analysis widgets
├── tests/
│   ├── conftest.py               # Shared fixtures and test options
│   ├── unit/                     # Unit tests
│   ├── integration/              # Integration tests
│   ├── system/                   # System tests and regression
│   ├── acceptance/               # Requirements-based acceptance tests
│   └── gui/                      # Graphical interface tests
└── check_sector.py               # Additional sector-checking utility
```

### Processing flow

```mermaid
flowchart TD
   A[Input files] --> B[Parsers]
   B --> C[Airspace and trajectory models]
   C --> D[Trajectory entry detector]
   D --> E[Entry results]
   E --> F[Demand calculator]
   C --> F
   F --> G[Demand and capacity results]
   C --> H[2D / 3D interface]
   E --> H
   G --> H
   E --> I[Entry CSV exports]
   G --> J[Demand CSV exports]
```

## Testing and verification

The project follows the **V-model verification and validation approach**. The automated suite is organized by testing level, with additional tests for the PySide6 graphical interface. Run commands from the project root with the virtual environment activated.

### Testing levels

| Level                   | Directory            | What is verified                                                                                                                                       |
| ----------------------- | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Unit testing**        | `tests/unit/`        | Parsers, airspace models, trajectory entry detection, demand calculations, exporters and 3D scene calculations in isolation.                           |
| **Integration testing** | `tests/integration/` | Data compatibility and interactions between parsers, airspace construction, entry detection, demand calculations, visualisation data and CSV exports.  |
| **System testing**      | `tests/system/`      | End-to-end processing, from controlled input files to calculated results and exports, plus an optional regression test with the provided real dataset. |
| **Acceptance testing**  | `tests/acceptance/`  | Requirements-based checks for data loading, entry detection, temporal windows, overload thresholds, hotspots and configuration changes.                |
| **GUI testing**         | `tests/gui/`         | Initial UI state, navigation, widgets, 2D/3D behaviour, camera controls, sector selection, vertical sections, painting and Flight Inspector.           |

GUI tests complement the V-model levels; they do **not** replace end-user visual acceptance testing.

### Running the tests

Run the tests that do not require opt-in GUI or full-dataset execution:

```bash
python -m pytest tests/ -v
```

Run an individual testing level:

```bash
python -m pytest tests/unit/ -v
python -m pytest tests/integration/ -v
python -m pytest tests/system/ -v
python -m pytest tests/acceptance/ -v
```

Run the GUI tests on a machine with PySide6 and an available desktop session:

```bash
python -m pytest tests/gui/ --run-gui -v
```

Run the optional full-dataset regression test, which checks the baseline of **25,505 detected entries** for the supplied input dataset with a minimum sector time of **30 s** and reentry time of **60 s**:

```bash
python -m pytest tests/system/ --run-full-dataset -v
```

The 25,505-entry baseline is a **regression reference**, not independent proof that the result matches an external ground truth.

Both `--run-gui` and `--run-full-dataset` are project-specific pytest options defined in `tests/conftest.py`. Without them, the relevant opt-in tests may be reported as **SKIPPED** rather than failed.

### Measuring code coverage

Install the project dependencies, including `pytest-cov`, with `python -m pip install -r requirements.txt`. To execute the entire automated suite and measure coverage of everything under `src/`:

macOS:

```bash
python -m pytest tests/ \
  --run-gui \
  --run-full-dataset \
  --cov=src \
  --cov-report=term-missing \
  --cov-report=html
```

Windows:

```bash
python -m pytest tests/ `
  --run-gui `
  --run-full-dataset `
  --cov=src `
  --cov-report=term-missing `
  --cov-report=html
```

The terminal report shows coverage by module, while the detailed HTML report is generated in `htmlcov/index.html`. Open it with:

macOS

```bash
open htmlcov/index.html
```

Windows:

```bash
ii htmlcov/index.html
```

To measure **backend coverage separately** from the graphical interface:

macOS:

```bash
python -m pytest tests/ \
  --run-gui \
  --run-full-dataset \
  --cov=src.models \
  --cov=src.parsers \
  --cov=src.services \
  --cov-report=term-missing \
  --cov-report=html
```

Windows:

```bash
python -m pytest tests/ `
  --run-gui `
  --run-full-dataset `
  --cov=src.models `
  --cov=src.parsers `
  --cov=src.services `
  --cov-report=term-missing `
  --cov-report=html
```

Code coverage measures **which statements are executed**, not whether all requirements have been validated or whether all executed behaviours are correct. Test success, code coverage and requirements traceability should be reported separately.

### Manual acceptance and cross-platform validation

Automated GUI tests do not fully verify the final on-screen appearance, graphics-driver behaviour or desktop lifecycle. Before claiming full V-model validation, record manual checks for the 2D/3D view, mouse zoom and pan, 360° rotation, vertical sections, overlapping information cards, export actions and clean application shutdown. Repeat the relevant checks on **macOS and Windows** to confirm cross-platform compatibility.
