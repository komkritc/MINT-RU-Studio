#!/usr/bin/env python3
"""MINT RU - Studio - modern PyQt6 launcher for the 3 task apps.
[sidebar nav] [controls] [display]"""
import sys, platform, types, importlib.util
from pathlib import Path
import matplotlib
matplotlib.use("QtAgg")
import matplotlib.pyplot as plt
from PyQt6.QtCore import Qt, QProcess, QSettings
from PyQt6.QtGui import QPixmap, QImage, QPainter, QColor, QBrush
from PyQt6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QSlider,
    QPushButton, QProgressBar, QGraphicsView, QGraphicsScene, QComboBox, QFrame, QMessageBox, QSizePolicy, QStackedWidget,
    QScrollArea)

HERE = Path(__file__).resolve().parent
GRAIN = HERE / "Grain_structure"


def grain_preflight():
    """Return an error string if the Grain backend cannot run on this machine, else None."""
    import shutil, subprocess
    nl = chr(10)
    if platform.system() == "Windows":
        if not shutil.which("wsl"):
            return nl.join(["Grain Structure needs WSL (Windows Subsystem for Linux).",
                            "Install it from an admin terminal:  wsl --install",
                            "Then inside WSL:  sudo apt install python3 povray"])
        try:
            r = subprocess.run(["wsl", "--", "bash", "-c", "command -v python3 && command -v povray"],
                               capture_output=True, text=True, timeout=60, creationflags=0x08000000)
        except Exception as e:
            return f"Could not start WSL: {e}"
        if r.returncode != 0:
            return nl.join(["WSL is missing python3 and/or povray. Inside WSL run:",
                            "  sudo apt update && sudo apt install python3 povray"])
    else:
        import os
        extra = ["/opt/homebrew/bin", "/usr/local/bin"]
        if not shutil.which("povray", path=os.environ.get("PATH", "") + os.pathsep + os.pathsep.join(extra)):
            return nl.join(["POV-Ray is not installed.",
                            "macOS: brew install povray",
                            "Linux: sudo apt install povray"])
        if platform.system() == "Darwin" and platform.machine() != "arm64":
            return "The bundled VAMPIRE binaries are for Apple Silicon (M1/M2/M3...) Macs only."
    return None


QSS_T = """
* { font-family: "Segoe UI Variable", "Segoe UI", "SF Pro Text", "Helvetica Neue", sans-serif; }
QWidget#root { background: $bg; }
QFrame#nav { background: $nav; border-right: 1px solid $line; }
QLabel { color: $text; background: transparent; }
QFrame#logobadge { background: #ffffff; border: 1px solid $line; border-radius: 14px; }
QLabel#brand { font-size: 17px; font-weight: 700; }
QLabel#navcap { color: $muted; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
QPushButton#navbtn { text-align: left; padding: 10px 12px; border: none; border-radius: 9px;
    color: $text; font-size: 13px; background: transparent; }
QPushButton#navbtn:hover { background: $hover; }
QPushButton#navbtn:checked { background: #0a84ff; color: white; font-weight: 600; }
QFrame#card { background: $card; border: 1px solid $cardline; border-radius: 14px; }
QLabel#h1 { font-size: 20px; font-weight: 700; }
QLabel#sub, QLabel#status { color: $muted; font-size: 12px; }
QLabel#cap { color: $muted; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
QLabel#val { font-size: 13px; font-weight: 600; color: #0a84ff; }
QLabel#pct { font-size: 12px; font-weight: 700; }
QGraphicsView#plot { background: $card; border: 1px solid $cardline; border-radius: 14px; }
QSlider::groove:horizontal { height: 4px; background: $groove; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #0a84ff; border-radius: 2px; }
QSlider::handle:horizontal { background: $card; border: 1px solid $hline; width: 18px; height: 18px; margin: -8px 0; border-radius: 10px; }
QSlider::handle:horizontal:hover { border-color: #0a84ff; }
QComboBox { background: $card; border: 1px solid $line; border-radius: 8px; padding: 6px 10px; font-size: 13px; }
QComboBox QAbstractItemView { background: $card; selection-background-color: #0a84ff; selection-color: white; }
QPushButton#tool { background: $card; color: $text; border: 1px solid $line; border-radius: 7px; padding: 3px 10px; font-size: 12px; }
QPushButton#tool:hover { border-color: #0a84ff; color: #0a84ff; }
QPushButton#run { background: #0a84ff; color: white; border: none; border-radius: 10px; padding: 11px; font-size: 14px; font-weight: 700; }
QPushButton#run:hover { background: #0071e3; }
QPushButton#run:disabled { background: $disabled; }
QProgressBar { background: $track; border: none; border-radius: 6px; max-height: 12px; min-height: 12px; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #5ac8fa, stop:1 #0a84ff); border-radius: 6px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: $hline; border-radius: 3px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
"""

