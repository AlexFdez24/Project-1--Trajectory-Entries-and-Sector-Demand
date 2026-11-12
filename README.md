<div align="center">
  <img src="assets/app_icon.png" alt="Trajectory, Entries and Sector Demand icon" width="104">

# Project 1 — Trajectory, Entries and Sector Demand

**A desktop application for airspace visualization, flight trajectory analysis, sector entry detection and air traffic demand assessment.**

Python 3.12 · PySide6 · Shapely · NumPy · pyqtgraph / OpenGL

</div>

---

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

- **Python 3.12** (recommended development version).
- **OpenGL 2.1+** and compatible graphics drivers to use the 3D view. The 2D mode can still be used if 3D is unavailable.
- Internet access is **optional** for the application itself, but needed to fetch OpenStreetMap tiles that have not already been cached.

The `requirements.txt` file includes the Python packages used by the project:

| Package     | Purpose                                |
| ----------- | -------------------------------------- |
| `PySide6`   | Desktop graphical interface            |
| `Shapely`   | Sector geometry and spatial operations |
| `NumPy`     | Numerical processing                   |
| `pyqtgraph` | Interactive 3D visualization           |
| `PyOpenGL`  | OpenGL rendering support               |
| `pytest`    | Automated tests                        |

## Installation

**1. Download or clone the repository** and open a terminal in the project root (the folder containing `main.py` and `requirements.txt`).

**2. Create and activate a virtual environment.**

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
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
├── main.py                     # Application entry point
├── requirements.txt            # Python dependencies
├── assets/
│   └── app_icon.png             # Application icon
├── data/                        # Example airspace, trajectory and capacity inputs
├── src/
│   ├── parsers/                 # ARE, SLS, SPC, CFG, COS, SO6, CSV and ACCS readers
│   ├── models/                  # Airspace, trajectory, entry, capacity and demand models
│   ├── services/                # Airspace building, detection, demand, 3D scene, exports
│   └── gui/                     # Main window, 2D/3D maps, sections and analysis dialogs
├── tests/                       # Automated tests
└── check_sector.py              # Additional sector-checking utility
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

## Testing

The repository contains **13 automated test modules**, covering input parsing, airspace models, trajectory entry detection, demand calculations, exports and 3D scene computations.

Run all tests from the project root:

```bash
python -m pytest tests -q -o python_files="*_test.py"
```

**Verified test run:** `150 passed` (12 November 2026, using the included project files).

The existing tests are primarily **unit tests**, with some component-level integration coverage. Following the **V-model testing approach**, further end-to-end integration, graphical system and requirements-based acceptance tests can be added to validate the entire desktop workflow. Passing the current tests does **not** imply 100% code coverage or full V-model validation.
