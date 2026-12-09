#!/usr/bin/env python3
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PALETTE = {
    1: "color rgb <1.00, 0.72, 0.12>",
    2: "color rgb <1.00, 0.72, 0.12>",
    3: "color rgb <1.00, 0.72, 0.12>",
}

SHINY_FINISH = """finish {
    ambient 0.05
    diffuse 0.62
    reflection 0.28
    specular 1.0
    roughness 0.0025
    phong 1.0
    phong_size 220
    brilliance 1.4
    metallic
}"""


def newest(paths):
    paths = [p for p in paths if p.is_file()]
    return max(paths, key=lambda p: p.stat().st_mtime) if paths else None


def find_input(folder: Path) -> Path:
    p = folder / "input"
    if p.is_file():
        return p
    candidates = [
        x for x in folder.glob("input*")
        if x.is_file()
        and "template" not in x.name.lower()
        and not x.name.startswith("input_1bit_grain_")
    ]
    p = newest(candidates)
    if p:
        return p
    raise FileNotFoundError("Cannot find input. Rename your editable VAMPIRE file to 'input'.")


def find_material(folder: Path) -> Path:
    p = folder / "material.mat"
    if p.is_file():
        return p
    for name in ("material_fixed.mat", "material_demo.mat"):
        p = folder / name
        if p.is_file():
            return p
    p = newest(list(folder.glob("material*.mat")))
    if p:
        return p
    raise FileNotFoundError("Cannot find material.mat.")


def find_exe(folder: Path, stems: list[str]) -> Path:
    for name in stems:
        p = folder / name
        if p.is_file():
            return p
    candidates = []
    for stem in stems:
        candidates.extend(folder.glob(stem + "*"))
    p = newest([x for x in candidates if x.is_file()])
    if p:
        return p
    for name in stems:
        q = shutil.which(name)
        if q:
            return Path(q)
    raise FileNotFoundError(f"Cannot find executable: {', '.join(stems)}")


def ensure_executable(path: Path):
    if os.access(path, os.X_OK):
        return
    path.chmod(path.stat().st_mode | 0o111)


def run(cmd, cwd):
    print("$", " ".join(map(str, cmd)))
    result = subprocess.run(cmd, cwd=cwd)
    if result.returncode != 0:
        raise RuntimeError(f"Command failed with exit code {result.returncode}")


def unit_to_nm_factor(unit: str) -> float:
    unit = (unit or "A").lower()
    factors = {
        "a": 0.1, "å": 0.1, "angstrom": 0.1, "angstroms": 0.1,
        "nm": 1.0, "pm": 0.001, "um": 1000.0, "µm": 1000.0, "m": 1e9,
    }
    if unit not in factors:
        raise ValueError(f"Unsupported unit: !{unit}")
    return factors[unit]


def read_keyword_value_nm(text: str, keyword: str) -> float:
    pattern = (
        rf"^\s*{re.escape(keyword)}\s*=\s*"
        r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
        r"\s*(?:!\s*([^\s#]+))?"
    )
    m = re.search(pattern, text, re.I | re.M)
    if not m:
        raise ValueError(f"Missing {keyword} in input.")
    value = float(m.group(1))
    unit = m.group(2) or "A"
    return value * unit_to_nm_factor(unit)


def particle_size_nm(text: str) -> float:
    return read_keyword_value_nm(text, "create:voronoi-grain-size")


def system_size_nm(text: str) -> tuple[float, float, float]:
    sx = read_keyword_value_nm(text, "dimensions:system-size-x")
    sy = read_keyword_value_nm(text, "dimensions:system-size-y")
    sz = read_keyword_value_nm(text, "dimensions:system-size-z")
    return sx, sy, sz


def make_geometry_input(text: str) -> str:
    kept = []
    for line in text.splitlines():
        s = line.strip().lower()
        if s.startswith(("sim:", "output:", "grain:", "config:")):
            continue
        kept.append(line)
    kept += [
        "",
        "sim:temperature = 0.1",
        "sim:equilibration-time-steps = 0",
        "sim:total-time-steps = 1",
        "sim:time-steps-increment = 1",
        "sim:program = time-series",
        "sim:integrator = llg-heun",
        "config:atoms = end",
        "",
    ]
    return "\n".join(kept)