THEMES = {
    "light": dict(bg="#f2f2f7", nav="#e9e9ef", line="#d6d6dc", text="#1c1c1e", muted="#8e8e93",
                  hover="#dcdce3", cardline="#e0e0e6", faint="#aeaeb2", groove="#d8d8de",
                  hline="#c4c4ca", track="#dcdce2", disabled="#a8d0ff", card="#ffffff"),
    "dark": dict(bg="#1c1c1e", nav="#252528", line="#38383c", text="#f2f2f7", muted="#98989f",
                 hover="#333337", cardline="#38383c", faint="#636366", groove="#48484a",
                 hline="#636366", track="#3a3a3c", disabled="#1d4a7a", card="#2c2c2e"),
}


def build_qss(theme):
    from string import Template
    return Template(QSS_T).substitute(THEMES[theme])



def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(path).parent))
    spec.loader.exec_module(m)
    return m


class ZoomPlot(QGraphicsView):
    """Image view: wheel = zoom (at cursor), drag = pan, double-click = reset."""
    MIN, MAX = 1.0, 40.0   # zoom relative to fit-to-window

    def __init__(self):
        super().__init__()
        self.setObjectName("plot")
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._item = None
        self._zoom = 1.0
        self.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform | QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMinimumSize(260, 220)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._hint = self._scene.addText("Press Run to generate")
        self.set_bg("#ffffff", "#aeaeb2")

    def set_bg(self, bg, fg):
        self.setBackgroundBrush(QBrush(QColor(bg)))
        self._hint.setDefaultTextColor(QColor(fg))
        self._center_hint()

    def _center_hint(self):
        if self._item is None:
            r = self._hint.boundingRect()
            self._hint.setPos(-r.width() / 2, -r.height() / 2)
            self._scene.setSceneRect(-200, -100, 400, 200)

    def show_image(self, path):
        pm = QPixmap(str(path))
        if pm.isNull():
            return
        self._scene.clear()
        self._hint = None
        self._item = self._scene.addPixmap(pm)
        self._item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.setSceneRect(self._item.boundingRect())
        self.reset_zoom()

    def reset_zoom(self):
        self._zoom = 1.0
        if self._item is not None:
            self.resetTransform()
            self.fitInView(self._item, Qt.AspectRatioMode.KeepAspectRatio)

    def zoom_by(self, f):
        if self._item is None:
            return
        new = max(self.MIN, min(self.MAX, self._zoom * f))
        f = new / self._zoom
        if abs(f - 1) < 1e-6:
            return
        self._zoom = new
        self.scale(f, f)
        if self._zoom <= 1.0001:
            self.reset_zoom()

    def wheelEvent(self, e):
        self.zoom_by(1.2 if e.angleDelta().y() > 0 else 1 / 1.2)

    def mouseDoubleClickEvent(self, e):
        self.reset_zoom()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._item is not None and self._zoom <= 1.0001:
            self.fitInView(self._item, Qt.AspectRatioMode.KeepAspectRatio)


