**Language:** [ไทย](README.md) | **English**

# MINT RU - Studio

A desktop app (PyQt6) that puts three magnetic-material and HAMR recording simulations in one window.
It has a sidebar for navigation, a control panel on the left and a display area on the right, with light and dark themes.

| | |
|---|---|
| ![Grain Structure](docs/screenshot_grain.png) | ![HAMR Writing](docs/screenshot_hamr.png) |

### HAMR Writing animation

A laser moves along the track and heats the grains, then the write head flips their magnetization into alternating bits
(8 nm grains, 0.18 spread, 760 K peak, 0.8 T field, 20 nm/ns speed, 25 nm track width).

![HAMR Writing animation](docs/hamr_writing.gif)

### HAMR One-bit animation

Voronoi grains are heated by the laser until their magnetization drops, then switch according to the write field (arrows show each grain's direction)
(4 nm grains, 0.15 spread, 800 K peak, 1.0 T field, 600 ps write time).

![HAMR One-bit animation](docs/hamr_onebit.gif)

## The three tasks

| Page | What it does | Adjustable parameters |
|---|---|---|
| **Grain Structure** | Builds a Voronoi grain structure with [VAMPIRE](https://vampire.york.ac.uk/) and renders it with POV-Ray, showing a 3D view and a top view | Grain size (2-15 nm) |
| **HAMR Writing** | Animation of continuous writing along a track (2D grains), showing the temperature map and magnetization state | Grain size, spread, peak temperature, laser FWHM, write field, speed, bit length, track width |
| **HAMR One-bit** | Animation of writing a single bit on Voronoi grains, with magnetization arrows | Grain size, spread, peak temperature, write field, write duration |

**Grain Structure page:** mouse wheel zooms, drag pans, and double-click or "Reset zoom" resets the view.
A progress bar (%) is shown while rendering (fast mode is the default).

## Requirements

| System | HAMR Writing / One-bit | Grain Structure |
|---|---|---|
| **macOS (Apple Silicon, M1 or later)** | Python 3.9+ | Python 3.9+ and POV-Ray (`brew install povray`) |
| **Windows** | Python 3.9+ | WSL with `python3` and `povray` installed inside it |
| **Linux** | Python 3.9+ | `povray` (`sudo apt install povray`) |

> The VAMPIRE binaries in `Grain_structure/bin/` are built for **macOS arm64** and **Linux x86-64**.
> Intel Macs cannot use the Grain Structure page (you would need to compile VAMPIRE yourself), but both HAMR pages work normally.

## Install and run

### macOS

```bash
git clone https://github.com/komkritc/MINT-RU-Studio.git
cd MINT-RU-Studio
chmod +x run_mac.command
./run_mac.command
```

The first run creates a virtual environment and installs the packages automatically (internet required).
To use the Grain Structure page, install POV-Ray first:

```bash
brew install povray
```

If macOS blocks a file, go to System Settings -> Privacy & Security -> Allow.

### Windows

Double-click `run_windows.bat` (or run it in a terminal). The HAMR pages work right away.
To use Grain Structure, install WSL first (PowerShell as Administrator):

```powershell
wsl --install
```

Then inside WSL:

```bash
sudo apt update && sudo apt install python3 povray
```

### Manual install with pip (any system)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Project structure

```
.
├── app.py                          # Main app (PyQt6): sidebar + controls + display
├── mint_logo.png                   # Logo
├── requirements.txt
├── run_mac.command / run_windows.bat
├── Grain_structure/
│   ├── grain_backend.py            # Runs VAMPIRE -> vdc -> POV-Ray and reports progress
│   ├── System_set_full_base.py     # POV-Ray scene helpers
│   ├── input, material.mat         # VAMPIRE settings
│   └── bin/{mac,linux}/            # vampire-serial and vdc binaries
├── HAMR_write/                     # Continuous-writing model (standalone script)
├── HAMR_onebit/                    # One-bit writing model (standalone script)
└── docs/                           # Screenshots and GIFs
```

The scripts in `HAMR_write/` and `HAMR_onebit/` can still be run on their own, for example
`python HAMR_write/HAMR_writing_2D_flat_grains.py --no-prompt` and `python HAMR_onebit/HAMR_onebit_write.py`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Setup needed" when pressing Run on Grain Structure | Install POV-Ray (and WSL on Windows) as described above |
| No window appears on Linux | Install the Qt library: `sudo apt install libxcb-cursor0` |
| Intel Mac says the binaries support Apple Silicon only | The HAMR pages still work, or compile VAMPIRE from source |

## Credits

- [VAMPIRE](https://github.com/richard-evans/vampire) - atomistic spin dynamics simulator
- [POV-Ray](https://www.povray.org/) - ray tracer
- The HAMR models here are illustrative (not MARS/LLB output)