def replace_spin_include(text: str) -> str:
    p1 = re.compile(
        r'#include\s+concat\s*\(\s*"spins-"\s*,\s*str\s*\('
        r'\s*frame_number\s*,\s*-?8\s*,\s*0\s*\)\s*,\s*"\\?\.inc"\s*\)',
        re.I | re.S,
    )
    text2, n = p1.subn('#include "spins-selected.inc"', text)
    if n:
        return text2
    p2 = re.compile(r'#include\s+concat\s*\(.*?spins-.*?\.inc.*?\)', re.I | re.S)
    text2, n = p2.subn('#include "spins-selected.inc"', text, count=1)
    return text2 if n else text + '\n#include "spins-selected.inc"\n'

def tune_camera_for_full_frame(text: str, size_x_nm: float, size_y_nm: float, size_z_nm: float) -> str:
    # Pull the viewpoint back and aim slightly downward so the whole bit frame is visible.
    sx = size_x_nm * 10.0
    sy = size_y_nm * 10.0
    sz = size_z_nm * 10.0
    # Aim lower so the bottom of the metallic base stays inside the frame.
    lz = -0.58 * sz
    # Slightly wider field of view to avoid cropping the plate corners.
    view_angle = 13.0

    text = re.sub(
        r'^\s*#declare\s+LZ\s*=\s*[^;]+;',
        f'#declare LZ = {lz:.4f};',
        text, count=1, flags=re.I | re.M,
    )

    cam_pat = re.compile(r'(^\s*#declare\s+cam_radius\s*=\s*)([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)(\s*;.*$)', re.I | re.M)
    def repl_cam(m):
        val = float(m.group(2))
        # Base zoom-out plus slight extra for wider bits
        factor = 1.38 + 0.04 * max(size_x_nm, size_y_nm) / 30.0
        return f"{m.group(1)}{val * factor:.4f}{m.group(3)}"
    text = cam_pat.sub(repl_cam, text, count=1)

    text = re.sub(
        r'Set_Camera\s*\(\s*<\s*CX\s*,\s*CY\s*,\s*CZ\s*>\s*,\s*<\s*LX\s*,\s*LY\s*,\s*LZ\s*>\s*,\s*[^\)]+\)',
        f'Set_Camera(<CX,CY,CZ>, <LX,LY,LZ>, {view_angle})',
        text, count=1, flags=re.I,
    )
    return text