class Page(QWidget):
    """Controls on the left card, display area on the right."""
    title = ""
    subtitle = ""
    params = []  # (key, label, lo, hi, default, step, unit)

    def __init__(self):
        super().__init__()
        self.vals = {}
        h = QHBoxLayout(self)
        h.setContentsMargins(18, 18, 18, 18)
        h.setSpacing(16)

        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(300)
        c = QVBoxLayout(card)
        c.setContentsMargins(0, 0, 0, 18)
        c.setSpacing(0)
        head = QVBoxLayout()
        head.setContentsMargins(20, 20, 20, 8)
        t = QLabel(self.title)
        t.setObjectName("h1")
        s = QLabel(self.subtitle)
        s.setObjectName("sub")
        s.setWordWrap(True)
        head.addWidget(t)
        head.addWidget(s)
        c.addLayout(head)

        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        il = QVBoxLayout(inner)
        il.setContentsMargins(20, 8, 20, 8)
        il.setSpacing(12)
        for key, label, lo, hi, d, step, unit in self.params:
            row = QHBoxLayout()
            cap = QLabel(label.upper())
            cap.setObjectName("cap")
            v = QLabel()
            v.setObjectName("val")
            row.addWidget(cap, 1)
            row.addWidget(v)
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(0, int(round((hi - lo) / step)))
            sl.setValue(int(round((d - lo) / step)))

            def upd(i, key=key, lo=lo, step=step, unit=unit, v=v):
                x = round(lo + i * step, 6)
                self.vals[key] = x
                v.setText(f"{x:g} {unit}".strip())

            sl.valueChanged.connect(upd)
            upd(sl.value())
            box = QVBoxLayout()
            box.setSpacing(4)
            box.addLayout(row)
            box.addWidget(sl)
            il.addLayout(box)
        self.extra(il)
        il.addStretch()
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sc.setWidget(inner)
        c.addWidget(sc, 1)

        foot = QVBoxLayout()
        foot.setContentsMargins(20, 8, 20, 0)
        foot.setSpacing(8)
        self.btn = QPushButton("Run")
        self.btn.setObjectName("run")
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.clicked.connect(self.on_run)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        row = QHBoxLayout()
        self.status = QLabel("Ready")
        self.status.setObjectName("status")
        self.pct = QLabel("")
        self.pct.setObjectName("pct")
        row.addWidget(self.status, 1)
        row.addWidget(self.pct)
        foot.addWidget(self.btn)
        foot.addWidget(self.bar)
        foot.addLayout(row)
        c.addLayout(foot)

        self.display = QVBoxLayout()
        self.display.setContentsMargins(0, 0, 0, 0)
        h.addWidget(card)
        h.addLayout(self.display, 1)
        self.build_display()

    def extra(self, layout):
        pass

    def build_display(self):
        pass

    def on_run(self):
        self.set_busy(True)
        self.run()

    def set_busy(self, b):
        self.btn.setEnabled(not b)
        self.btn.setText("Running..." if b else "Run")

    def set_prog(self, v, msg=None):
        self.bar.setRange(0, 1000)
        self.bar.setValue(int(v * 10))
        self.pct.setText(f"{v:.0f}%")
        if msg:
            self.status.setText(msg)

    def indeterminate(self, on, msg=""):
        self.bar.setRange(0, 0 if on else 1000)
        self.status.setText(msg)
        if on:
            self.pct.setText("")


class GrainPage(Page):
    title = "Grain Structure"
    subtitle = "VAMPIRE Voronoi bit - 3D and top view"
    params = [("grain", "Grain diameter", 2, 15, 5, 0.5, "nm")]
    WIDTH, AA = 600, "0.3"  # fast preview

    def build_display(self):
        self.p3d, self.ptop = ZoomPlot(), ZoomPlot()
        self.proc = None
        self.buf = ""
        self.err = None
        row = QHBoxLayout()
        row.setSpacing(16)
        for ttl, p in (("3D VIEW", self.p3d), ("TOP VIEW", self.ptop)):
            col = QVBoxLayout()
            col.setSpacing(6)
            bar = QHBoxLayout()
            lab = QLabel(ttl)
            lab.setObjectName("cap")
            bar.addWidget(lab, 1)
            for txt, fn, tip in (("−", lambda _, p=p: p.zoom_by(1 / 1.4), "Zoom out"),
                                 ("+", lambda _, p=p: p.zoom_by(1.4), "Zoom in"),
                                 ("Reset zoom", lambda _, p=p: p.reset_zoom(), "Fit to window (or double-click)")):
                tb = QPushButton(txt)
                tb.setObjectName("tool")
                tb.setToolTip(tip)
                tb.setCursor(Qt.CursorShape.PointingHandCursor)
                tb.clicked.connect(fn)
                bar.addWidget(tb)
            col.addLayout(bar)
            col.addWidget(p, 1)
            row.addLayout(col, 1)
        self.display.addLayout(row)

    def run(self):
        pre = grain_preflight()
        if pre:
            self.set_busy(False)
            self.status.setText("Setup needed")
            QMessageBox.warning(self, "Setup needed", pre)
            return
        args = ["--grain", f"{self.vals['grain']:g}", "--width", str(self.WIDTH), "--aa", self.AA]
        self.set_prog(0, "Starting...")
        self.buf = ""
        self.err = None
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self.on_out)
        self.proc.finished.connect(self.on_done)
        self.proc.errorOccurred.connect(lambda e: self.on_done(-1, None) if self.proc and self.proc.state() == QProcess.ProcessState.NotRunning else None)
        self.proc.setWorkingDirectory(str(GRAIN))
        if platform.system() == "Windows":
            self.proc.start("wsl", ["--cd", str(GRAIN), "--", "python3", "grain_backend.py"] + args)
        else:
            self.proc.start(sys.executable, [str(GRAIN / "grain_backend.py")] + args)

    def on_out(self):
        self.buf += bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        *lines, self.buf = self.buf.split("\n")
        for l in lines:
            l = l.strip()
            if l.startswith("PROGRESS"):
                p = l.split(" ", 2)
                self.set_prog(float(p[1]), p[2] if len(p) > 2 else None)
            elif l.startswith("RESULT"):
                _, a, b = l.split()
                o = GRAIN / "gui_out"
                self.p3d.show_image(o / a)
                self.ptop.show_image(o / b)
            elif l.startswith("ERROR"):
                self.err = l[6:]

    def on_done(self, code, _):
        self.proc = None
        self.set_busy(False)
        if code != 0 or self.err:
            self.status.setText("Failed")
            QMessageBox.critical(self, "Error", self.err or f"Exit code {code}")


