#!/usr/bin/env python3
"""Headless backend (run inside WSL/Linux). Prints 'PROGRESS <pct> <msg>' lines."""
from __future__ import annotations
import argparse, platform, re, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import System_set_full_base as S


if platform.system() == "Darwin":
    import os
    os.environ["PATH"] = os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin"


def find_bin(name):
    sub = "mac" if platform.system() == "Darwin" else "linux"
    p = HERE / "bin" / sub / name
    if not p.is_file():
        raise FileNotFoundError(f"Missing bundled binary: bin/{sub}/{name}")
    return p

def prog(p, msg):
    print(f"PROGRESS {p:.1f} {msg}", flush=True)

def run_plain(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{Path(cmd[0]).name} failed: {r.stderr[-400:]}")

def run_povray(cmd, cwd, lo, hi, msg):
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    buf = b""
    last = ""
    while True:
        ch = p.stderr.read(1)
        if not ch:
            break
        if ch in (b"\r", b"\n"):
            m = re.search(rb"Rendered\s+(\d+)\s+of\s+(\d+)\s+pixels", buf)
            if m:
                f = int(m.group(1)) / max(1, int(m.group(2)))
                s = f"{lo + (hi - lo) * f:.0f}"
                if s != last:
                    last = s
                    prog(lo + (hi - lo) * f, msg)
            buf = b""
        else:
            buf += ch
    if p.wait() != 0:
        raise RuntimeError("POV-Ray failed")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grain", type=float, required=True)
    ap.add_argument("--width", type=int, default=1200)
    ap.add_argument("--aa", default="0.5")
    ap.add_argument("--out", default="gui_out")
    a = ap.parse_args()
    H = round(a.width * 938 / 1200)

    folder = HERE
    out = folder / a.out
    out.mkdir(exist_ok=True)
    try:
        input_path = S.find_input(folder)
        material = S.find_material(folder)
        vampire = find_bin("vampire-serial")
        vdc = find_bin("vdc")
        povray = shutil.which("povray")
        if not povray:
            raise FileNotFoundError("POV-Ray is not installed. Install it with:  sudo apt install povray  (macOS: brew install povray)")
        S.ensure_executable(vampire); S.ensure_executable(vdc)
        if platform.system() == "Darwin":  # drop Gatekeeper quarantine flag from unzipped files
            subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(HERE)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        text = input_path.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r'^(\s*create:voronoi-grain-size\s*=\s*)[^\n]*$',
                      lambda m: f"{m.group(1)}{a.grain:g} !nm", text, count=1, flags=re.M | re.I)
        d = S.particle_size_nm(text)
        sx, sy, sz = S.system_size_nm(text)
        lab = f"{d:g}"

        with tempfile.TemporaryDirectory(prefix="vampire_grain_") as td:
            w = Path(td)
            run_in = S.make_geometry_input(text)
            run_in = re.sub(r'^\s*material:file\s*=\s*.*$', 'material:file = material.mat',
                            run_in, count=1, flags=re.I | re.M)
            (w / "input").write_text(run_in, encoding="utf-8")
            shutil.copy2(material, w / "material.mat")

            prog(2, "Generating Voronoi grains…")
            run_plain([str(vampire.resolve())], w)
            prog(14, "Converting geometry…")
            run_plain([str(vdc.resolve()), "--povray"], w)
            incs = sorted(w.glob("spins-*.inc"))
            if not incs or not (w / "spins.pov").exists():
                raise FileNotFoundError("vdc produced no scene")
            shutil.copy2(incs[-1], w / "spins-selected.inc")
            base = (w / "spins.pov").read_text(encoding="utf-8", errors="replace")

            s3 = S.make_shiny_pov(base, sx, sy, sz)
            (w / "shiny_3d.pov").write_text(s3, encoding="utf-8")
            run_povray([povray, "shiny_3d.pov", "+O3d.png", f"+W{a.width}", f"+H{H}",
                        f"+A{a.aa}", "+FN", "-D"], w, 18, 62, "Rendering 3D view…")
            st = S.make_top_view_pov(s3, sx, sy, sz)
            (w / "shiny_top.pov").write_text(st, encoding="utf-8")
            run_povray([povray, "shiny_top.pov", "+Otop.png", f"+W{a.width}", f"+H{H}",
                        f"+A{a.aa}", "+FN", "-D"], w, 62, 96, "Rendering top view…")
            prog(97, "Saving…")
            shutil.copy2(w / "3d.png", out / f"grain_{lab}nm_3d.png")
            shutil.copy2(w / "top.png", out / f"grain_{lab}nm_top.png")
        prog(100, "Done")
        print(f"RESULT grain_{lab}nm_3d.png grain_{lab}nm_top.png", flush=True)
        return 0
    except Exception as e:
        print(f"ERROR {e}", flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())