def make_bit_plate_pov(size_x_nm: float, size_y_nm: float, size_z_nm: float) -> str:
    sx = size_x_nm * 10.0  # Angstrom
    sy = size_y_nm * 10.0
    sz = size_z_nm * 10.0

    bit_x = sx / 2.0
    bit_y = sy / 2.0
    bit_z = sz / 2.0

    media_margin = max(35.0, 0.12 * max(sx, sy))
    media_x = bit_x + media_margin
    media_y = bit_y + media_margin
    media_gap = max(7.0, 0.05 * sz)
    media_t = max(8.0, 0.055 * sz)
    media_top = -bit_z - media_gap
    media_bot = media_top - media_t

    frame_w = max(5.0, 0.015 * min(sx, sy))
    frame_h = max(4.0, 0.025 * sz)
    frame_z0 = media_top + 0.4
    frame_z1 = frame_z0 + frame_h

    line_r = max(1.4, 0.0045 * min(sx, sy))
    line_z = frame_z1 + 0.3

    return f"""
// -----------------------------------------------------------------
// REALISTIC BIT BOUNDARY ON A CONTINUOUS RECORDING-MEDIA SURFACE
// Bit size from input: {size_x_nm:g} x {size_y_nm:g} x {size_z_nm:g} nm
// The bit is shown as a marked region on the medium, not as a wall.
// -----------------------------------------------------------------
#declare BIT_X = {bit_x:.4f};
#declare BIT_Y = {bit_y:.4f};
#declare BIT_Z = {bit_z:.4f};

#declare MEDIA_X = {media_x:.4f};
#declare MEDIA_Y = {media_y:.4f};
#declare MEDIA_GAP = {media_gap:.4f};
#declare MEDIA_T = {media_t:.4f};
#declare MEDIA_TOP = {media_top:.4f};
#declare MEDIA_BOT = {media_bot:.4f};

#declare MediaTexture = texture {{
    pigment {{ color rgb <0.76, 0.79, 0.84> }}
    finish {{
        ambient 0.18
        diffuse 0.72
        specular 0.55
        roughness 0.012
        reflection 0.08
        metallic
    }}
}}

box {{
    <-MEDIA_X, -MEDIA_Y, MEDIA_BOT>,
    < MEDIA_X,  MEDIA_Y, MEDIA_TOP>
    texture {{ MediaTexture }}
}}

#declare FRAME_W = {frame_w:.4f};
#declare FRAME_H = {frame_h:.4f};
#declare FRAME_Z0 = {frame_z0:.4f};
#declare FRAME_Z1 = {frame_z1:.4f};

#declare FrameTexture = texture {{
    pigment {{ color rgb <0.10, 0.11, 0.14> }}
    finish {{
        ambient 0.12
        diffuse 0.70
        specular 0.65
        roughness 0.008
        reflection 0.10
        metallic
    }}
}}

box {{
    <-BIT_X-FRAME_W, -BIT_Y-FRAME_W, FRAME_Z0>,
    < BIT_X+FRAME_W, -BIT_Y,         FRAME_Z1>
    texture {{ FrameTexture }}
}}
box {{
    <-BIT_X-FRAME_W,  BIT_Y,         FRAME_Z0>,
    < BIT_X+FRAME_W,  BIT_Y+FRAME_W, FRAME_Z1>
    texture {{ FrameTexture }}
}}
box {{
    <-BIT_X-FRAME_W, -BIT_Y, FRAME_Z0>,
    <-BIT_X,          BIT_Y, FRAME_Z1>
    texture {{ FrameTexture }}
}}
box {{
    < BIT_X, -BIT_Y, FRAME_Z0>,
    < BIT_X+FRAME_W, BIT_Y, FRAME_Z1>
    texture {{ FrameTexture }}
}}

#declare LINE_R = {line_r:.4f};
#declare LINE_Z = {line_z:.4f};
#declare LineTexture = texture {{
    pigment {{ color rgb <0.42, 0.45, 0.50> }}
    finish {{ ambient 0.20 diffuse 0.70 specular 0.35 roughness 0.015 }}
}}

cylinder {{ <-BIT_X,-BIT_Y,LINE_Z>, < BIT_X,-BIT_Y,LINE_Z>, LINE_R texture {{ LineTexture }} }}
cylinder {{ < BIT_X,-BIT_Y,LINE_Z>, < BIT_X, BIT_Y,LINE_Z>, LINE_R texture {{ LineTexture }} }}
cylinder {{ < BIT_X, BIT_Y,LINE_Z>, <-BIT_X, BIT_Y,LINE_Z>, LINE_R texture {{ LineTexture }} }}
cylinder {{ <-BIT_X, BIT_Y,LINE_Z>, <-BIT_X,-BIT_Y,LINE_Z>, LINE_R texture {{ LineTexture }} }}
"""