class AnimPage(Page):
    """Embeds a live matplotlib animation."""

    def build_display(self):
        self.holder = QFrame()
        self.holder.setObjectName("card")
        self.hl = QVBoxLayout(self.holder)
        self.hl.setContentsMargins(6, 6, 6, 6)
        self.hint = QLabel("Press Run to generate")
        self.hint.setObjectName("sub")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hl.addWidget(self.hint)
        self.display.addWidget(self.holder)
        self.fig = self.ani = self.canvas = None

    def clear(self):
        if self.ani is not None:
            try:
                self.ani.event_source.stop()
            except Exception:
                pass
        if self.canvas is not None:
            self.hl.removeWidget(self.canvas)
            self.canvas.setParent(None)
            self.canvas.deleteLater()
        if self.fig is not None:
            plt.close(self.fig)
        self.fig = self.ani = self.canvas = None

    def set_fig_theme(self, theme):
        self.cur_theme = theme
        if self.fig is None:
            return
        dark = theme == "dark"
        fg = "#f2f2f7" if dark else "#1c1c1e"
        self.fig.set_facecolor("#2c2c2e" if dark else "#ffffff")
        for t in self.fig.texts:
            t.set_color(fg)
        for ax in self.fig.axes:
            for ttl in (ax.title, ax._left_title, ax._right_title):
                ttl.set_color(fg)
            if len(self.fig.axes) and ax.get_xlim() != (0.0, 1.0) and ax.get_label() != "<colorbar>":
                ax.set_facecolor("#3a3a3c" if dark else "#eef3f8")
            ax.xaxis.label.set_color(fg)
            ax.yaxis.label.set_color(fg)
            ax.tick_params(colors=fg)
        self.fig.canvas.draw_idle()

    def run(self):
        self.clear()
        self.hint.hide()
        self.indeterminate(True, "Computing model...")
        QApplication.processEvents()
        try:
            self.fig, self.ani = self.make()
            self.canvas = self.fig.canvas
            self.hl.addWidget(self.canvas, 1)
            self.set_fig_theme(getattr(self, 'cur_theme', 'light'))
            self.indeterminate(False, "Playing live")
            self.set_prog(100)
        except Exception as e:
            self.indeterminate(False, "Failed")
            self.hint.show()
            QMessageBox.critical(self, "Error", str(e))
        self.set_busy(False)


class WritePage(AnimPage):
    title = "HAMR Writing"
    subtitle = "Continuous writing along a track (2D flat grains)"
    params = [("grain", "Grain size", 3, 15, 8, 0.5, "nm"),
              ("sigma", "Size spread", 0, 1, 0.18, 0.01, ""),
              ("peak", "Peak temperature", 400, 1000, 760, 10, "K"),
              ("fwhm", "Laser FWHM", 20, 100, 50, 1, "nm"),
              ("field", "Write field", 0, 2, 0.8, 0.05, "T"),
              ("speed", "Write speed", 5, 60, 20, 1, "nm/ns"),
              ("bit", "Bit length", 5, 60, 20, 1, "nm"),
              ("track", "Track width", 5, 60, 28, 1, "nm")]

    def make(self):
        m = load_module(HERE / "HAMR_write" / "HAMR_writing_2D_flat_grains.py", "hamr_write")
        v = self.vals
        a = types.SimpleNamespace(
            grain_size=v["grain"], grain_sigma=v["sigma"], peak_temp=v["peak"], field=v["field"],
            write_speed=v["speed"], bit_length=v["bit"], length=300., width=60.,
            laser_fwhm=v["fwhm"], track_width=v["track"], frames=72, fps=14, seed=123,
            output="x", gif=False, mp4=False, both=False, show=False, no_show=True)
        return m.main(a, embed=True)


