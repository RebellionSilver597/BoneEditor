# Bone Editor — FLVER 骨骼编辑器 / FLVER Bone Editor

A PyQt5 + OpenGL 3D bone editor for **FromSoftware FLVER model bones**, with **HKX (Havok) animation skeleton** support. Used for editing mecha/model skeletons in EXVS and other FromSoftware games.

---

## Overview

This tool lets you edit bone hierarchies from FLVER model files (`bone.json`) in a 3D viewport, with the ability to synchronize bone data from HKX animation files. It bridges the gap between FLVER model bones (used for rendering) and HKX animation bones (used for animation rigging).

### Key Capabilities

- **FLVER Bone Editing** — Load, edit, and save `bone.json` files from FLVER models
- **HKX Skeleton Import** — Parse Havok animation skeletons and sync bone transforms
- **3D Viewport** — OpenGL-rendered 3D view for visual bone manipulation
- **Bone Tree** — Hierarchical bone list with search and selection
- **World Position Comparison** — Diagnostic tools to compare FLVER vs HKX bone world positions with Coordinate of Bone (CoB) corrections
- **Blender Integration** — Tools for importing/exporting bones to/from Blender

---

## Installation

```bash
# Install dependencies
pip install -r requirements.txt

# For HKX support (optional, requires numpy+scipy):
# Ensure Python 3.11+ with numpy/scipy is available
```

### Requirements

- Python 3.11+
- PyQt5 >= 5.15
- PyOpenGL >= 3.1
- numpy >= 1.19
- scipy (optional, for HKX animation parsing)

---

## Usage

```bash
# Launch the bone editor GUI
python bone_editor.py

# Parse HKX skeleton (command line)
python hkxs_parser.py <file.hkx>

# Parse FLVER bones (command line)
python flver_parser.py <file.flver>

# Compare HKX vs FLVER world positions
python diag2.py

# Diagnostic with CoB correction
python diag_hkx.py

# Check animation file structure
python check_anim.py
```

---

## Project Structure

```
BoneEditor/
├── bone_editor.py              # Main PyQt5 + OpenGL editor (2621 lines)
├── hkx_parser.py                # HKX parser — calls soulstruct_havok via subprocess
├── hkx_parse_sub.py             # HKX parsing subprocess script
├── flver_parser.py              # FLVER parser — extracts bones from FLVER/DCX files
├── flver_parse_sub.py           # FLVER parsing subprocess script
├── blender_flver_tools.py       # Blender import/export utilities
├── anim_spline.py               # Animation spline utilities
├── check_anim.py                # Animation file structure checker
├── check_animation.py           # Animation validation script
├── diag2.py                     # HKX vs FLVER world position comparison
├── diag_hkx.py                  # HKX diagnostic with CoB correction
├── test_hkx_import.py           # HKX import test script
├── bones_new.json               # Sample/exported bone data
├── exported_from_blender.json   # Blender-exported bone reference
├── setup_hkx.sh                 # HKX environment setup script
├── constrata/                   # Binary struct library
├── soulstruct_havok/            # Vendored soulstruct_havok HKX parser
│   ├── core.py                  # Core HKX parsing
│   ├── enums.py                 # HKX enum definitions
│   ├── spline_compression.py    # Animation spline decompression
│   └── version.py               # HKX version handling
├── soulstruct_base/             # Vendored soulstruct base library
└── requirements.txt             # Python dependencies
```

---

## Architecture

### Main Editor (`bone_editor.py`)

The editor is a PyQt5 application with a customizable dock layout:

```
┌─────────────────────────────────────────────────────┐
│  Menu (File/Edit/View/Tools)  |  Toolbar             │
├──────────┬──────────────────────────┬───────────────┤
│          │                          │               │
│  Bone    │    3D Viewport           │  Property     │
│  Tree    │    (OpenGL)              │  Panel        │
│  (Dock)  │                          │  (Dock)       │
│          │                          │               │
│          │                          │               │
├──────────┴──────────────────────────┴───────────────┤
│  Status Bar                                          │
└─────────────────────────────────────────────────────┘
```

- **Bone Tree** — Left dock showing hierarchical bone structure with search filtering
- **3D Viewport** — OpenGL widget for visualizing and manipulating bones in 3D space
- **Property Panel** — Right dock for editing selected bone properties (position, rotation, parent)

### FLVER ↔ HKX Data Flow

```
FLVER (.flver/.dcx)           HKX (.hkx)
        │                           │
        ▼                           ▼
  flver_parser.py             hkx_parser.py
        │                           │
        ▼                           ▼
  bone.json (JSON)            skeleton.json (JSON)
        │                           │
        └──────────┬────────────────┘
                   ▼
           Bone Editor GUI
                   │
                   ▼
          Export → bone.json
```

### Coordinate Systems

FLVER and HKX use different coordinate systems. The diagnostic tools (`diag2.py`, `diag_hkx.py`) help reconcile these differences using a Coordinate of Bone (CoB) transformation matrix:

```
BONE_CoB = [[0, 1, 0],   # X → Y
            [1, 0, 0],   # Y → X
            [0, 0, -1]]  # Z → -Z
```

---

## Features Detail

### Bone Tree
- Full hierarchical display of all bones
- Search/Filter by bone name
- Shows bone index and parent-child relationships
- Click to select and highlight in 3D viewport

### 3D Viewport
- OpenGL-rendered 3D scene
- Orbit, pan, zoom controls
- Selected bone highlighting
- Axis display
- Bone chain visualization

### Property Panel
- Edit bone position (X, Y, Z)
- Edit bone rotation (quaternion)
- Parent assignment
- Bone name editing

### HKX Integration
- Parse skeleton from HKX animation files
- Compare FLVER bone positions with HKX skeleton positions
- Apply CoB corrections for coordinate system alignment
- Animation data inspection (duration, tracks, frames)

### Blender Integration
- Export bones to Blender-compatible format
- Import bones from Blender exports
- Reference files for pipeline validation

---

## Diagnostic Scripts

| Script | Purpose |
|--------|---------|
| `diag2.py` | Compare HKX raw world positions vs FLVER world positions |
| `diag_hkx.py` | HKX diagnostic with CoB matrix corrections |
| `check_anim.py` | Inspect HKX animation structure (duration, tracks, frames) |
| `check_animation.py` | Validate animation files |
| `test_hkx_import.py` | Test HKX import workflow |

---

## Related Projects

- [bhvfile-py](https://github.com/RebellionSilver597/bhvfile-py) — BHV behavior file editor for AC6
- [soulstruct](https://github.com/soulstruct) — Original soulstruct libraries for FromSoftware file formats

---

## License

MIT