def make_shiny_pov(text: str, size_x_nm: float, size_y_nm: float, size_z_nm: float) -> str:
    text = tune_camera_for_full_frame(text, size_x_nm, size_y_nm, size_z_nm)
    text = re.sub(
        r'background\s*\{[^{}]*\}', 'background { color White }',
        text, count=1, flags=re.I | re.S,
    )
    text = re.sub(
        r'global_settings\s*\{[^{}]*\}',
        'global_settings {\n assumed_gamma 2.0\n max_trace_level 12\n}',
        text, count=1, flags=re.I | re.S,
    )
    text = re.sub(r'light_source\s*\{[^{}]*\}\s*', '', text, flags=re.I | re.S)
    lights = """
light_source { <2*CX, 2*CY, 2*CZ> color White }
light_source { <-500, 350, 550> color rgb <1.0, 1.0, 1.0> }
light_source { <450, -550, 300> color rgb <0.85, 0.85, 0.85> }
"""
    m = re.search(r'background\s*\{[^{}]*\}', text, flags=re.I | re.S)
    text = (text[:m.end()] + "\n" + lights + text[m.end():]) if m else lights + "\n" + text

    substitutions = {
        r'#declare\s+ref\s*=\s*[^;]+;': '#declare ref = 0.28;',
        r'#declare\s+dif\s*=\s*[^;]+;': '#declare dif = 0.62;',
        r'#declare\s+amb\s*=\s*[^;]+;': '#declare amb = 0.05;',
        r'#declare\s+rscale\s*=\s*[^;]+;': '#declare rscale = 2.5;',
        r'#declare\s+global_cones\s*=\s*[^;]+;': '#declare global_cones = false;',
        r'#declare\s+global_arrows\s*=\s*[^;]+;': '#declare global_arrows = false;',
        r'#declare\s+global_spheres\s*=\s*[^;]+;': '#declare global_spheres = true;',
        r'#declare\s+global_cubes\s*=\s*[^;]+;': '#declare global_cubes = false;',
    }
    for pat, repl in substitutions.items():
        text = re.sub(pat, repl, text, flags=re.I)

    text = re.sub(
        r'#declare\s+arrows(\d+)\s*=\s*(?:global_arrows|true|false)\s*;',
        r'#declare arrows\1 = false;', text, flags=re.I,
    )
    text = re.sub(r'finish\s*\{[^{}]*\}', SHINY_FINISH, text, flags=re.I | re.S)
    text = re.sub(
        r'#declare\s+spincolors(\d+)\s*=\s*true\s*;',
        r'#declare spincolors\1 = false;', text, flags=re.I,
    )

    for idx, color_expr in PALETTE.items():
        pat = re.compile(
            rf'#declare\s+spincolor{idx}\s*=\s*pigment\s*\{{.*?\}}\s*;',
            re.I | re.S,
        )
        text = pat.sub(
            f'#declare spincolor{idx} = pigment {{\n {color_expr}\n}};',
            text, count=1,
        )
    text = replace_spin_include(text)
    return text.rstrip() + "\n" + make_bit_plate_pov(size_x_nm, size_y_nm, size_z_nm) + "\n"



def make_top_view_pov(text: str, size_x_nm: float, size_y_nm: float, size_z_nm: float) -> str:
    """Convert the finished perspective POV scene into a true top view."""
    sx = size_x_nm * 10.0  # Angstrom
    sy = size_y_nm * 10.0
    sz = size_z_nm * 10.0

    # Match the media-margin rule used in make_bit_plate_pov().
    media_margin = max(35.0, 0.12 * max(sx, sy))
    half_extent = max(sx / 2.0 + media_margin, sy / 2.0 + media_margin)

    # Keep the complete bit frame and a little white space in view.
    top_angle = 14.0
    top_cam_z = max(1200.0, half_extent / 0.105) + 0.6 * sz

    text = re.sub(
        r'Set_Camera\s*\(\s*<\s*CX\s*,\s*CY\s*,\s*CZ\s*>\s*,\s*<\s*LX\s*,\s*LY\s*,\s*LZ\s*>\s*,\s*[^\)]+\)',
        f'Set_Camera(<0,0,{top_cam_z:.4f}>, <0,0,0>, {top_angle})',
        text, count=1, flags=re.I,
    )
    text = re.sub(
        r'Set_Camera_Sky\s*\([^\)]*\)',
        'Set_Camera_Sky(<0,1,0>)',
        text, count=1, flags=re.I,
    )

    # Add a soft overhead light so grain tops remain clearly visible.
    top_light = f'\nlight_source {{ <0,0,{0.8 * top_cam_z:.4f}> color rgb <0.75,0.75,0.75> }}\n'
    m = re.search(r'background\s*\{[^{}]*\}', text, flags=re.I | re.S)
    if m:
        text = text[:m.end()] + top_light + text[m.end():]
    else:
        text = top_light + text

    return text


