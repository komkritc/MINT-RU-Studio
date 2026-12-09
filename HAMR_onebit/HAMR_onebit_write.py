# -*- coding: utf-8 -*-
"""
HAMR Booth Animation Demo - FAST fixed-count Voronoi version
รัน: python test_voronoi_grain_distribution_fast_fixedcount.py

แนวคิดเวอร์ชันนี้
- ใช้ Voronoi / tessellated grain structure คล้าย microstructure จริง
- ใช้ NumPy ล้วน ไม่ต้องติดตั้ง SciPy
- ใช้จำนวนเกรนคงที่ ไม่ถามจำนวนเกรนตอนรัน
- ปรับการคำนวณ Voronoi ให้เปิดภาพเร็วขึ้น
- ไม่มีช่องว่างสามเหลี่ยม เพราะเกรนแชร์ขอบกันเต็มพื้นที่
- grain size distribution (0-1) จะควบคุมความไม่สม่ำเสมอของเมล็ดเกรน
- ยังแสดง temperature map + Mz switching state พร้อมลูกศรแมกนีไทเซชันแบบ 3D-like ที่เพิ่มชั้นเงา/ไฮไลต์ให้เด่นขึ้น
- แสดง Write T และทำให้แม้สนามเขียนขนาดต่ำก็มีผลต่อการกลับทิศ
"""

import math
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.patches import Polygon
from matplotlib.collections import PatchCollection, PolyCollection


def ask_float(label, default):
    try:
        text = input(f"{label} [{default}]: ").strip()
    except EOFError:
        text = ""
    if text == "":
        return float(default)
    return float(text)


def logistic(z):
    z = np.clip(z, -60, 60)
    return 1.0 / (1.0 + np.exp(-z))


def tc_from_grain_size(grain_nm):
    x = np.array([3.0, 4.0, 5.0], dtype=float)
    y = np.array([660.0, 690.0, 700.0], dtype=float)
    grain_nm = np.asarray(grain_nm, dtype=float)
    return np.interp(np.clip(grain_nm, x.min(), x.max()), x, y)


def polygon_area(poly):
    x = poly[:, 0]
    y = poly[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def polygon_centroid(poly):
    x = poly[:, 0]
    y = poly[:, 1]
    a = np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))
    if abs(a) < 1e-12:
        return np.mean(poly, axis=0)
    factor = x * np.roll(y, -1) - np.roll(x, -1) * y
    cx = np.sum((x + np.roll(x, -1)) * factor) / (3.0 * a)
    cy = np.sum((y + np.roll(y, -1)) * factor) / (3.0 * a)
    return np.array([cx, cy])


def clip_polygon_to_box(poly, xmin, xmax, ymin, ymax):
    def clip_edge(points, inside, intersect):
        if len(points) == 0:
            return points
        out = []
        prev = points[-1]
        prev_in = inside(prev)
        for curr in points:
            curr_in = inside(curr)
            if curr_in:
                if not prev_in:
                    out.append(intersect(prev, curr))
                out.append(curr)
            elif prev_in:
                out.append(intersect(prev, curr))
            prev, prev_in = curr, curr_in
        return out

    pts = [np.array(p, dtype=float) for p in poly]

    pts = clip_edge(
        pts,
        lambda p: p[0] >= xmin,
        lambda p1, p2: np.array([xmin, p1[1] + (p2[1] - p1[1]) * (xmin - p1[0]) / (p2[0] - p1[0] + 1e-12)]),
    )
    pts = clip_edge(
        pts,
        lambda p: p[0] <= xmax,
        lambda p1, p2: np.array([xmax, p1[1] + (p2[1] - p1[1]) * (xmax - p1[0]) / (p2[0] - p1[0] + 1e-12)]),
    )
    pts = clip_edge(
        pts,
        lambda p: p[1] >= ymin,
        lambda p1, p2: np.array([p1[0] + (p2[0] - p1[0]) * (ymin - p1[1]) / (p2[1] - p1[1] + 1e-12), ymin]),
    )
    pts = clip_edge(
        pts,
        lambda p: p[1] <= ymax,
        lambda p1, p2: np.array([p1[0] + (p2[0] - p1[0]) * (ymax - p1[1]) / (p2[1] - p1[1] + 1e-12), ymax]),
    )
    if len(pts) == 0:
        return np.zeros((0, 2), dtype=float)
    return np.array(pts, dtype=float)



