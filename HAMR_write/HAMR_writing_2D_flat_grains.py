 # -*- coding: utf-8 -*-
"""Live HAMR continuous-writing animation, showing a Matplotlib window by default.
Based on HAMR_write_data_cont_laser(1).py and the live-display behavior of HAMR_writing(1).py:
- removes laser guide circle/center marker
- removes straight guide lines and head marker line
- removes yellow accents by using a non-yellow thermal colormap
- keeps centered layout and animated GIF/MP4 export
"""
import argparse
from pathlib import Path
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter, FFMpegWriter
from matplotlib.collections import PolyCollection
from matplotlib.colors import Normalize, LinearSegmentedColormap


def halfplane(poly, midpoint, normal):
    if len(poly) == 0:
        return poly
    out = []
    a = poly[-1]
    va = np.dot(a - midpoint, normal)
    ain = va <= 0
    for b in poly:
        vb = np.dot(b - midpoint, normal)
        bin_ = vb <= 0
        if ain != bin_:
            d = b - a
            den = np.dot(d, normal)
            if abs(den) > 1e-12:
                out.append(a + np.clip(-va / den, 0, 1) * d)
        if bin_:
            out.append(b)
        a, va, ain = b, vb, bin_
    return np.asarray(out).reshape(-1, 2)


def voronoi(points, lx, ly, k=18):
    delta = points[:, None, :] - points[None, :, :]
    d2 = np.einsum('ijk,ijk->ij', delta, delta)
    np.fill_diagonal(d2, np.inf)
    neighbors = np.argpartition(d2, min(k, len(points) - 1) - 1, axis=1)[:, :min(k, len(points) - 1)]
    box = np.array([[0.0, 0.0], [lx, 0.0], [lx, ly], [0.0, ly]])
    polys, centers, areas = [], [], []
    for i, p in enumerate(points):
        poly = box.copy()
        for j in neighbors[i]:
            poly = halfplane(poly, 0.5 * (p + points[j]), points[j] - p)
            if len(poly) < 3:
                break
        if len(poly) < 3:
            continue
        xy = poly[:, 0]
        yy = poly[:, 1]
        area = abs(0.5 * np.sum(xy * np.roll(yy, -1) - yy * np.roll(xy, -1)))
        if area < 0.15:
            continue
        polys.append(poly)
        centers.append(np.mean(poly, axis=0))
        areas.append(area)
    return polys, np.asarray(centers), np.asarray(areas)


def build_grains(a, rng):
    pitch = a.grain_size * 1.04
    dy = pitch * np.sqrt(3) / 2
    points = []
    for j, y in enumerate(np.arange(-2 * dy, a.width + 3 * dy, dy)):
        for x in np.arange(-2 * pitch, a.length + 3 * pitch, pitch):
            points.append((x + (j % 2) * pitch / 2 + rng.normal(0, pitch * a.grain_sigma * 0.48),
                           y + rng.normal(0, dy * a.grain_sigma * 0.48)))
    polygons, centers, areas = voronoi(np.array(points), a.length, a.width)
    diameter = 2 * np.sqrt(areas / np.pi)
    diameter *= a.grain_size / max(np.median(diameter), 1e-10)
    return polygons, centers, diameter



def ask_float(label, default):
    try:
        s = input(f'{label} [{default}]: ').strip()
    except EOFError:
        s = ''
    return float(s) if s else default