class OneBitPage(AnimPage):
    title = "HAMR One-bit"
    subtitle = "Voronoi grains - temperature and switching"
    params = [("grain", "Grain diameter", 3, 5, 4, 0.1, "nm"),
              ("sigma", "Size spread", 0, 1, 0.15, 0.01, ""),
              ("peak", "Peak temperature", 400, 1000, 800, 10, "K"),
              ("field", "Write field", 0, 2, 1.0, 0.05, "T"),
              ("duration", "Write duration", 100, 1500, 600, 50, "ps")]

    def make(self):
        m = load_module(HERE / "HAMR_onebit" / "HAMR_onebit_write.py", "hamr_onebit")
        return m.main(dict(self.vals), embed=True)


class Win(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("MINT RU - Studio")
        self.resize(1500, 820)
        self.setMinimumSize(1100, 600)
        nav = QFrame()
        nav.setObjectName("nav")
        nav.setFixedWidth(230)
        n = QVBoxLayout(nav)
        n.setContentsMargins(14, 18, 14, 14)
        n.setSpacing(4)
        badge = QFrame()
        badge.setObjectName("logobadge")
        bl = QVBoxLayout(badge)
        bl.setContentsMargins(10, 8, 10, 8)
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lp = QPixmap(str(HERE / "mint_logo.png"))
        if not lp.isNull():
            lp = lp.copy(190, 135, 1507, 655)  # crop transparent/white margins
            logo.setPixmap(lp.scaledToWidth(176, Qt.TransformationMode.SmoothTransformation))
        bl.addWidget(logo)
        n.addWidget(badge)
        n.addSpacing(8)
        b = QLabel("MINT RU - Studio")
        b.setObjectName("brand")
        b.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n.addWidget(b)
        n.addSpacing(18)
        cap = QLabel("TASKS")
        cap.setObjectName("navcap")
        n.addWidget(cap)
        n.addSpacing(4)
        self.stack = QStackedWidget()
        self.btns = []
        for icon, name, page in (("\u25c8", "Grain Structure", GrainPage),
                                 ("\u224b", "HAMR Writing", WritePage),
                                 ("\u25a6", "HAMR One-bit", OneBitPage)):
            btn = QPushButton(f"{icon}   {name}")
            btn.setObjectName("navbtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            i = len(self.btns)
            btn.clicked.connect(lambda _, i=i: self.go(i))
            n.addWidget(btn)
            self.btns.append(btn)
            self.stack.addWidget(page())
        n.addStretch()
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("navbtn")
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_btn.clicked.connect(self.toggle_theme)
        n.addWidget(self.theme_btn)
        self.go(0)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(nav)
        root.addWidget(self.stack, 1)

    def apply_theme(self, theme):
        self.theme = theme
        QApplication.instance().setStyleSheet(build_qss(theme))
        self.theme_btn.setText("\u263e   Dark mode" if theme == "light" else "\u2600   Light mode")
        QSettings("MINT_RU", "Studio").setValue("theme", theme)
        bg = THEMES[theme]["card"]
        for i in range(self.stack.count()):
            pg = self.stack.widget(i)
            for nm in ("p3d", "ptop"):
                if hasattr(pg, nm):
                    getattr(pg, nm).set_bg(bg, THEMES[theme]["faint"])
        for i in range(self.stack.count()):
            pg = self.stack.widget(i)
            if hasattr(pg, "set_fig_theme"):
                pg.set_fig_theme(theme)

    def toggle_theme(self):
        self.apply_theme("dark" if self.theme == "light" else "light")

    def go(self, i):
        self.stack.setCurrentIndex(i)
        for j, b in enumerate(self.btns):
            b.setChecked(j == i)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = Win()
    saved = QSettings("MINT_RU", "Studio").value("theme", None)
    if saved not in THEMES:
        saved = "dark" if app.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
    w.apply_theme(saved)
    w.show()
    sys.exit(app.exec())