def clip_polygon_with_halfplane(poly, midpoint, normal):
    """
    Keep points p satisfying dot(p - midpoint, normal) <= 0.
    This is the half-plane closer to the current seed than to the other seed.
    """
    if len(poly) == 0:
        return poly

    out = []
    prev = poly[-1]
    prev_val = np.dot(prev - midpoint, normal)
    prev_in = prev_val <= 1e-12

    for curr in poly:
        curr_val = np.dot(curr - midpoint, normal)
        curr_in = curr_val <= 1e-12

        if curr_in != prev_in:
            direction = curr - prev
            denom = np.dot(direction, normal)
            if abs(denom) > 1e-14:
                t = -np.dot(prev - midpoint, normal) / denom
                t = np.clip(t, 0.0, 1.0)
                out.append(prev + t * direction)

        if curr_in:
            out.append(curr)

        prev = curr
        prev_in = curr_in

    if len(out) == 0:
        return np.zeros((0, 2), dtype=float)

    return np.asarray(out, dtype=float)


def bounded_voronoi_polygons(points, xmin, xmax, ymin, ymax, neighbor_count=18):
    """
    Fast pure-NumPy bounded Voronoi.

    Speed-up:
    - no 9x ghost-point duplication
    - each seed is clipped only against its nearest neighbours
    - padded seed rows/columns outside the visible frame keep edge cells regular
    """
    points = np.asarray(points, dtype=float)
    box = np.array([
        [xmin, ymin],
        [xmax, ymin],
        [xmax, ymax],
        [xmin, ymax],
    ], dtype=float)

    polygons = []
    n = len(points)
    k = min(max(6, int(neighbor_count)), max(1, n - 1))

    # Pairwise squared distance matrix is small for this fixed grain count
    # and much faster than clipping every grain against every other grain.
    delta = points[:, None, :] - points[None, :, :]
    dist2 = np.sum(delta * delta, axis=2)
    np.fill_diagonal(dist2, np.inf)
    nearest = np.argpartition(dist2, kth=k-1, axis=1)[:, :k]

    for i, pi in enumerate(points):
        poly = box.copy()
        for j in nearest[i]:
            pj = points[j]
            midpoint = 0.5 * (pi + pj)
            normal = pj - pi
            poly = clip_polygon_with_halfplane(poly, midpoint, normal)
            if len(poly) == 0:
                break
        polygons.append(poly)

    return polygons


def make_hex_seeds(nx=12, ny=14, radius=2.10, gap=0.10, pad=2):
    """
    Fixed visible density (12 x 14) with hidden padding around all four sides.
    The hidden seeds prevent stretched cells at the plot boundaries.
    """
    dx = math.sqrt(3.0) * radius + gap
    dy = 1.5 * radius + gap
    centers = []

    # Visible lattice is approximately i=0..nx-1, j=0..ny-1.
    # Extra rows/columns live outside the frame and are not shown directly.
    for j in range(-pad, ny + pad):
        xshift = 0.5 * dx if (j % 2) else 0.0
        for i in range(-pad, nx + pad):
            x = i * dx + xshift
            y = j * dy
            centers.append((x, y))

    return np.array(centers, dtype=float)