def parse():
    ap = argparse.ArgumentParser(description='Animated continuous HAMR writing (clean illustrative version)')
    ap.add_argument('--no-prompt', action='store_true', help='use command-line settings without questions')
    ap.add_argument('--grain-size', type=float, default=8.0, help='average grain diameter (nm)')
    ap.add_argument('--grain-sigma', type=float, default=.18, help='relative grain-size dispersion, 0 to 1')
    ap.add_argument('--peak-temp', type=float, default=760., help='laser peak temperature (K)')
    ap.add_argument('--field', type=float, default=.8, help='write-field magnitude (T)')
    ap.add_argument('--write-speed', type=float, default=20., help='head/medium relative speed (nm/ns)')
    ap.add_argument('--bit-length', type=float, default=20., help='bit length (nm)')
    ap.add_argument('--length', type=float, default=300., help='medium length (nm)')
    ap.add_argument('--width', type=float, default=60.0, help='medium width (nm)')
    ap.add_argument('--laser-fwhm', type=float, default=50., help='LASER thermal spot FWHM (nm), isotropic')
    ap.add_argument('--track-width', type=float, default=28., help='magnetic write track width (nm)')
    ap.add_argument('--frames', type=int, default=72, help='animation frames')
    ap.add_argument('--fps', type=int, default=14, help='animation frames per second')
    ap.add_argument('--seed', type=int, default=123)
    ap.add_argument('--output', default='HAMR_writing_live')
    ap.add_argument('--gif', action='store_true')
    ap.add_argument('--mp4', action='store_true')
    ap.add_argument('--both', action='store_true')
    ap.add_argument('--show', action='store_true', help='open live animation window (default)')
    ap.add_argument('--no-show', action='store_true', help='do not open a window; useful for GIF export on servers')
    a = ap.parse_args()
    if not a.no_prompt:
        print('\nHAMR continuous WRITING animation (clean version, no readback)')
        prompts = [
            ('grain_size', 'Mean grain diameter (nm)'),
            ('grain_sigma', 'Grain-size spread (0-1)'),
            ('peak_temp', 'Peak laser temperature (K)'),
            ('laser_fwhm', 'Laser FWHM diameter (nm)'),
            ('field', 'Write field (T)'),
            ('write_speed', 'Write speed (nm/ns)'),
            ('bit_length', 'Bit length (nm)'),
            ('track_width', 'Track width (nm)'),
        ]
        for key, label in prompts:
            setattr(a, key, ask_float(label, getattr(a, key)))
    if min(a.grain_size, a.write_speed, a.bit_length, a.length, a.width, a.laser_fwhm, a.track_width) <= 0:
        ap.error('all size and speed settings must be > 0')
    if not 0 <= a.grain_sigma <= 1.0:
        ap.error('grain sigma must be within 0..1')
    if a.peak_temp < 300 or a.field < 0:
        ap.error('Tpeak must be >=300 K, field >=0')
    if a.frames < 8 or a.fps < 1:
        ap.error('frames >=8 and fps >=1 required')
    # A live Matplotlib window is the normal output, matching HAMR_writing(1).py.
    # File export is optional, not required to view the animation.
    if a.no_show and a.show:
        ap.error('choose either --show or --no-show')
    a.show = not a.no_show
    return a


