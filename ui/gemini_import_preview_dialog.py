"""
Live import-preview dialog + import workflow for Gemini CAD files.

Public API
----------
GeminiImportPreviewDialog(result, parent=None)   QDialog
run_gemini_import(main_window)                   full File->Import workflow
install_gemini_import_menu(main_window)          adds File > Import > Gemini CAD Files...

The workflow lives here so that ``main.py`` needs only a one-line hook.
Project integration (undo / canvas refresh / auto-arrange) is done through
signature-aware adapters because the host method signatures are discovered at
run time rather than assumed.
"""
from __future__ import annotations

import inspect
import math
import os
from typing import Any, Callable, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QAction, QBrush, QColor, QImage, QPainter, QPen,
                           QPixmap, QPolygonF)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGraphicsItem, QGraphicsScene,
                               QGraphicsSimpleTextItem, QGraphicsView,
                               QGroupBox, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton,
                               QSizePolicy, QSplitter, QTextEdit, QVBoxLayout,
                               QWidget)

from persistence.gemini_gem_importer import (GeminiImportError, ImportResult,
                                             build_pattern_pieces,
                                             import_gemini_file,
                                             piece_polygon_transformed)

UNITS = (("mm  \u2014  1.0x", 1.0), ("cm  \u2014  10.0x", 10.0), ("inch  \u2014  25.4x", 25.4))
CONF_ICON = {"high": "\u25CF high", "medium": "\u25D0 medium", "low": "\u25CB low",
             "approximate": "\u2248 approximate", "unknown": "? unknown"}


def _piece_color(i: int) -> QColor:
    return QColor.fromHsv((i * 47) % 360, 170, 215)