class HAMRVoronoiModel:
    def __init__(
        self,
        mean_grain_nm=4.0,
        grain_sigma_frac=0.0,
        peak_temp=800.0,
        write_field_t=1.0,
        write_duration_ps=600.0,
        seed=123,
    ):
        self.mean_grain_nm = float(np.clip(mean_grain_nm, 3.0, 5.0))
        self.grain_sigma_frac = float(np.clip(grain_sigma_frac, 0.0, 1.0))
        # Nominal Curie temperature corresponding to the selected mean grain size.
        # 3 nm -> 660 K, 4 nm -> 690 K, 5 nm -> 700 K (interpolated between points).
        self.nominal_tc_k = float(tc_from_grain_size(self.mean_grain_nm))
        self.peak_temp = float(peak_temp)
        self.field_t = max(0.0, float(write_field_t))
        self.pulse_ps = max(50.0, float(write_duration_ps))
        self.cooling_ps = self.pulse_ps
        self.end_ps = self.pulse_ps + self.cooling_ps
        self.rng = np.random.default_rng(seed)

        # Base visual grain radius for the dense Voronoi layout.
        # This must be defined before local_radius is calculated.
        self.visual_radius = 2.10

        self.xmin, self.xmax = -1.8, 45.0
        self.ymin, self.ymax = -3.6, 40.8

        self.seed_points = self._make_seed_points()
        raw_polygons = self._make_voronoi_polygons(self.seed_points)
        # Keep only polygons that intersect the visible frame.
        self.polygons = []
        kept_centers = []
        for idx, poly in enumerate(raw_polygons):
            if not self.render_seed_mask[idx]:
                continue
            clipped = clip_polygon_to_box(poly, self.xmin, self.xmax, self.ymin, self.ymax)
            if len(clipped) >= 3 and polygon_area(clipped) > 1e-6:
                self.polygons.append(clipped)
                kept_centers.append(polygon_centroid(clipped))
        self.n_grains = len(self.polygons)

        # use polygon centroids as arrow centers / grain centers
        self.centers = np.array(kept_centers, dtype=float)
        self.x = self.centers[:, 0]
        self.y = self.centers[:, 1]

        areas = np.array([polygon_area(poly) for poly in self.polygons], dtype=float)
        mean_area = np.mean(areas)
        if self.grain_sigma_frac <= 1e-12:
            eq_scale = np.ones(len(areas), dtype=float)
        else:
            eq_scale = np.sqrt(np.maximum(areas, 1e-9) / mean_area)

            # Amplify the area-derived grain-size spread so the requested
            # distribution is also reflected more clearly in the physics.
            spread_gain = 1.0 + 1.25 * (self.grain_sigma_frac ** 0.65)
            eq_scale = 1.0 + spread_gain * (eq_scale - 1.0)
            eq_scale = np.clip(eq_scale, 0.58, 1.55)

        self.local_grain_nm = self.mean_grain_nm * eq_scale
        # for arrow size only
        self.local_radius = self.visual_radius * np.clip(eq_scale, 0.75, 1.18)

        Lx = max(self.x.max() - self.x.min(), 1.0)
        Ly = max(self.y.max() - self.y.min(), 1.0)
        cx, cy = (self.x.min() + self.x.max()) / 2.0, (self.y.min() + self.y.max()) / 2.0
        rr2 = ((self.x - cx) / (Lx * 0.52)) ** 2 + ((self.y - cy) / (Ly * 0.52)) ** 2
        self.spatial = 0.82 + 0.18 * np.exp(-1.5 * rr2)
        self.spatial = self.spatial / np.max(self.spatial)

        self.local_tc = tc_from_grain_size(self.local_grain_nm) + self.rng.normal(0.0, 8.0, self.n_grains)
        self.tc_k = float(np.mean(self.local_tc))
        self.local_barrier = self.rng.normal(0.0, 16.0, self.n_grains)
        size_factor = (self.local_grain_nm - 3.0) / 2.0
        self.stability_shift = 35.0 * size_factor
        self.noise = 0.11 - 0.04 * size_factor

        # Write-field effect on switching.
        # Use a saturating response so even a small non-zero field influences reversal,
        # while large fields do not increase without bound.
        # Examples: 0.1 T -> noticeable effect, 0.5 T -> strong effect, 1.0 T -> near saturation.
        self.field_effect = np.tanh(self.field_t / 0.35)
        field_help = 70.0 * self.field_effect

        effective_temp = (
            self.peak_temp * self.spatial
            + field_help
            - self.stability_shift
            + self.local_barrier
        )
        threshold_temp = self.local_tc - 55.0
        p_switch_final = logistic((effective_temp - threshold_temp) / 25.0)
        if self.peak_temp >= 950:
            p_switch_final = np.ones_like(p_switch_final)
        grain_threshold = logistic(self.local_barrier / 17.0)
        self.final_switched = p_switch_final > grain_threshold
        self.final_sign = np.where(self.final_switched, -1.0, 1.0)

        self.chirality = self.rng.choice([-1.0, 1.0], size=self.n_grains)
        self.phase = self.rng.uniform(0.0, 2.0 * np.pi, size=self.n_grains)
        # Weaker write field delays the reversal and makes it less abrupt.
        # A small field still has an effect because field_effect > 0 for any field_t > 0.
        weak_field_delay = 85.0 * (1.0 - self.field_effect)
        self.switch_delay = self.rng.normal(0.0, 22.0, size=self.n_grains) + weak_field_delay
        self.switch_width_ps = 28.0 + 24.0 * (1.0 - self.field_effect)
        self.jitter_gain = self.rng.uniform(0.85, 1.20, size=self.n_grains)

    def _make_seed_points(self):
        base = make_hex_seeds(nx=12, ny=14, radius=self.visual_radius, gap=0.10, pad=2)
        # Render only the original 12 x 14 grain field. Padding points are used
        # only as hidden neighbours so the boundary cells keep a normal shape.
        self.render_seed_mask = (
            (base[:, 0] >= -0.5) & (base[:, 0] <= 44.5) &
            (base[:, 1] >= -3.3) & (base[:, 1] <= 40.5)
        )
        if self.grain_sigma_frac <= 1e-12:
            return base

        pts = base.copy()

        # Make the visual effect of grain-size distribution much clearer.
        # A nonlinear gain gives useful separation already around sigma = 0.10-0.30,
        # while still keeping sigma = 0 perfectly ordered.
        visual_strength = min(1.60, 2.00 * (self.grain_sigma_frac ** 0.80))
        jitter_x = 0.55 * visual_strength
        jitter_y = 0.50 * visual_strength

        pts[:, 0] += self.rng.normal(0.0, jitter_x, len(pts))
        pts[:, 1] += self.rng.normal(0.0, jitter_y, len(pts))

        # Keep padded seeds outside the visible frame; only limit extreme jitter very lightly.
        pts[:, 0] = np.clip(pts[:, 0], self.xmin - 10.0, self.xmax + 10.0)
        pts[:, 1] = np.clip(pts[:, 1], self.ymin - 10.0, self.ymax + 10.0)
        # No Lloyd relaxation here: the padded lattice already keeps the boundary stable,
        # and skipping this second Voronoi construction makes startup much faster.
        return pts

    def _make_voronoi_polygons(self, points):
        return bounded_voronoi_polygons(
            points,
            self.xmin,
            self.xmax,
            self.ymin,
            self.ymax,
            neighbor_count=18,
        )

    def temperature(self, t_ps):
        base = 300.0
        t_ps = np.asarray(t_ps)
        ramp_up = np.clip(t_ps / self.pulse_ps, 0.0, 1.0)
        ramp_down = np.clip(1.0 - (t_ps - self.pulse_ps) / self.cooling_ps, 0.0, 1.0)
        time_factor = np.where(t_ps <= self.pulse_ps, ramp_up, ramp_down)
        temp = base + (self.peak_temp - base) * time_factor * self.spatial
        return np.clip(temp, 300.0, max(1000.0, self.peak_temp + 20.0))

    def center_temperature(self, t_ps):
        return float(np.max(self.temperature(t_ps)))

    def thermal_loss(self, t_ps):
        temp = self.temperature(t_ps)
        return logistic((temp - (self.local_tc - 65.0)) / 27.0)

    def mz(self, t_ps):
        thermal_loss = self.thermal_loss(t_ps)
        mz_abs = 1.0 - 0.85 * thermal_loss
        switch_center = self.pulse_ps + 0.15 * self.cooling_ps
        field_delay = 85.0 * (1.0 - self.field_effect)
        field_width = 45.0 + 30.0 * (1.0 - self.field_effect)
        switch_progress = logistic((t_ps - (switch_center + field_delay)) / field_width)
        sign_smooth = (1.0 - switch_progress) * 1.0 + switch_progress * self.final_sign
        fluctuation = self.noise * thermal_loss * np.sin(0.020 * t_ps + 0.7 * self.x + 0.3 * self.y)
        mz = sign_smooth * mz_abs + fluctuation
        recool = logistic((t_ps - (switch_center + 140.0)) / 60.0)
        mz = (1.0 - recool) * mz + recool * self.final_sign
        return np.clip(mz, -1.0, 1.0)

    def magnetization_vector_state(self, t_ps):
        thermal_loss = self.thermal_loss(t_ps)
        mz_now = self.mz(t_ps)
        switch_center = self.pulse_ps + 0.15 * self.cooling_ps
        local_switch_center = switch_center + self.switch_delay
        switch_progress = logistic((t_ps - local_switch_center) / self.switch_width_ps)
        switch_progress = switch_progress * self.final_switched.astype(float)
        theta_base = np.pi * switch_progress
        hot_factor = thermal_loss * (1.0 - 0.25 * np.abs(mz_now))
        jitter_angle = 0.55 * hot_factor * self.jitter_gain * np.sin(0.11 * t_ps + self.phase + 0.18 * self.x - 0.12 * self.y)
        phi_side = self.chirality * (0.16 + 0.84 * np.sin(theta_base) ** 2) * hot_factor * np.cos(0.15 * t_ps + 1.4 * self.phase)
        theta = np.clip(theta_base + jitter_angle, 0.0, np.pi)
        mag_len = 1.0 - 0.42 * thermal_loss
        recool = logistic((t_ps - (switch_center + 135.0)) / 55.0)
        mag_len = (1.0 - recool) * mag_len + recool * 1.0
        proj_z = np.cos(theta)
        proj_x = self.chirality * np.sin(theta) + phi_side
        norm = np.sqrt(proj_x**2 + proj_z**2)
        proj_x = proj_x / np.maximum(norm, 1e-9)
        proj_z = proj_z / np.maximum(norm, 1e-9)
        base_arrow = self.local_radius * 0.72
        u = base_arrow * mag_len * proj_x
        v = base_arrow * mag_len * proj_z
        return mz_now, u, v, mag_len, thermal_loss

    def frame(self, t_ps):
        return self.temperature(t_ps), self.mz(t_ps)