def main(args=None, embed=False):
    a = args if args is not None else parse()
    rng = np.random.default_rng(a.seed)
    polys, centers, diam = build_grains(a, rng)
    if not len(centers):
        raise RuntimeError('No grains were generated; check geometry')

    x, y = centers.T
    n = len(x)
    tc = 690 + rng.normal(0, 10, n) + 6 * (diam - a.grain_size)
    activation_bias = rng.normal(0, 14, n)
    track_y = a.width / 2
    sigma = a.laser_fwhm / (2 * np.sqrt(2 * np.log(2)))
    offset = max(3.0, 0.30 * a.laser_fwhm)
    field_sigma = max(3.0, 0.22 * a.laser_fwhm)
    halftrack = a.track_width / 2
    # Start nearer the visible medium so the thermal spot appears more centered in the animation.
    start = -2.2 * sigma
    end = a.length + 2.2 * sigma + offset
    write_ns = (end - start) / a.write_speed
    times = np.linspace(0, write_ns + max(.6, 2 * sigma / a.write_speed), a.frames)
    dt = times[1] - times[0]
    nbits = int(np.ceil(a.length / a.bit_length))
    bits = np.where(np.arange(nbits) % 2 == 0, -1.0, 1.0)
    state = np.ones(n)

    temps, mags, lasers = [], [], []
    for t in times:
        laser = start + a.write_speed * t
        head = laser - offset
        temp = 300 + (a.peak_temp - 300) * np.exp(-0.5 * ((x - laser) / sigma) ** 2 - 0.5 * ((y - track_y) / sigma) ** 2)
        if t <= write_ns:
            head_envelope = np.exp(-0.5 * ((x - head) / field_sigma) ** 2) * np.exp(-0.5 * ((y - track_y) / max(halftrack, 1)) ** 8)
            bit_idx = np.clip(np.floor(x / a.bit_length).astype(int), 0, nbits - 1)
            desired = bits[bit_idx]
            hot = 1 / (1 + np.exp(-np.clip((temp - (tc - 60 + activation_bias)) / 21, -50, 50)))
            rate = 8.0 * np.tanh(a.field / .6) * head_envelope * hot
            prob = -np.expm1(-rate * dt)
            flips = (rng.random(n) < prob) & (state != desired)
            state[flips] = desired[flips]
        loss = 1 / (1 + np.exp(-np.clip((temp - (tc - 45)) / 23, -50, 50)))
        mz = state * (1 - .90 * loss)
        temps.append(temp.astype(np.float32))
        mags.append(mz.astype(np.float32))
        lasers.append(laser)

    temps = np.asarray(temps)
    mags = np.asarray(mags)

    # Non-yellow thermal colormap: dark navy -> purple -> magenta -> coral -> orange-red
    cmap_t = LinearSegmentedColormap.from_list(
        'thermal_no_yellow',
        ['#000000', '#380000', '#700000', '#aa2a00', '#e26200', '#ff9c1d', '#ffd455', '#ffff8f', '#ffffc7', '#ffffff']
    )
    cmap_m = LinearSegmentedColormap.from_list('mag_navy_white_coral', ['#0000FF', '#FFFFFF', '#FF0000'])

    fig, (axT, axM) = plt.subplots(2, 1, figsize=(10.8, 6.2), dpi=90, sharex=True, facecolor='#f5f7fb')
    # Symmetric margins so the drawing area appears visually centered.
    # Positions are set explicitly below to center each full plot + its colorbar.
    normT = Normalize(300, max(800, a.peak_temp))
    normM = Normalize(-1, 1)
    # Flat 2D rendering: one solid face per Voronoi grain (no facets or shading).
    pt = PolyCollection(
        polys,
        edgecolors='none',
        antialiased=False,
        facecolors=cmap_t(normT(temps[0]))
    )
    pm = PolyCollection(
        polys,
        edgecolors='none',
        antialiased=False,
        facecolors=cmap_m(normM(mags[0]))
    )
    # Fine grain-boundary outlines keep the individual Voronoi grains visible.
    edge_t = PolyCollection(polys, facecolors='none', edgecolors=(.10, .14, .20, .48),
                            linewidths=.28, antialiased=True)
    edge_m = PolyCollection(polys, facecolors='none', edgecolors=(.10, .14, .20, .43),
                            linewidths=.28, antialiased=True)
    axT.add_collection(pt)
    axM.add_collection(pm)
    axT.add_collection(edge_t)
    axM.add_collection(edge_m)

    for ax in (axT, axM):
        ax.set_xlim(0, a.length)
        ax.set_ylim(0, a.width)
        ax.set_aspect('equal')
        ax.set_ylabel('Cross-track (nm)', fontsize=10)
        ax.tick_params(labelsize=9, direction='in')
        ax.set_facecolor('#eef3f8')

    axT.set_title('TEMPERATURE  |  Moving laser spot', fontsize=12, loc='left', fontweight='bold')
    axM.set_title('MAGNETIZATION  |  $M_z/M_s$ (grain states)', fontsize=12, loc='left', fontweight='bold')
    axM.set_xlabel('Down-track position (nm)', fontsize=10)

    sm_t = plt.cm.ScalarMappable(norm=normT, cmap=cmap_t)
    sm_m = plt.cm.ScalarMappable(norm=normM, cmap=cmap_m)
    # Center the entire visual group, including colorbar and labels, on the canvas.
    # Both panels have identical left/right edges and equal colorbar placements.
    axT.set_position([0.225, 0.535, 0.50, 0.280])
    axM.set_position([0.225, 0.150, 0.50, 0.280])
    caxT = fig.add_axes([0.747, 0.535, 0.012, 0.280])
    caxM = fig.add_axes([0.747, 0.150, 0.012, 0.280])
    fig.colorbar(sm_t, cax=caxT, label='Temperature (K)')
    fig.colorbar(sm_m, cax=caxM, label='$M_z/M_s$')

    fig.text(.50, .994, 'HAMR writing process',
             ha='center', va='top', fontsize=15, fontweight='bold', color='#000000')
    metadata = fig.text(.50, .910,
                        f'Grain {a.grain_size:g} nm  |  Spread {a.grain_sigma:.2f}  |  '
                        f'Laser FWHM {a.laser_fwhm:g} nm  |  Peak {a.peak_temp:g} K  |  '
                        f'Field {a.field:g} T  |  Speed {a.write_speed:g} nm/ns',
                        ha='center', fontsize=9.5, color='#263d57')
    timer = fig.text(.5, .865, '', ha='center', fontsize=10, color='#263d57')

    def update(k):
        # Update each grain with a single flat color.
        pt.set_facecolors(cmap_t(normT(temps[k])))
        pm.set_facecolors(cmap_m(normM(mags[k])))
        timer.set_text(f'Time: {times[k]:.2f} ns')
        return pt, pm, timer

    ani = FuncAnimation(fig, update, frames=a.frames, interval=1000 / a.fps, blit=False, repeat=True)
    if embed:
        return fig, ani
    target = Path(a.output)
    # Export before entering the interactive event loop; this keeps the GUI figure alive.
    if a.gif or a.both:
        name = target.with_suffix('.gif')
        print('Saving animated GIF:', name, flush=True)
        ani.save(str(name), writer=PillowWriter(fps=a.fps))
    if a.mp4 or a.both:
        name = target.with_suffix('.mp4')
        print('Saving MP4:', name, flush=True)
        ani.save(str(name), writer=FFMpegWriter(fps=a.fps, bitrate=2200))
    if a.show:
        backend = plt.get_backend().lower()
        if 'agg' in backend and not any(k in backend for k in ('qt', 'tk', 'macosx', 'wx', 'gtk')):
            plt.close(fig)
            raise RuntimeError(
                f'Matplotlib backend is {plt.get_backend()}, which cannot open a window. '
                'On macOS run this from Terminal with a GUI Python/Matplotlib install; '
                'alternatively run with --no-show --gif to export an animation.'
            )
        print('Opening live animation window. Close the window to finish.', flush=True)
        plt.show(block=True)
    plt.close(fig)
    print(f'Done. {n} grains. Illustrative model only (not MARS/LLB output).')


if __name__ == '__main__':
    main()
