from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QKeySequence, QPen, QShortcut
from PySide6.QtWidgets import QGraphicsRectItem

class ArrangeAnd4ZoomManager(QObject):
    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self.cv = mw.canvas
        self._zoom_box_mode = False
        self._zb_start = None
        self._zb_rect_item = None
        self.cv.viewport().installEventFilter(self)
        self._install_shortcuts()

    def _install_shortcuts(self):
        # J -> Arrange All Pieces cleanly & fit view
        sc_j = QShortcut(QKeySequence("J"), self.mw)
        sc_j.setContext(Qt.ShortcutContext.WindowShortcut)
        sc_j.activated.connect(self.arrange_all_pieces_j)

        # 1. Zoom All / Fit (Ctrl+0, Home, F)
        for seq in ("Ctrl+0", "Home", "F"):
            s = QShortcut(QKeySequence(seq), self.mw)
            s.setContext(Qt.ShortcutContext.WindowShortcut)
            s.activated.connect(self.zoom_all_fit)

        # 2. Zoom Selected Piece (Shift+Z)
        s_sel = QShortcut(QKeySequence("Shift+Z"), self.mw)
        s_sel.setContext(Qt.ShortcutContext.WindowShortcut)
        s_sel.activated.connect(self.zoom_selected_piece)

        # 3. Zoom In (Ctrl+=, Ctrl++) & Zoom Out (Ctrl+-)
        for seq in ("Ctrl+=", "Ctrl++"):
            si = QShortcut(QKeySequence(seq), self.mw)
            si.setContext(Qt.ShortcutContext.WindowShortcut)
            si.activated.connect(self.zoom_in_step)
        so = QShortcut(QKeySequence("Ctrl+-"), self.mw)
        so.setContext(Qt.ShortcutContext.WindowShortcut)
        so.activated.connect(self.zoom_out_step)

        # 4. Zoom Window / Marquee Box (Alt+Z)
        szw = QShortcut(QKeySequence("Alt+Z"), self.mw)
        szw.setContext(Qt.ShortcutContext.WindowShortcut)
        szw.activated.connect(self.toggle_zoom_window_mode)

    def arrange_all_pieces_j(self):
        pieces = list(getattr(self.mw.project, "pieces", []))
        if not pieces:
            return
        self.mw.undo_stack.push_state("Arrange Patterns (J)", self.mw.project)

        items = []
        total_area = 0.0
        for pc in pieces:
            pts = pc.get_seam_coords() if hasattr(pc, "get_seam_coords") else [(p.x, p.y) for p in pc.points]
            if not pts:
                continue
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            min_x, min_y = min(xs), min(ys)
            w = max(xs) - min_x
            h = max(ys) - min_y
            items.append((pc, min_x, min_y, w, h))
            total_area += (w + 42.0) * (h + 42.0)

        if not items:
            return

        items.sort(key=lambda it: (it[3] * it[4], it[4]), reverse=True)

        vp = self.cv.viewport()
        aspect = max(1.4, min(2.4, (vp.width() / max(1, vp.height())) if vp else 1.78))
        import math
        target_h = max(max(it[4] for it in items) + 30.0, math.sqrt(total_area / aspect) * 1.05)

        gap_x, gap_y = 40.0, 40.0
        margin_x, margin_y = 40.0, 40.0

        cols = []  # [col_w, used_h, [(pc, min_x, min_y, y_pos)]]
        for pc, min_x, min_y, w, h in items:
            placed = False
            for col in cols:
                if col[1] + h <= target_h:
                    y_pos = margin_y + col[1]
                    col[2].append((pc, min_x, min_y, y_pos))
                    col[1] += h + gap_y
                    if w > col[0]:
                        col[0] = w
                    placed = True
                    break
            if not placed:
                cols.append([w, h + gap_y, [(pc, min_x, min_y, margin_y)]])

        cur_x = margin_x
        for col_w, _, col_items in cols:
            for pc, min_x, min_y, y_pos in col_items:
                pc.position = (round(cur_x - min_x, 2), round(y_pos - min_y, 2))
            cur_x += col_w + gap_x

        self.cv.render_project(self.mw.project)
        self.zoom_all_fit()
        self.mw.statusBar().showMessage(f"Arrange Patterns [J]: Arranged {len(items)} piece(s) across widescreen canvas!", 4500)

    def zoom_all_fit(self):
        rect = self.cv.scene.itemsBoundingRect()
        if rect.isValid() and rect.width() > 1 and rect.height() > 1:
            self.cv.fitInView(rect.adjusted(-45, -45, 45, 45), Qt.AspectRatioMode.KeepAspectRatio)
            if hasattr(self.cv, "_update_zoom_status"):
                self.cv._update_zoom_status()
            self.mw.statusBar().showMessage("Zoom 1/4: Zoom All / Fit (Ctrl+0 / Home / F)", 3000)

    def zoom_selected_piece(self):
        pc = getattr(self.mw, "selected_piece", None)
        if pc is None:
            self.zoom_all_fit()
            return
        px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
        pts = pc.get_seam_coords() if hasattr(pc, "get_seam_coords") else [(p.x, p.y) for p in pc.points]
        if not pts:
            return
        xs = [p[0] + px for p in pts]; ys = [p[1] + py for p in pts]
        rect = QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)).adjusted(-35, -35, 35, 35)
        self.cv.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.mw.statusBar().showMessage(f"Zoom 2/4: Zoom Selected '{pc.name}' (Shift+Z)", 3000)

    def zoom_in_step(self):
        self.cv.scale(1.22, 1.22)
        self.mw.statusBar().showMessage("Zoom 3/4: Zoom In (Ctrl++)", 2500)

    def zoom_out_step(self):
        self.cv.scale(1.0 / 1.22, 1.0 / 1.22)
        self.mw.statusBar().showMessage("Zoom 3/4: Zoom Out (Ctrl+-)", 2500)

    def toggle_zoom_window_mode(self):
        self._zoom_box_mode = not self._zoom_box_mode
        self._zb_start = None
        if self._zb_rect_item and self._zb_rect_item.scene() == self.cv.scene:
            self.cv.scene.removeItem(self._zb_rect_item)
        self._zb_rect_item = None
        self.cv.viewport().setCursor(Qt.CursorShape.CrossCursor if self._zoom_box_mode else Qt.CursorShape.ArrowCursor)
        if self._zoom_box_mode:
            self.mw.statusBar().showMessage("Zoom 4/4: Zoom Window [Alt+Z] — Drag a rectangle over any area to zoom in!", 5000)

    def eventFilter(self, watched, event):
        if watched is not self.cv.viewport() or not self._zoom_box_mode:
            return False
        et = event.type()
        if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            self._zb_start = self.cv.mapToScene(pos)
            self._zb_rect_item = QGraphicsRectItem(QRectF(self._zb_start, self._zb_start))
            pen = QPen(QColor("#2563EB"), 1.6, Qt.PenStyle.DashLine); pen.setCosmetic(True)
            self._zb_rect_item.setPen(pen)
            self._zb_rect_item.setBrush(QBrush(QColor(37, 99, 235, 45)))
            self._zb_rect_item.setZValue(99995)
            self.cv.scene.addItem(self._zb_rect_item)
            return True
        elif et == QEvent.Type.MouseMove and self._zb_start is not None and self._zb_rect_item is not None:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            cur = self.cv.mapToScene(pos)
            self._zb_rect_item.setRect(QRectF(self._zb_start, cur).normalized())
            return True
        elif et == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton and self._zb_start is not None:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            cur = self.cv.mapToScene(pos)
            rect = QRectF(self._zb_start, cur).normalized()
            if self._zb_rect_item and self._zb_rect_item.scene() == self.cv.scene:
                self.cv.scene.removeItem(self._zb_rect_item)
            self._zb_rect_item = None
            self._zb_start = None
            self._zoom_box_mode = False
            self.cv.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            if rect.width() > 5 and rect.height() > 5:
                self.cv.fitInView(rect.adjusted(-15, -15, 15, 15), Qt.AspectRatioMode.KeepAspectRatio)
                self.mw.statusBar().showMessage("Zoom Window applied!", 3000)
            return True
        return False

def install_arrange_and_4zoom(mw):
    if getattr(mw, "_arrange_4zoom", None) is None:
        mw._arrange_4zoom = ArrangeAnd4ZoomManager(mw)
    return mw._arrange_4zoom