def make_collection(ax, model, values, title, cmap, vmin, vmax):
    patches = [Polygon(poly, closed=True) for poly in model.polygons]
    pc = PatchCollection(patches, cmap=cmap, edgecolor="white", linewidth=0.95)
    pc.set_array(np.asarray(values))
    pc.set_clim(vmin, vmax)
    ax.add_collection(pc)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=16, pad=10)
    ax.tick_params(direction="in", top=True, right=True, labelsize=12)
    ax.set_xticks([0, 5, 10, 15, 20, 25, 30, 35, 40])
    ax.set_yticks([0, 20, 40])
    ax.set_xlim(model.xmin, model.xmax)
    ax.set_ylim(model.ymin, model.ymax)
    return pc


def build_arrow_polygon(cx, cy, ux, uy, length_scale=1.0, width_scale=1.0, offset=(0.0, 0.0)):
    """
    Build a stylized arrow polygon centered at (cx, cy), pointing along (ux, uy).
    The shape is designed to look more 3D when several layers are stacked.
    """
    vx = float(ux) * float(length_scale)
    vy = float(uy) * float(length_scale)
    L = math.hypot(vx, vy)
    if L < 1e-9:
        return np.array([[cx, cy], [cx, cy], [cx, cy]], dtype=float)

    dx = vx / L
    dy = vy / L
    px = -dy
    py = dx

    # proportions for a chunkier, more 3D-looking arrow
    shaft_half = 0.13 * L * width_scale
    head_half = 0.29 * L * width_scale
    tail_back = 0.46 * L
    head_base = 0.05 * L
    tip_front = 0.52 * L

    # centerline anchor points
    x_tail = cx - dx * tail_back + offset[0]
    y_tail = cy - dy * tail_back + offset[1]
    x_head = cx + dx * head_base + offset[0]
    y_head = cy + dy * head_base + offset[1]
    x_tip = cx + dx * tip_front + offset[0]
    y_tip = cy + dy * tip_front + offset[1]

    pts = np.array([
        [x_tail + px * shaft_half, y_tail + py * shaft_half],
        [x_tail - px * shaft_half, y_tail - py * shaft_half],
        [x_head - px * shaft_half, y_head - py * shaft_half],
        [x_head - px * head_half,  y_head - py * head_half],
        [x_tip,                    y_tip],
        [x_head + px * head_half,  y_head + py * head_half],
        [x_head + px * shaft_half, y_head + py * shaft_half],
    ], dtype=float)
    return pts