def combine_views(left_path: Path, right_path: Path, output_path: Path,
                  grain_size_nm: float, sx_nm: float, sy_nm: float, sz_nm: float):
    """Combine the 3D and top views into one publication-style PNG."""
    try:
        from PIL import Image, ImageDraw, ImageFont

        left = Image.open(left_path).convert("RGB")
        right = Image.open(right_path).convert("RGB")

        # Use equal panel sizes while preserving each image aspect ratio.
        panel_w = 1200
        panel_h = 938
        gap = 36
        top_margin = 82
        side_margin = 24
        bottom_margin = 65

        def fit_on_white(img):
            scale = min(panel_w / img.width, panel_h / img.height)
            nw = max(1, int(round(img.width * scale)))
            nh = max(1, int(round(img.height * scale)))
            resample = Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS
            img = img.resize((nw, nh), resample=resample)
            panel = Image.new("RGB", (panel_w, panel_h), "white")
            x = (panel_w - nw) // 2
            y = (panel_h - nh) // 2
            panel.paste(img, (x, y))
            return panel

        left_panel = fit_on_white(left)
        right_panel = fit_on_white(right)

        canvas_w = side_margin * 2 + panel_w * 2 + gap
        canvas_h = top_margin + panel_h + bottom_margin
        canvas = Image.new("RGB", (canvas_w, canvas_h), "white")
        canvas.paste(left_panel, (side_margin, top_margin))
        canvas.paste(right_panel, (side_margin + panel_w + gap, top_margin))

        draw = ImageDraw.Draw(canvas)

        def load_font(size, bold=False):
            # Absolute paths avoid the tiny bitmap fallback on macOS / clusters.
            names = ([
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                "/Library/Fonts/Arial Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "DejaVuSans-Bold.ttf",
                "Arial Bold.ttf",
            ] if bold else [
                "/System/Library/Fonts/Supplemental/Arial.ttf",
                "/Library/Fonts/Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "DejaVuSans.ttf",
                "Arial.ttf",
            ])
            for name in names:
                try:
                    return ImageFont.truetype(name, size)
                except (OSError, ValueError):
                    continue
            raise RuntimeError("No TrueType font found. Install DejaVu Sans or Arial and update load_font() paths.")

        font = load_font(44, bold=True)   # Panel headings (a), (b)
        subfont = load_font(32)          # Bottom grain / bit information

        draw.text((side_margin + 18, 14), "(a) 3D grain view", fill="black", font=font)
        draw.text((side_margin + panel_w + gap + 18, 14), "(b) Top view", fill="black", font=font)

        info = f"Grain = {grain_size_nm:g} nm   |   Bit = {sx_nm:g} x {sy_nm:g} x {sz_nm:g} nm"
        bbox = draw.textbbox((0, 0), info, font=subfont)
        info_w = bbox[2] - bbox[0]
        info_h = bbox[3] - bbox[1]
        draw.text(((canvas_w - info_w) // 2,
                   canvas_h - bottom_margin + (bottom_margin - info_h) // 2 - bbox[1]),
                  info, fill=(65, 65, 65), font=subfont)

        canvas.save(output_path, "PNG")
        return

    except ImportError:
        pass

    # Fallback to ImageMagick when Pillow is unavailable.
    magick = shutil.which("magick") or shutil.which("convert")
    if magick:
        cmd = [
            magick,
            str(left_path), str(right_path),
            "+append",
            str(output_path),
        ]
        result = subprocess.run(cmd)
        if result.returncode == 0 and output_path.exists():
            return

    raise RuntimeError(
        "Cannot combine the two rendered views. Install Pillow with: python3 -m pip install pillow"
    )

def open_image(path: Path):
    try:
        if platform.system() == "Darwin":
            subprocess.Popen(["open", str(path)])
        elif platform.system() == "Windows":
            os.startfile(str(path))
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        pass


def main():
    folder = Path.cwd()

    try:
        input_path = find_input(folder)
        material_path = find_material(folder)
        vampire = find_exe(folder, ["vampire-serial", "vampire"])
        vdc = find_exe(folder, ["vdc"])
        povray = shutil.which("povray")
        if not povray:
            raise FileNotFoundError("Cannot find povray. Check: povray --version")

        ensure_executable(vampire)
        ensure_executable(vdc)

        original = input_path.read_text(encoding="utf-8", errors="replace")
        d = particle_size_nm(original)
        sx_nm, sy_nm, sz_nm = system_size_nm(original)
        label = f"{d:g}"
        output_name = f"grain_{label}nm.png"
        top_output_name = f"grain_{label}nm_top.png"
        combined_output_name = f"grain_{label}nm_3D_top.png"

        print(f"Input      : {input_path.name}")
        print(f"Material   : {material_path.name}")
        print(f"Grain size : {label} nm")
        print(f"Bit size   : {sx_nm:g} x {sy_nm:g} x {sz_nm:g} nm")
        print(f"3D output  : {output_name}")
        print(f"Top output : {top_output_name}")
        print(f"Combined   : {combined_output_name}")
        print()

        with tempfile.TemporaryDirectory(prefix="vampire_grain_") as td:
            work = Path(td)

            run_input = make_geometry_input(original)
            run_input = re.sub(
                r'^\s*material:file\s*=\s*.*$',
                'material:file = material.mat',
                run_input, count=1, flags=re.I | re.M,
            )

            (work / "input").write_text(run_input, encoding="utf-8")
            shutil.copy2(material_path, work / "material.mat")

            run([str(vampire.resolve())], work)
            run([str(vdc.resolve()), "--povray"], work)

            spins_pov = work / "spins.pov"
            if not spins_pov.exists():
                raise FileNotFoundError("VDC did not create spins.pov.")

            incs = sorted(work.glob("spins-*.inc"))
            if not incs:
                raise FileNotFoundError("VDC did not create spins-*.inc.")
            shutil.copy2(incs[-1], work / "spins-selected.inc")

            base_scene = spins_pov.read_text(encoding="utf-8", errors="replace")

            # 1) Perspective / 3D view: shows grain height and full bit frame.
            shiny_3d = make_shiny_pov(base_scene, sx_nm, sy_nm, sz_nm)
            (work / "shiny_3d.pov").write_text(shiny_3d, encoding="utf-8")

            rendered_3d = work / output_name
            run([
                povray, "shiny_3d.pov",
                f"+O{output_name}",
                "+W1200", "+H938", "+A0.5", "+FN", "-D",
            ], work)
            if not rendered_3d.exists():
                raise FileNotFoundError("POV-Ray did not create the 3D PNG.")

            # 2) True top view: shows grain footprint and bit boundary from above.
            shiny_top = make_top_view_pov(shiny_3d, sx_nm, sy_nm, sz_nm)
            (work / "shiny_top.pov").write_text(shiny_top, encoding="utf-8")

            rendered_top = work / top_output_name
            run([
                povray, "shiny_top.pov",
                f"+O{top_output_name}",
                "+W1200", "+H938", "+A0.5", "+FN", "-D",
            ], work)
            if not rendered_top.exists():
                raise FileNotFoundError("POV-Ray did not create the top-view PNG.")

            # Combine both views into a single figure.
            combined_rendered = work / combined_output_name
            combine_views(
                rendered_3d, rendered_top, combined_rendered,
                d, sx_nm, sy_nm, sz_nm,
            )

            final_combined = folder / combined_output_name
            shutil.copy2(combined_rendered, final_combined)
            shutil.copy2(work / "shiny_3d.pov", folder / "last_shiny.pov")
            shutil.copy2(work / "shiny_top.pov", folder / "last_shiny_top.pov")

        print(f"\nDONE: {combined_output_name}")
        open_image(final_combined)
        return 0

    except Exception as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