class _AspectLabel(QLabel):
    """QLabel that keeps its pixmap scaled to the available size (aspect kept)."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._pix: Optional[QPixmap] = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(160, 130)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_source(self, pix: Optional[QPixmap], placeholder: str = "") -> None:
        self._pix = pix if pix is not None and not pix.isNull() else None
        if self._pix is None:
            self.setPixmap(QPixmap())
            self.setText(placeholder)
        else:
            self.setText("")
            self._rescale()

    def _rescale(self) -> None:
        if self._pix is not None:
            self.setPixmap(self._pix.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._rescale()


class _ZoomView(QGraphicsView):
    """Wheel zoom + drag pan."""

    def __init__(self, scene: QGraphicsScene, parent: Optional[QWidget] = None):
        super().__init__(scene, parent)
        self.user_zoomed = False
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setMinimumHeight(220)

    def wheelEvent(self, e) -> None:  # noqa: N802
        f = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        self.user_zoomed = True
        self.scale(f, f)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        if not self.user_zoomed:
            self.fit_all()

    def fit_all(self) -> None:
        r = self.scene().itemsBoundingRect()
        if r.isNull():
            return
        m = max(r.width(), r.height()) * 0.05 + 1
        self.fitInView(r.adjusted(-m, -m, m, m), Qt.AspectRatioMode.KeepAspectRatio)


class GeminiImportPreviewDialog(QDialog):
    """Inspect, select and scale pieces extracted from a Gemini archive."""

    def __init__(self, first, second=None):
        super().__init__(second if isinstance(first, (str, os.PathLike)) else (first if isinstance(second, (str, os.PathLike)) else second))
        if isinstance(first, (str, os.PathLike)):
            result = import_gemini_file(str(first))
        elif isinstance(second, (str, os.PathLike)):
            result = import_gemini_file(str(second))
        else:
            result = first
        self.result = result
        self.setWindowTitle("Import Gemini CAD \u2014 Preview")
        self.resize(1180, 760)
        self._build_ui()
        self._populate()
        self._refresh()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        split = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(split, 1)

        # ---------------- left panel
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 6, 0)

        prof = QGroupBox("File profile")
        pf = QFormLayout(prof)
        self.lbl_file = QLabel(os.path.basename(self.result.path))
        self.lbl_file.setToolTip(self.result.path)
        self.lbl_fmt = QLabel("." + self.result.fmt.upper())
        self.lbl_entries = QLabel(str(len(self.result.entries)))
        self.lbl_count = QLabel(str(len(self.result.pieces)))
        self.lbl_status = QLabel(self.result.status)
        self.lbl_status.setWordWrap(True)
        for k, w in (("File", self.lbl_file), ("Format", self.lbl_fmt),
                     ("Archive entries", self.lbl_entries),
                     ("Pieces detected", self.lbl_count), ("Status", self.lbl_status)):
            pf.addRow(k + ":", w)
        lv.addWidget(prof)

        sc = QGroupBox("Units, scale and options")
        sf = QFormLayout(sc)
        self.cmb_unit = QComboBox()
        for label, f in UNITS:
            self.cmb_unit.addItem(label, f)
        self.spn_scale = QDoubleSpinBox()
        self.spn_scale.setRange(0.05, 50.0)
        self.spn_scale.setDecimals(2)
        self.spn_scale.setSingleStep(0.05)
        self.spn_scale.setValue(1.0)
        self.spn_scale.setSuffix(" x")
        self.lbl_eff = QLabel()
        self.chk_flip = QCheckBox("Flip Y (CAD Y-up \u2192 screen Y-down)")
        self.chk_flip.setChecked(True)
        self.chk_mirror = QCheckBox("Restore full piece for symmetric (half) patterns")
        self.chk_mirror.setChecked(True)
        self.cmb_curve = QComboBox()
        self.cmb_curve.addItem("Curves: flattened polyline (safe)", "flatten")
        self.cmb_curve.addItem("Curves: Bezier control points", "bezier")
        sf.addRow("Unit:", self.cmb_unit)
        sf.addRow("Custom scale:", self.spn_scale)
        sf.addRow("Effective scale:", self.lbl_eff)
        sf.addRow(self.chk_flip)
        sf.addRow(self.chk_mirror)
        sf.addRow(self.cmb_curve)
        lv.addWidget(sc)

        pg = QGroupBox("Pattern pieces")
        pv = QVBoxLayout(pg)
        row = QHBoxLayout()
        b_all, b_none = QPushButton("Select all"), QPushButton("Deselect all")
        row.addWidget(b_all)
        row.addWidget(b_none)
        row.addStretch(1)
        pv.addLayout(row)
        self.lst = QListWidget()
        pv.addWidget(self.lst, 1)
        lv.addWidget(pg, 2)

        tg = QGroupBox("Technical information")
        tv = QVBoxLayout(tg)
        self.txt = QTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setMinimumHeight(110)
        tv.addWidget(self.txt)
        lv.addWidget(tg, 1)
        split.addWidget(left)

        # ---------------- right panel
        right = QSplitter(Qt.Orientation.Vertical)
        self.grp_thumb = QGroupBox()
        gv = QVBoxLayout(self.grp_thumb)
        self.lbl_thumb = _AspectLabel()
        gv.addWidget(self.lbl_thumb)
        right.addWidget(self.grp_thumb)

        pvw = QGroupBox("Vector preview  (wheel = zoom, drag = pan)")
        vv = QVBoxLayout(pvw)
        top = QHBoxLayout()
        self.lbl_approx = QLabel("\u26A0 Approximate geometry traced from thumbnail "
                                 "\u2014 not CAD-grade (dashed outlines)")
        self.lbl_approx.setStyleSheet("color: #b36b00; font-weight: 600;")
        self.lbl_approx.setVisible(False)
        b_fit = QPushButton("Fit")
        top.addWidget(self.lbl_approx, 1)
        top.addWidget(b_fit)
        vv.addLayout(top)
        self.scene = QGraphicsScene(self)
        self.view = _ZoomView(self.scene)
        vv.addWidget(self.view, 1)
        right.addWidget(pvw)
        right.setStretchFactor(0, 1)
        right.setStretchFactor(1, 3)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([400, 780])

        self.buttons = QDialogButtonBox()
        self.btn_ok = self.buttons.addButton("Import selected", QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        root.addWidget(self.buttons)

        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        b_all.clicked.connect(lambda: self._set_all(True))
        b_none.clicked.connect(lambda: self._set_all(False))
        b_fit.clicked.connect(self._fit)
        self.lst.itemChanged.connect(lambda *_: self._refresh())
        self.cmb_unit.currentIndexChanged.connect(lambda *_: self._refresh())
        self.spn_scale.valueChanged.connect(lambda *_: self._refresh())
        self.chk_flip.toggled.connect(lambda *_: self._refresh())
        self.chk_mirror.toggled.connect(lambda *_: self._refresh())
        self.cmb_curve.currentIndexChanged.connect(lambda *_: self._refresh())

    def _populate(self) -> None:
        self.lst.blockSignals(True)
        for p in self.result.pieces:
            it = QListWidgetItem(p.name)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.lst.addItem(it)
        self.lst.blockSignals(False)
        self.chk_mirror.setEnabled(any(p.symmetric and p.source == "binary"
                                       for p in self.result.pieces))
        extra = []
        if self.result.warnings:
            extra += ["", "WARNINGS:"] + [f"  - {w}" for w in self.result.warnings]
        if self.result.failed:
            extra += ["", "NOT IMPORTED:"] + [f"  - {f}" for f in self.result.failed]
        conf = ["", "EXTRACTION CONFIDENCE:"]
        for p in self.result.pieces:
            conf.append(f"  {p.name}: {CONF_ICON.get(p.confidence, p.confidence)}"
                        + (f"  ({'; '.join(p.notes)})" if p.notes else ""))
        self.txt.setPlainText("\n".join([self.result.tech_text] + conf + extra))
        self.grp_thumb.setTitle("Original thumbnail" if self.result.thumbnail
                                else "Generated vector preview (no thumbnail in .gem)")
        self._thumb_pix: Optional[QPixmap] = None
        if self.result.thumbnail:
            pm = QPixmap()
            if pm.loadFromData(self.result.thumbnail):
                self._thumb_pix = pm
            else:
                self.result.warnings.append("thumbnail.png could not be displayed.")

    # --------------------------------------------------------- accessors
    def effective_scale(self) -> float:
        return float(self.cmb_unit.currentData()) * float(self.spn_scale.value())

    def selected_indices(self) -> List[int]:
        return [i for i in range(self.lst.count())
                if self.lst.item(i).checkState() == Qt.CheckState.Checked]

    def options(self) -> dict:
        return dict(scale=self.effective_scale(), flip_y=self.chk_flip.isChecked(),
                    mirror=self.chk_mirror.isChecked(),
                    curve_mode=self.cmb_curve.currentData())

    # ----------------------------------------------------------- updates
    def _set_all(self, on: bool) -> None:
        self.lst.blockSignals(True)
        for i in range(self.lst.count()):
            self.lst.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.lst.blockSignals(False)
        self._refresh()

    def _fit(self) -> None:
        self.view.user_zoomed = False
        self.view.fit_all()

    def _polys(self) -> List[Tuple[int, List[Tuple[float, float]]]]:
        o = self.options()
        out = []
        for i, p in enumerate(self.result.pieces):
            try:
                out.append((i, piece_polygon_transformed(p, o["scale"], o["flip_y"], o["mirror"])))
            except Exception:  # noqa: BLE001 - one bad piece must not kill the preview
                out.append((i, []))
        return out

    def _refresh(self) -> None:
        o = self.options()
        self.lbl_eff.setText(f"{o['scale']:.3f} \u00d7 source units (mm)")
        polys = self._polys()
        # list texts: dimensions in cm, after scale/mirror/flip (same transform as import)
        self.lst.blockSignals(True)
        for i, poly in polys:
            p = self.result.pieces[i]
            if poly:
                w = (max(q[0] for q in poly) - min(q[0] for q in poly)) / 10.0
                h = (max(q[1] for q in poly) - min(q[1] for q in poly)) / 10.0
                dims = f"{w:.1f} \u00d7 {h:.1f} cm"
            else:
                dims = "n/a"
            self.lst.item(i).setText(f"{p.name}\n   {dims}   [{CONF_ICON.get(p.confidence, '')}]")
        self.lst.blockSignals(False)

        sel = set(self.selected_indices())
        self.btn_ok.setEnabled(bool(sel))
        self.lbl_approx.setVisible(any(self.result.pieces[i].approximate for i in sel))
        self._draw(polys, sel)
        if self._thumb_pix is not None:
            self.lbl_thumb.set_source(self._thumb_pix)
        else:
            self.lbl_thumb.set_source(self._render_overview(polys, sel), "No preview")

    def _layout(self, polys, sel) -> dict:
        """Preview-only placement (the application auto-arranges on import)."""
        items = [(i, p) for i, p in polys if i in sel and p]
        pos = {}
        if items and all(self.result.pieces[i].layout_offset for i, _ in items):
            s = self.options()["scale"]
            for i, _p in items:
                lo = self.result.pieces[i].layout_offset
                pos[i] = (lo[0] * s, lo[1] * s)
            return pos
        dims = {i: (max(q[0] for q in p), max(q[1] for q in p)) for i, p in items}
        total = sum(w * h for w, h in dims.values()) or 1.0
        row_w = max(math.sqrt(total) * 1.8, max((w for w, _ in dims.values()), default=1.0))
        gap = max(row_w * 0.03, 1.0)
        x = y = rh = 0.0
        for i, _p in items:
            w, h = dims[i]
            if x > 0 and x + w > row_w:
                x, y, rh = 0.0, y + rh + gap, 0.0
            pos[i] = (x, y)
            x += w + gap
            rh = max(rh, h)
        return pos

    def _draw(self, polys, sel) -> None:
        self.scene.clear()
        pos = self._layout(polys, sel)
        shown = 0
        for i, poly in polys:
            if i not in sel or not poly:
                continue
            ox, oy = pos.get(i, (0.0, 0.0))
            pg = QPolygonF([QPointF(x + ox, y + oy) for x, y in poly])
            c = _piece_color(i)
            pen = QPen(c.darker(150), 1.4)
            pen.setCosmetic(True)
            if self.result.pieces[i].approximate:
                pen.setStyle(Qt.PenStyle.DashLine)
            item = self.scene.addPolygon(pg, pen, QBrush(QColor(c.red(), c.green(), c.blue(), 90)))
            item.setToolTip(self.result.pieces[i].name)
            lab = QGraphicsSimpleTextItem(self.result.pieces[i].name)
            lab.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            br = pg.boundingRect()
            lab.setPos(br.center())
            self.scene.addItem(lab)
            shown += 1
        if shown == 0:
            t = self.scene.addSimpleText("No pattern pieces selected")
            t.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
            self.scene.setSceneRect(QRectF(-100, -30, 200, 60))
        else:
            self.scene.setSceneRect(self.scene.itemsBoundingRect())
        self.view.user_zoomed = False
        self.view.fit_all()

    def _render_overview(self, polys, sel) -> Optional[QPixmap]:
        pos = self._layout(polys, sel)
        pts = [(x + pos[i][0], y + pos[i][1]) for i, p in polys if i in sel and p for x, y in p]
        if not pts:
            return None
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
        w, h = max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0
        k = 480.0 / max(w, h, 1e-6)
        img = QImage(int(w * k) + 24, int(h * k) + 24, QImage.Format.Format_ARGB32)
        img.fill(QColor(255, 255, 255))
        qp = QPainter(img)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for i, poly in polys:
            if i not in sel or not poly:
                continue
            ox, oy = pos[i]
            pg = QPolygonF([QPointF((x + ox - x0) * k + 12, (y + oy - y0) * k + 12) for x, y in poly])
            c = _piece_color(i)
            qp.setPen(QPen(c.darker(150), 1.5))
            qp.setBrush(QBrush(QColor(c.red(), c.green(), c.blue(), 110)))
            qp.drawPolygon(pg)
        qp.end()
        return QPixmap.fromImage(img)


# =========================================================================== #
# Host-application adapters (signature-aware; nothing is assumed blindly)
# =========================================================================== #
def _required_params(fn: Callable) -> Optional[List[str]]:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return None
    return [p.name for p in sig.parameters.values()
            if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]


def _first_attr(obj: Any, names: Sequence[str]) -> Any:
    for n in names:
        v = getattr(obj, n, None)
        if v is not None:
            return v
    return None


def _push_undo(mw: Any) -> None:
    """Call ``undo_stack.push_state`` with arguments matched to its signature."""
    us = _first_attr(mw, ("undo_stack", "_undo_stack", "undo_manager"))
    fn = getattr(us, "push_state", None)
    if fn is None:
        raise AttributeError("undo_stack.push_state not found")
    req = _required_params(fn)
    if req is None:
        raise TypeError("cannot inspect push_state signature")
    args = []
    for name in req:
        n = name.lower()
        if n in ("project", "proj", "state", "snapshot", "data", "model"):
            args.append(mw.project)
        elif any(k in n for k in ("desc", "label", "name", "text", "title", "message", "action")):
            args.append("Import Gemini CAD file")
        else:
            raise TypeError(f"unsupported push_state parameter '{name}'")
    fn(*args)


def _call_noarg(obj: Any, names: Sequence[str]) -> Optional[str]:
    for n in names:
        fn = getattr(obj, n, None)
        if callable(fn) and _required_params(fn) == []:
            fn()
            return n
    return None


def _refresh_and_arrange(mw: Any) -> List[str]:
    """Refresh canvas, call arrange_all_pieces_j(), refresh again.  Returns issues."""
    issues: List[str] = []
    canvas = _first_attr(mw, ("canvas", "pattern_canvas", "_canvas", "canvas_widget", "view"))
    host_refresh = ("refresh_canvas", "_refresh_canvas", "refresh_all", "_refresh_all",
                    "update_canvas", "_update_canvas", "refresh_ui", "_refresh_ui",
                    "refresh_piece_list", "_refresh_piece_list", "update_piece_list")
    canvas_refresh = ("refresh", "refresh_canvas", "reload", "rebuild_scene", "update_pieces")

    def refresh() -> bool:
        ok = False
        for owner, names in ((mw, host_refresh), (canvas, canvas_refresh)):
            if owner is None:
                continue
            for n in names:
                fn = getattr(owner, n, None)
                if callable(fn) and _required_params(fn) == []:
                    try:
                        fn()
                        ok = True
                    except Exception as exc:  # noqa: BLE001
                        issues.append(f"{n}() failed: {exc}")
        if canvas is not None and hasattr(canvas, "update"):
            try:
                canvas.update()
            except Exception:  # noqa: BLE001
                pass
        return ok

    if not refresh():
        issues.append("No canvas refresh method found.")
    arranged = None
    for owner in (canvas, mw):
        if owner is None:
            continue
        fn = getattr(owner, "arrange_all_pieces_j", None)
        if callable(fn):
            try:
                fn()
                arranged = True
            except Exception as exc:  # noqa: BLE001
                issues.append(f"arrange_all_pieces_j() failed: {exc}")
                arranged = False
            break
    if arranged is None:
        issues.append("arrange_all_pieces_j() not found on canvas or main window.")
    refresh()
    if canvas is not None:
        _call_noarg(canvas, ("clear_selection", "deselect_all"))
    return issues


# =========================================================================== #
# Workflow + menu
# =========================================================================== #
    def get_selected_pieces(self):
        unit_mult = UNITS[self.cmb_unit.currentIndex()][1] if hasattr(self, "cmb_unit") else 1.0
        scale = self.sp_scale.value() if hasattr(self, "sp_scale") else 1.0
        flip_y = self.chk_flip_y.isChecked() if hasattr(self, "chk_flip_y") else True
        mirror = self.chk_mirror.isChecked() if hasattr(self, "chk_mirror") else False
        sel = self._selected_extracted() if hasattr(self, "_selected_extracted") else getattr(self, "extracted", [])
        return build_pattern_pieces(sel, scale=unit_mult * scale, flip_y=flip_y, mirror_symmetric=mirror)

def run_gemini_import(mw: Any) -> None:
    """File > Import > Gemini CAD Files workflow.  Never raises."""
    try:
        path, _ = QFileDialog.getOpenFileName(
            mw, "Import Gemini CAD File", "",
            "Gemini CAD Files (*.gem *.gemx);;All Files (*)")
        if not path:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            result = import_gemini_file(path)
        except GeminiImportError as exc:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(mw, "Gemini import failed", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(mw, "Gemini import failed",
                                 f"Unexpected error while reading the file:\n{exc}")
            return
        QApplication.restoreOverrideCursor()

        dlg = GeminiImportPreviewDialog(result, mw)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return                                       # Cancel: project untouched
        idx = dlg.selected_indices()
        if not idx:
            return
        project = getattr(mw, "project", None)
        if project is None or not hasattr(project, "pieces"):
            QMessageBox.critical(mw, "Gemini import failed", "No active project.")
            return
        try:                                            # build FIRST: failure leaves project intact
            new_pieces = build_pattern_pieces(result, idx, existing=list(project.pieces),
                                              **dlg.options())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(mw, "Gemini import failed",
                                 f"Could not create pattern pieces:\n{exc}")
            return
        try:
            _push_undo(mw)
        except Exception as exc:  # noqa: BLE001
            ans = QMessageBox.question(
                mw, "Undo unavailable",
                f"The undo state could not be saved ({exc}).\n\n"
                "Import WITHOUT undo support?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ans != QMessageBox.StandardButton.Yes:
                return
        project.pieces.extend(new_pieces)
        issues = _refresh_and_arrange(mw)
        bar = getattr(mw, "statusBar", None)
        if callable(bar):
            bar().showMessage(f"Imported {len(new_pieces)} Gemini piece(s) from "
                              f"{os.path.basename(path)}", 6000)
        notes = list(result.failed) + issues
        if any(result.pieces[i].approximate for i in idx):
            notes.append("Imported geometry is APPROXIMATE (traced from thumbnail).")
        if notes:
            QMessageBox.information(mw, "Gemini import completed", "\n".join(notes))
    except Exception as exc:  # noqa: BLE001 - never crash the host application
        QApplication.restoreOverrideCursor()
        QMessageBox.critical(mw, "Gemini import failed", f"Unexpected error:\n{exc}")


def install_gemini_import_menu(mw: Any) -> bool:
    """Add File > Import > 'Gemini CAD Files (*.gem, *.gemx)...' (idempotent)."""
    try:
        bar = mw.menuBar()
        file_menu = None
        for a in bar.actions():
            if a.menu() is not None and a.text().replace("&", "").strip().lower() == "file":
                file_menu = a.menu()
                break
        if file_menu is None:
            return False
        imp = None
        for a in file_menu.actions():
            if a.menu() is not None and "import" in a.text().replace("&", "").lower():
                imp = a.menu()
                break
        if imp is None:
            imp = file_menu.addMenu("Import")
        if any(a.objectName() == "action_import_gemini" for a in imp.actions()):
            return True
        act = QAction("Gemini CAD Files (*.gem, *.gemx)...", mw)
        act.setObjectName("action_import_gemini")
        act.triggered.connect(lambda _checked=False, w=mw: run_gemini_import(w))
        imp.addAction(act)
        mw._gemini_import_action = act                   # keep a reference
        return True
    except Exception:  # noqa: BLE001
        return False