def build_arrow_polygons(xs, ys, us, vs, length_scale=1.0, width_scale=1.0, offset=(0.0, 0.0)):
    polys = []
    for cx, cy, ux, uy in zip(xs, ys, us, vs):
        polys.append(
            build_arrow_polygon(
                cx, cy, ux, uy,
                length_scale=length_scale,
                width_scale=width_scale,
                offset=offset,
            )
        )
    return polys

def main(params=None, embed=False):
    if params is None:
        mean_grain_nm = ask_float("Mean grain diameter (nm)", 4.0)
        grain_sigma_frac = ask_float("Grain size sigma (0-1)", 0.15)
        peak_temp = ask_float("Peak temperature (K)", 800.0)
        write_field_t = ask_float("Write field strength (T)", 1.0)
        write_duration_ps = ask_float("Write duration (ps)", 600.0)
    else:
        mean_grain_nm = params["grain"]; grain_sigma_frac = params["sigma"]
        peak_temp = params["peak"]; write_field_t = params["field"]
        write_duration_ps = params["duration"]

    model = HAMRVoronoiModel(
        mean_grain_nm=mean_grain_nm,
        grain_sigma_frac=grain_sigma_frac,
        peak_temp=peak_temp,
        write_field_t=write_field_t,
        write_duration_ps=write_duration_ps,
    )

    # Nominal Curie temperature corresponding to the selected mean grain size.
    # This is the value shown in the header; individual grains can still have local Tc variation.
    tc_nominal = float(tc_from_grain_size(model.mean_grain_nm))

    print(
        f"Visual grain spread: min={model.local_grain_nm.min():.2f} nm, "
        f"max={model.local_grain_nm.max():.2f} nm, "
        f"std={model.local_grain_nm.std():.2f} nm"
    )

    times = np.linspace(0.0, model.end_ps, 121)
    temp0, mz0 = model.frame(times[0])

    fig = plt.figure(figsize=(16.8, 8.0), dpi=100)
    gs = fig.add_gridspec(1, 2, wspace=0.18)
    axes = [fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])]
    title = fig.suptitle("HAMR writing process", fontsize=19, y=0.975)
    header_text = fig.text(0.5, 0.87, "", ha="center", va="center", fontsize=13)

    pc_temp = make_collection(axes[0], model, temp0, "Temperature map", "afmhot", 300.0, max(760.0, peak_temp + 20.0))
    cbar1 = fig.colorbar(pc_temp, ax=axes[0], fraction=0.046, pad=0.02)
    cbar1.set_ticks([300, 400, 500, 600, 700, int(max(800, peak_temp))])
    cbar1.ax.tick_params(labelsize=12)
    temp_bar_line = cbar1.ax.axhline(float(np.max(temp0)), color="deepskyblue", linewidth=3.0, zorder=10)
    temp_bar_text = cbar1.ax.text(
        1.48, float(np.max(temp0)), f"{float(np.max(temp0)):.0f} K",
        transform=cbar1.ax.get_yaxis_transform(), ha="left", va="center",
        fontsize=11.5, fontweight="bold", color="deepskyblue",
        bbox=dict(boxstyle="round,pad=0.16", facecolor="white", edgecolor="deepskyblue", alpha=0.95),
        clip_on=False, zorder=11,
    )

    pc_mz = make_collection(axes[1], model, mz0, "M$_z$ switching state", "bwr_r", -1.0, 1.0)
    cbar2 = fig.colorbar(pc_mz, ax=axes[1], fraction=0.046, pad=0.02)
    cbar2.set_ticks([-1, -0.5, 0, 0.5, 1])
    cbar2.set_ticklabels(["-1", "-0.5", "0", "0.5", "1"])
    cbar2.ax.tick_params(labelsize=12)
    _, u0, v0, _, _ = model.magnetization_vector_state(times[0])
    shadow_arrows = PolyCollection(
        build_arrow_polygons(model.x, model.y, u0, v0,
                             length_scale=1.10, width_scale=1.16, offset=(0.18, -0.18)),
        facecolors=(0.08, 0.08, 0.08, 0.28),
        edgecolors="none",
        zorder=4,
    )
    side_arrows = PolyCollection(
        build_arrow_polygons(model.x, model.y, u0, v0,
                             length_scale=1.08, width_scale=1.12, offset=(0.08, -0.08)),
        facecolors=(0.56, 0.56, 0.56, 0.96),
        edgecolors="none",
        zorder=5,
    )
    bevel_arrows = PolyCollection(
        build_arrow_polygons(model.x, model.y, u0, v0,
                             length_scale=1.04, width_scale=1.07, offset=(0.035, -0.035)),
        facecolors=(0.80, 0.80, 0.80, 0.98),
        edgecolors="none",
        zorder=6,
    )
    body_arrows = PolyCollection(
        build_arrow_polygons(model.x, model.y, u0, v0,
                             length_scale=1.00, width_scale=1.00, offset=(0.00, 0.00)),
        facecolors=(0.96, 0.96, 0.96, 0.99),
        edgecolors=(0.86, 0.86, 0.86, 0.65),
        linewidths=0.30,
        zorder=7,
    )
    face_highlight_arrows = PolyCollection(
        build_arrow_polygons(model.x, model.y, 0.93 * u0, 0.93 * v0,
                             length_scale=0.95, width_scale=0.72, offset=(-0.045, 0.055)),
        facecolors=(1.00, 1.00, 1.00, 0.62),
        edgecolors="none",
        zorder=8,
    )
    specular_arrows = PolyCollection(
        build_arrow_polygons(model.x, model.y, 0.78 * u0, 0.78 * v0,
                             length_scale=0.74, width_scale=0.28, offset=(-0.11, 0.14)),
        facecolors=(1.00, 1.00, 1.00, 0.88),
        edgecolors="none",
        zorder=9,
    )

    axes[1].add_collection(shadow_arrows)
    axes[1].add_collection(side_arrows)
    axes[1].add_collection(bevel_arrows)
    axes[1].add_collection(body_arrows)
    axes[1].add_collection(face_highlight_arrows)
    axes[1].add_collection(specular_arrows)

    temp_curve = np.array([model.center_temperature(t) for t in times])
    fig.subplots_adjust(left=0.05, right=0.96, bottom=0.08, top=0.82)

    def update(frame_index):
        t = times[frame_index]
        temp, mz = model.frame(t)
        current_t = model.center_temperature(t)
        pc_temp.set_array(temp)
        pc_mz.set_array(mz)
        _, u, v, _, _ = model.magnetization_vector_state(t)
        shadow_arrows.set_verts(
            build_arrow_polygons(model.x, model.y, u, v,
                                 length_scale=1.10, width_scale=1.16, offset=(0.18, -0.18))
        )
        side_arrows.set_verts(
            build_arrow_polygons(model.x, model.y, u, v,
                                 length_scale=1.08, width_scale=1.12, offset=(0.08, -0.08))
        )
        bevel_arrows.set_verts(
            build_arrow_polygons(model.x, model.y, u, v,
                                 length_scale=1.04, width_scale=1.07, offset=(0.035, -0.035))
        )
        body_arrows.set_verts(
            build_arrow_polygons(model.x, model.y, u, v,
                                 length_scale=1.00, width_scale=1.00, offset=(0.00, 0.00))
        )
        face_highlight_arrows.set_verts(
            build_arrow_polygons(model.x, model.y, 0.93 * u, 0.93 * v,
                                 length_scale=0.95, width_scale=0.72, offset=(-0.045, 0.055))
        )
        specular_arrows.set_verts(
            build_arrow_polygons(model.x, model.y, 0.78 * u, 0.78 * v,
                                 length_scale=0.74, width_scale=0.28, offset=(-0.11, 0.14))
        )
        temp_bar_line.set_ydata([current_t, current_t])
        temp_bar_text.set_position((1.48, current_t))
        temp_bar_text.set_text(f"{current_t:.0f} K")
        header_text.set_text(
            f"Time = {t:.0f} ps   |   Grain size = {model.mean_grain_nm:.2f} nm   |   "
            f"Tc = {model.nominal_tc_k:.0f} K   |   Write T = {model.peak_temp:.0f} K   |   "
            f"Std.grain = {model.grain_sigma_frac:.2f}   |   Write field = {model.field_t:.2f} T   |   "
            f"Write duration = {model.pulse_ps:.0f} ps"
        )
        return (
            pc_temp, pc_mz, shadow_arrows, side_arrows, bevel_arrows, body_arrows, face_highlight_arrows, specular_arrows,
            title, header_text, temp_bar_line, temp_bar_text,
        )

    # Keep the LAST frame visible before restarting the animation.
    # Repeating the last frame works reliably across Matplotlib GUI backends.
    FRAME_INTERVAL_MS = 70
    HOLD_LAST_FRAME_MS = 3000  # 3000 = 3 seconds; change as desired
    hold_frames = max(1, round(HOLD_LAST_FRAME_MS / FRAME_INTERVAL_MS))
    animation_frames = list(range(len(times))) + [len(times) - 1] * hold_frames
    ani = FuncAnimation(
        fig, update, frames=animation_frames, interval=FRAME_INTERVAL_MS,
        blit=False, repeat=True, repeat_delay=0
    )
    if embed:
        return fig, ani
    print("Opening animation...")
    plt.show()
    return ani


if __name__ == "__main__":
    main()
