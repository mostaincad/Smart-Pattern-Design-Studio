"""
Gemini CAD (.gem / .gemx) importer for Smart Pattern Design Studio.

Pure-Python parsing layer (no Qt).  Responsibilities:
  * archive inspection / validation (ZIP containers)
  * metadata (INI-style ``.txt`` / ``info.txt``) parsing, decimal-comma aware
  * legacy .gem binary contour extraction (sequential order preserved)
  * .gemx inspection + thumbnail extraction + OpenCV thumbnail vectorisation
  * conversion of extracted pieces into the application's PatternPiece models

Binary format notes (decoded from real files; see the delivery report)
---------------------------------------------------------------------
The brief describes the boundary vertex signature
``20 00 00 02 00 <u32 id> <f64 x> <f64 y> 06 00``.  In real archives that exact
layout only identifies ONE reference point per piece ("type V0").  The actual
outline is stored in these record kinds, all little-endian:

  Anchor  : ?? 00 02 00 | u32 id | u32 label | f64 x | f64 y | u16 05/06 | u32 n | label text
  Handle  : ?? 01 02 00 | u32 id            | f64 x | f64 y | u16 06    | ...
            (``?? == 0x40`` -> incoming Bezier handle, ``0x00`` -> outgoing)

Contour = the leading run of anchors whose labels increase by exactly 1.
Anchors after the first label break are construction / internal points and are
NOT part of the outline.  Vertex order is never re-sorted.
"""
from __future__ import annotations

import io
import math
import re
import struct
import uuid
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

__all__ = [
    "GeminiImportError", "Anchor", "GeminiPiece", "ImportResult",
    "import_gemini_file", "polygon_for", "piece_polygon_transformed",
    "build_pattern_pieces", "parse_metadata_text",
]

MAX_ENTRY_BYTES = 256 * 1024 * 1024      # zip-bomb guard
DEDUP_MM = 0.5                           # consecutive-duplicate threshold
SEAM_ALLOWANCE_MM = 10.0
GEMX_TARGET_WIDTH_MM = 1600.0
CURVE_SAMPLES = 12
_NAME_MARK = b"\x00\xff\xe6\x96"

Pt = Tuple[float, float]


class GeminiImportError(Exception):
    """Fatal, user-presentable import failure."""


# --------------------------------------------------------------------------- #
# Data classes
# --------------------------------------------------------------------------- #
@dataclass
class Anchor:
    x: float
    y: float
    cin: Optional[Pt] = None      # incoming Bezier handle (absolute coords)
    cout: Optional[Pt] = None     # outgoing Bezier handle (absolute coords)
    label: int = 0


@dataclass
class GeminiPiece:
    name: str
    anchors: List[Anchor]
    symmetric: bool = False
    approximate: bool = False            # True for thumbnail-derived geometry
    source: str = "binary"               # "binary" | "thumbnail"
    meta_area: Optional[float] = None    # from metadata (mm^2)
    meta_perimeter: Optional[float] = None
    fabric: str = ""
    confidence: str = "unknown"          # high | medium | low | approximate
    notes: List[str] = field(default_factory=list)
    helper_points: int = 0               # construction points ignored
    layout_offset: Optional[Pt] = None   # thumbnail layout position (mm)


@dataclass
class ImportResult:
    path: str
    fmt: str                              # "gem" | "gemx"
    entries: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    tech_text: str = ""
    pieces: List[GeminiPiece] = field(default_factory=list)
    thumbnail: Optional[bytes] = None
    warnings: List[str] = field(default_factory=list)
    failed: List[str] = field(default_factory=list)
    status: str = ""


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def _num(text: str) -> Optional[float]:
    """Parse numbers that may use a decimal comma ('107120,31')."""
    try:
        return float(text.strip().strip('"').replace(",", "."))
    except (ValueError, AttributeError):
        return None


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", "replace")


def _area(poly: Sequence[Pt]) -> float:
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def _dedupe(poly: List[Pt], tol: float = DEDUP_MM) -> List[Pt]:
    """Drop consecutive points closer than ``tol`` (incl. closing duplicate)."""
    out: List[Pt] = []
    for p in poly:
        if not (math.isfinite(p[0]) and math.isfinite(p[1])):
            continue
        if out and math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) < tol:
            continue
        out.append(p)
    while len(out) > 1 and math.hypot(out[0][0] - out[-1][0],
                                      out[0][1] - out[-1][1]) < tol:
        out.pop()
    return out


def _safe_zip(path: str) -> zipfile.ZipFile:
    try:
        with open(path, "rb") as fh:
            head = fh.read(4)
    except OSError as exc:
        raise GeminiImportError(f"Cannot open file:\n{exc}") from exc
    if head[:2] != b"PK":
        raise GeminiImportError(
            "This file is not a valid Gemini archive (missing ZIP signature 'PK').")
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise GeminiImportError(f"The archive is corrupted:\n{exc}") from exc
    bad = None
    try:
        bad = zf.testzip()
    except Exception as exc:  # noqa: BLE001
        raise GeminiImportError(f"Archive integrity check failed:\n{exc}") from exc
    if bad:
        raise GeminiImportError(f"Archive entry is corrupted: {bad}")
    return zf


def _read(zf: zipfile.ZipFile, name: str) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > MAX_ENTRY_BYTES:
        raise GeminiImportError(f"Archive entry '{name}' is unreasonably large.")
    return zf.read(name)


# --------------------------------------------------------------------------- #
# Metadata
# --------------------------------------------------------------------------- #
_KV = re.compile(r"^\[([A-Z0-9_]+)\]\s*:\s*(.*)$")


def parse_metadata_text(text: str) -> Dict[str, Any]:
    """Parse Gemini's INI-like technical sheet into a nested dict.

    Result keys: ``header`` (dict), ``sizes`` (list), ``patterns`` (list of
    dicts with name/area/perimeter/symmetric/auxiliary/fabrics), ``raw_count``.
    Tolerant: unknown lines are ignored, never raises.
    """
    header: Dict[str, str] = {}
    sizes: List[str] = []
    patterns: List[Dict[str, Any]] = []
    stack: List[str] = []
    cur: Optional[Dict[str, Any]] = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.endswith(" BEGIN") or line == "BEGIN":
            sec = line[:-6].strip()
            stack.append(sec)
            if sec == "PATTERN":
                cur = {"name": "", "fabrics": [], "area": None,
                       "perimeter": None, "symmetric": False, "auxiliary": False}
                patterns.append(cur)
            continue
        if line.endswith(" END"):
            if stack:
                stack.pop()
            if line[:-4].strip() == "PATTERN":
                cur = None
            continue
        m = _KV.match(line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        sval = val.strip('"')
        if "HEADER" in stack and key not in ("PATTERN_COUNT",) or key == "PATTERN_COUNT":
            if "PATTERN" not in stack:
                header[key] = sval
        if "SIZE" in stack and key == "SIZE_NAME":
            sizes.append(sval)
        if cur is not None and "PATTERN" in stack:
            in_design = "DESIGN" in stack
            if key == "NAME" and not in_design:
                cur["name"] = sval
            elif key == "FABRIC" and in_design:
                if sval and sval not in cur["fabrics"]:
                    cur["fabrics"].append(sval)
            elif key == "AREA":
                cur["area"] = _num(sval)
            elif key == "PERIMETER":
                cur["perimeter"] = _num(sval)
            elif key == "SYMMETRIC":
                cur["symmetric"] = "YES" in val.upper()
            elif key == "AUXILIARY":
                cur["auxiliary"] = "YES" in val.upper()
    return {"header": header, "sizes": sizes, "patterns": patterns,
            "raw_count": _num(header.get("PATTERN_COUNT", ""))}


def _tech_summary(meta: Dict[str, Any], extra: Sequence[str] = ()) -> str:
    lines: List[str] = []
    h = meta.get("header", {})
    for k in ("PRODUCT", "CLIENT", "ORDER", "PRODUCT_TYPE", "DESIGNER", "SEASON"):
        if h.get(k):
            lines.append(f"{k.replace('_', ' ').title()}: {h[k]}")
    if meta.get("raw_count") is not None:
        lines.append(f"Pattern count: {int(meta['raw_count'])}")
    if meta.get("sizes"):
        lines.append("Size names: " + ", ".join(meta["sizes"]))
    for p in meta.get("patterns", []):
        bits = [f"\u2022 {p.get('name') or '(unnamed)'}"]
        if p.get("fabrics"):
            bits.append("fabric: " + "/".join(p["fabrics"]))
        if p.get("area") is not None:
            bits.append(f"area: {p['area']:.2f}")
        if p.get("perimeter") is not None:
            bits.append(f"perimeter: {p['perimeter']:.2f}")
        if p.get("symmetric"):
            bits.append("symmetric")
        if p.get("auxiliary"):
            bits.append("auxiliary")
        lines.append("   ".join(bits))
    lines.extend(extra)
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Legacy .gem binary decoding
# --------------------------------------------------------------------------- #
_REC_TAIL = (b"\x05\x00", b"\x06\x00")


def _scan_records(d: bytes, a: int, b: int) -> List[Tuple[str, float, float, int]]:
    """Return ordered records ``(kind, x, y, label)`` found in d[a:b].

    kind: 'A' anchor, 'in'/'out' handle, 'V0' reference point (spec signature).
    Records are validated by tail bytes + finite, plausible coordinates, so
    arbitrary bytes are never interpreted as geometry.
    """
    out: List[Tuple[str, float, float, int]] = []
    unpack = struct.unpack_from
    for o in range(max(a + 12, 12), b - 18):
        if d[o + 16:o + 18] not in _REC_TAIL:
            continue
        x, y = unpack("<dd", d, o)
        if not (math.isfinite(x) and math.isfinite(y)
                and 1.0 < abs(x) < 1e6 and 1.0 < abs(y) < 1e6):
            continue
        # Anchor: ?? 00 02 00 | u32 id | u32 label | x | y
        if d[o - 11] == 0x00 and d[o - 10:o - 8] == b"\x02\x00":
            ident, lab = unpack("<II", d, o - 8)
            if ident < 10_000_000 and lab < 10_000_000:
                out.append(("A", x, y, lab))
                continue
        # Handle / V0: ?? 0X 02 00 | u32 id | x | y
        if d[o - 6:o - 4] == b"\x02\x00":
            ident = unpack("<I", d, o - 4)[0]
            if d[o - 7] == 0x01 and d[o - 8] in (0x00, 0x40):
                out.append(("in" if d[o - 8] == 0x40 else "out", x, y, ident))
            elif d[o - 7] == 0x00 and d[o - 8] == 0x00:
                out.append(("V0", x, y, ident))
    return out


def _find_name_marks(d: bytes) -> List[Tuple[int, str]]:
    """Offsets of '<u32 len><ascii name>\\0\\xff\\xe6\\x96' markers."""
    marks = []
    for m in re.finditer(re.escape(_NAME_MARK), d):
        pos = m.start()
        for ln in range(2, 65):                       # ln = len(name)+1
            s = pos - (ln - 1)
            if s < 4:
                break
            if struct.unpack_from("<I", d, s - 4)[0] == ln:
                chunk = d[s:pos]
                if chunk and all(32 <= c < 127 for c in chunk):
                    marks.append((m.end(), chunk.decode("ascii")))
                    break
    return marks


def _extract_contour(recs: List[Tuple[str, float, float, int]]
                     ) -> Tuple[List[Anchor], int]:
    # Separate outer boundary loop from trailing internal construction axis points
    pts_a = [(x, y, lab) for kind, x, y, lab in recs if kind == "A"]
    if len(pts_a) >= 6:
        # Internal construction lines in Gemini .gem appear at the tail as collinear horizontal/vertical segments
        cut = len(pts_a)
        while cut > 4 and (abs(pts_a[cut - 1][1] - pts_a[cut - 2][1]) < 0.5 or abs(pts_a[cut - 1][0] - pts_a[cut - 2][0]) < 0.5):
            if abs(pts_a[cut - 1][1] - pts_a[cut - 2][1]) < 0.5 and abs(pts_a[cut - 2][1] - pts_a[cut - 3][1]) < 0.5:
                cut -= 1
            elif abs(pts_a[cut - 1][0] - pts_a[cut - 2][0]) < 0.5 and abs(pts_a[cut - 2][0] - pts_a[cut - 3][0]) < 0.5:
                cut -= 1
            else:
                break
        # Also trim trailing point if it jumps back inside the bounding box of the first 5 boundary vertices
        bx = [p[0] for p in pts_a[:min(6, cut)]]
        by = [p[1] for p in pts_a[:min(6, cut)]]
        min_x, max_x, min_y, max_y = min(bx), max(bx), min(by), max(by)
        while cut > 4:
            lx, ly, _ = pts_a[cut - 1]
            if (min_x + 5.0 < lx < max_x - 5.0) and (min_y + 5.0 < ly < max_y - 5.0):
                cut -= 1
            else:
                break
        allowed_labs = set(p[2] for p in pts_a[:cut])
        recs = [r for r in recs if r[0] != "A" or r[3] in allowed_labs]

    """Leading run of anchors with labels +1 each; attach Bezier handles."""
    anchors: List[Anchor] = []
    prev: Optional[int] = None
    cur: Optional[Anchor] = None
    helpers = 0
    ended = False
    for kind, x, y, lab in recs:
        if kind == "A":
            if ended:
                helpers += 1
                continue
            if prev is not None and lab == prev:
                helpers += 1
                continue
            prev = lab
            cur = Anchor(x, y, label=lab)
            anchors.append(cur)
        elif kind in ("in", "out") and cur is not None and not ended:
            if kind == "in":
                cur.cin = (x, y)
            else:
                cur.cout = (x, y)
    return anchors, helpers


def _import_gem(zf: zipfile.ZipFile, res: ImportResult) -> None:
    names = [n for n in zf.namelist() if not n.endswith("/")]
    txt = next((n for n in names if n.lower().endswith(".txt")), None)
    bins = [n for n in names if n != txt]
    inner = next((n for n in bins if n.lower().endswith(".gem")), None) \
        or (max(bins, key=lambda n: zf.getinfo(n).file_size) if bins else None)
    if inner is None:
        raise GeminiImportError("The archive has no Gemini data entry.")
    meta: Dict[str, Any] = {}
    if txt:
        try:
            meta = parse_metadata_text(_decode(_read(zf, txt)))
        except Exception as exc:  # noqa: BLE001
            res.warnings.append(f"Metadata could not be parsed: {exc}")
    else:
        res.warnings.append("No technical .txt entry found; metadata unavailable.")
    res.metadata = meta
    data = _read(zf, inner)
    if len(data) < 64:
        raise GeminiImportError("The Gemini data entry is empty or truncated.")

    marks = _find_name_marks(data)
    if not marks:
        raise GeminiImportError(
            "No pattern-piece records were found (unsupported or corrupted .gem).")
    mpat = {p["name"]: p for p in meta.get("patterns", []) if p.get("name")}
    seen: Dict[str, int] = {}
    for i, (end_off, name) in enumerate(marks):
        prev_end = marks[i - 1][0] if i > 0 else 0
        name_start = max(prev_end, end_off - 4 - len(name) - 4)
        try:
            recs = _scan_records(data, prev_end, name_start)
            if len([r for r in recs if r[0] == "A"]) < 3:
                stop = (marks[i + 1][0] - 4 - len(marks[i + 1][1]) - 4) if i + 1 < len(marks) else len(data)
                recs = _scan_records(data, end_off, stop)
            anchors, helpers = _extract_contour(recs)
            poly = _flatten(anchors)
            if len(anchors) < 3 or len(_dedupe(poly)) < 3:
                res.failed.append(f"{name}: no usable outline "
                                  f"({len(anchors)} sequential vertices) - skipped")
                continue
            bb = _bbox(poly)
            if _area(poly) < 0.02 * max(1e-9, (bb[2] - bb[0]) * (bb[3] - bb[1])):
                res.failed.append(f"{name}: degenerate outline - skipped")
                continue
        except Exception as exc:  # noqa: BLE001
            res.failed.append(f"{name}: extraction error ({exc})")
            continue
        seen[name] = seen.get(name, 0) + 1
        info = mpat.get(name, {})
        piece = GeminiPiece(
            name=name if seen[name] == 1 else f"{name}_{seen[name]}",
            anchors=anchors, symmetric=bool(info.get("symmetric")),
            meta_area=info.get("area"), meta_perimeter=info.get("perimeter"),
            fabric="/".join(info.get("fabrics", [])), helper_points=helpers)
        _score(piece)
        res.pieces.append(piece)
    if not res.pieces:
        raise GeminiImportError("No pattern outlines could be extracted from this file.")
    expect = meta.get("raw_count")
    if expect is not None and int(expect) != len(res.pieces):
        res.warnings.append(
            f"Metadata lists {int(expect)} patterns; {len(res.pieces)} outlines extracted.")


def _score(piece: GeminiPiece) -> None:
    """Confidence from computed vs. metadata area (x2 if half-piece)."""
    poly = _dedupe(_flatten(piece.anchors))
    area = _area(poly)
    if not piece.meta_area:
        piece.confidence = "medium"
        piece.notes.append("No metadata area to cross-check.")
        return
    full = piece.meta_area
    ratio = area / full
    if piece.symmetric and 0.35 < ratio < 0.65:
        ratio *= 2
        piece.notes.append("Stored as half of a symmetric piece (fold edge).")
    err = abs(1 - ratio)
    piece.confidence = "high" if err < 0.05 else "medium" if err < 0.20 else "low"
    piece.notes.append(f"Area check: computed/metadata = {ratio:.3f}")


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #
def _bbox(poly: Sequence[Pt]) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _bez(p0: Pt, c1: Pt, c2: Pt, p3: Pt, n: int) -> List[Pt]:
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t**3 * p3[1]))
    return out


def _flatten(anchors: Sequence[Anchor], samples: int = CURVE_SAMPLES) -> List[Pt]:
    """Closed polyline; Bezier segments sampled.  Order preserved."""
    if not anchors:
        return []
    pts: List[Pt] = [(anchors[0].x, anchors[0].y)]
    n = len(anchors)
    for i in range(n):
        a, b = anchors[i], anchors[(i + 1) % n]
        pa, pb = (a.x, a.y), (b.x, b.y)
        if a.cout or b.cin:
            pts.extend(_bez(pa, a.cout or pa, b.cin or pb, pb, samples))
        else:
            pts.append(pb)
    if len(pts) > 1 and pts[-1] == pts[0]:
        pts.pop()
    return pts


def polygon_for(piece: GeminiPiece) -> List[Pt]:
    """Raw (source-unit) flattened polygon with consecutive duplicates removed."""
    return _dedupe(_flatten(piece.anchors))


def _mirror_axis(anchors: Sequence[Anchor]) -> Optional[Tuple[str, float, int]]:
    """Find the fold edge: a straight contour edge lying on a bbox side.

    Returns (axis 'x'|'y', coordinate, index k) where edge is k -> k+1.
    """
    pts = [(a.x, a.y) for a in anchors]
    n = len(pts)
    if n < 3:
        return None
    x0, y0, x1, y1 = _bbox(pts)
    best = None
    for k in range(n):
        (ax, ay), (bx, by) = pts[k], pts[(k + 1) % n]
        if anchors[k].cout or anchors[(k + 1) % n].cin:
            continue
        ln = math.hypot(bx - ax, by - ay)
        for axis, c, lo, hi, da in (("x", x1, x0, x1, abs(ax - bx)),
                                    ("x", x0, x0, x1, abs(ax - bx)),
                                    ("y", y1, y0, y1, abs(ay - by)),
                                    ("y", y0, y0, y1, abs(ay - by))):
            v = ax if axis == "x" else ay
            if da < 0.01 and abs(v - c) < 0.01 and (best is None or ln > best[3]):
                best = (axis, c, k, ln)
    return None if best is None else best[:3]


def _mirrored_full(anchors: List[Anchor]) -> Optional[List[Anchor]]:
    """Return the full outline of a half (symmetric) piece, or None."""
    ax = _mirror_axis(anchors)
    if ax is None:
        return None
    axis, c, k = ax
    n = len(anchors)
    rot = anchors[k + 1:] + anchors[:k + 1]            # fold edge becomes closing edge

    def m(p: Optional[Pt]) -> Optional[Pt]:
        if p is None:
            return None
        return (2 * c - p[0], p[1]) if axis == "x" else (p[0], 2 * c - p[1])

    mir = []
    for a in reversed(rot):
        mx, my = (2 * c - a.x, a.y) if axis == "x" else (a.x, 2 * c - a.y)
        mir.append(Anchor(mx, my, m(a.cout), m(a.cin), a.label))
    full = list(rot) + mir
    # points lying on the fold axis are shared; drop mirrored duplicates
    out: List[Anchor] = []
    for a in full:
        if out and math.hypot(a.x - out[-1].x, a.y - out[-1].y) < DEDUP_MM:
            continue
        out.append(a)
    while len(out) > 1 and math.hypot(out[0].x - out[-1].x, out[0].y - out[-1].y) < DEDUP_MM:
        out.pop()
    return out if len(out) >= 3 else None


def _transform_anchors(piece: GeminiPiece, scale: float, flip_y: bool,
                       mirror: bool) -> Tuple[List[Anchor], bool]:
    """Apply mirror -> flip -> normalise -> scale ONCE.  Returns (anchors, mirrored)."""
    anchors = [Anchor(a.x, a.y, a.cin, a.cout, a.label) for a in piece.anchors]
    mirrored = False
    if mirror and piece.symmetric and piece.source == "binary":
        full = _mirrored_full(anchors)
        if full:
            anchors, mirrored = full, True
    if flip_y:
        def fy(p: Optional[Pt]) -> Optional[Pt]:
            return None if p is None else (p[0], -p[1])
        anchors = [Anchor(a.x, -a.y, fy(a.cin), fy(a.cout), a.label) for a in anchors]
    poly = _flatten(anchors)
    x0, y0, _, _ = _bbox(poly)

    def tr(p: Optional[Pt]) -> Optional[Pt]:
        return None if p is None else ((p[0] - x0) * scale, (p[1] - y0) * scale)

    out = []
    for a in anchors:
        q = tr((a.x, a.y))
        out.append(Anchor(q[0], q[1], tr(a.cin), tr(a.cout), a.label))
    return out, mirrored


def piece_polygon_transformed(piece: GeminiPiece, scale: float = 1.0,
                              flip_y: bool = True, mirror: bool = False) -> List[Pt]:
    """Polygon exactly as it will be imported (single source of truth)."""
    anchors, _ = _transform_anchors(piece, scale, flip_y, mirror)
    return _dedupe(_flatten(anchors))


# --------------------------------------------------------------------------- #
# .gemx
# --------------------------------------------------------------------------- #
def _inspect_rp(blob: bytes, name: str) -> str:
    strings = re.findall(rb"[ -~]{5,}", blob[:65536])[:8]
    head = blob[:16].hex(" ")
    sample = "; ".join(s.decode("ascii")[:40] for s in strings)
    return f"{name}: {len(blob)} bytes, header {head}" + (f", strings: {sample}" if sample else "")


def _thumbnail_pieces(png: bytes, res: ImportResult) -> List[GeminiPiece]:
    try:
        import cv2          # type: ignore
        import numpy as np  # type: ignore
    except ImportError:
        res.warnings.append("OpenCV (cv2) / NumPy not installed - thumbnail vectorisation skipped.")
        return []
    try:
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise ValueError("thumbnail could not be decoded")
        h, w = img.shape[:2]
        _, th = cv2.threshold(img, 242, 255, cv2.THRESH_BINARY_INV)
        cnts, hier = cv2.findContours(th, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    except Exception as exc:  # noqa: BLE001
        res.warnings.append(f"Thumbnail vectorisation failed: {exc}")
        return []
    min_area = 0.0008 * w * h
    hier = hier[0] if hier is not None else []

    def is_frame(c) -> bool:
        _x, _y, cw, ch = cv2.boundingRect(c)
        return cw >= 0.98 * w and ch >= 0.98 * h

    frame = [is_frame(c) for c in cnts]

    def only_frame_ancestors(i: int) -> bool:
        par = hier[i][3]
        while par != -1:
            if not frame[par]:
                return False
            par = hier[par][3]
        return True

    kept = []
    for i, c in enumerate(cnts):
        if frame[i] or not only_frame_ancestors(i):    # border / nested contours
            continue
        a = cv2.contourArea(c)
        if a < min_area:
            continue
        eps = 0.004 * cv2.arcLength(c, True)
        ap = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
        if len(ap) < 3:
            continue
        kept.append((ap, a))
    if not kept:
        return []
    all_x = [p[0] for ap, _ in kept for p in ap]
    all_y = [p[1] for ap, _ in kept for p in ap]
    ox, oy = min(all_x), min(all_y)
    span = max(1, max(all_x) - ox)
    k = GEMX_TARGET_WIDTH_MM / span                    # aspect ratio preserved
    pieces = []
    for i, (ap, _a) in enumerate(sorted(kept, key=lambda t: (t[0][:, 1].min() // 40, t[0][:, 0].min())), 1):
        pts = [((float(px) - ox) * k, (float(py) - oy) * k) for px, py in ap]
        mx, my = min(p[0] for p in pts), min(p[1] for p in pts)
        pieces.append(GeminiPiece(
            name=f"Thumb_Piece_{i}",
            anchors=[Anchor(p[0] - mx, p[1] - my) for p in pts],
            approximate=True, source="thumbnail", confidence="approximate",
            layout_offset=(mx, my),
            notes=["Approximate geometry traced from thumbnail.png - not CAD-grade."]))
    return pieces


def _import_gemx(zf: zipfile.ZipFile, res: ImportResult) -> None:
    names = zf.namelist()
    low = {n.lower(): n for n in names}
    extra: List[str] = []
    info = low.get("info.txt")
    if info:
        try:
            res.metadata = parse_metadata_text(_decode(_read(zf, info)))
        except Exception as exc:  # noqa: BLE001
            res.warnings.append(f"info.txt could not be parsed: {exc}")
    else:
        res.warnings.append("info.txt missing from archive.")
    sel = low.get("style_selector.xml")
    if sel:
        try:
            root = ET.fromstring(_read(zf, sel))
            tags = {}
            for el in root.iter():
                tags[el.tag] = tags.get(el.tag, 0) + 1
            extra.append("style_selector.xml elements: " +
                         ", ".join(f"{t}\u00d7{n}" for t, n in list(tags.items())[:10]))
        except ET.ParseError as exc:
            res.warnings.append(f"style_selector.xml is not valid XML: {exc}")
    rps = [n for n in names if n.lower().endswith(".rp")]
    for rp in rps:
        try:
            extra.append(_inspect_rp(_read(zf, rp), rp))
        except Exception as exc:  # noqa: BLE001
            res.warnings.append(f"{rp}: unreadable ({exc})")
    if rps:
        extra.append("RP vector records: serialized C++ data - NOT decoded "
                     "(no reliable layout known); thumbnail used instead.")
    else:
        res.warnings.append("No models/*.rp entries found.")
    th = low.get("thumbnail.png")
    if th:
        try:
            res.thumbnail = _read(zf, th)
        except Exception as exc:  # noqa: BLE001
            res.warnings.append(f"thumbnail.png unreadable: {exc}")
    else:
        res.warnings.append("thumbnail.png missing - no visual fallback available.")
    if res.thumbnail:
        res.pieces = _thumbnail_pieces(res.thumbnail, res)
    if not res.pieces:
        raise GeminiImportError(
            "No reliable geometry could be extracted from this .gemx file.\n"
            "RP vector data is not decodable and the thumbnail could not be vectorised "
            "(install opencv-python to enable thumbnail tracing).")
    res.metadata["_extra"] = extra


def import_gemini_file(path: str) -> ImportResult:
    """Parse a .gem / .gemx archive.  Raises :class:`GeminiImportError`."""
    low = path.lower()
    if low.endswith(".gemx"):
        fmt = "gemx"
    elif low.endswith(".gem"):
        fmt = "gem"
    else:
        raise GeminiImportError("Unsupported extension (expected .gem or .gemx).")
    zf = _safe_zip(path)
    try:
        res = ImportResult(path=path, fmt=fmt,
                           entries=[n for n in zf.namelist() if not n.endswith("/")])
        if fmt == "gem":
            _import_gem(zf, res)
            extra = ["Extraction: sequential binary contour; Bezier handles preserved.",
                     f"Outlines extracted: {len(res.pieces)}"]
        else:
            _import_gemx(zf, res)
            extra = list(res.metadata.pop("_extra", []))
            extra.append("Geometry is APPROXIMATE (traced from thumbnail).")
        res.tech_text = _tech_summary(res.metadata, extra)
        res.status = (f"{len(res.pieces)} piece(s) extracted"
                      + (f", {len(res.failed)} failed" if res.failed else ""))
        return res
    finally:
        zf.close()


# --------------------------------------------------------------------------- #
# Model adapter -> PatternPiece / PatternPoint
# --------------------------------------------------------------------------- #
def _ctor_kwargs(cls: Any, wanted: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only kwargs accepted by ``cls`` (inspects the real constructor)."""
    import inspect
    try:
        params = inspect.signature(cls).parameters
    except (TypeError, ValueError):
        return wanted
    if any(p.kind is p.VAR_KEYWORD for p in params.values()):
        return wanted
    return {k: v for k, v in wanted.items() if k in params}


def _point_type_names(point_cls: Any) -> Tuple[str, str]:
    """(line/corner type, curve type) valid for this PatternPoint."""
    import inspect
    corner, curve = "corner", "curve"
    try:
        src = inspect.getsource(point_cls)
    except (OSError, TypeError):
        return corner, curve
    words = set(re.findall(r"['\"]([a-z_]+)['\"]", src))
    for c in ("corner", "line", "straight", "vertex"):
        if c in words:
            corner = c
            break
    for c in ("curve", "bezier", "smooth", "spline"):
        if c in words:
            curve = c
            break
    return corner, curve


def build_pattern_pieces(result: ImportResult, indices: Sequence[int], *,
                         scale: float = 1.0, flip_y: bool = True,
                         mirror: bool = False, curve_mode: str = "flatten",
                         existing: Sequence[Any] = ()) -> List[Any]:
    """Create PatternPiece objects from the selected extracted pieces.

    ``scale`` is applied exactly once here (and in the preview via
    :func:`piece_polygon_transformed`).  Raises GeminiImportError if the
    application's model classes cannot be imported.
    """
    try:
        from models.project import PatternPiece, PatternPoint  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise GeminiImportError(f"Cannot import project models: {exc}") from exc
    corner, curve = _point_type_names(PatternPoint)
    ids = [getattr(p, "id", None) for p in existing]
    int_ids = bool(ids) and all(isinstance(i, int) for i in ids)
    next_int = (max(ids) + 1) if int_ids else 1
    codes = {str(getattr(p, "code", "")) for p in existing}
    sample = existing[0] if existing else None
    out = []
    for idx in indices:
        gp = result.pieces[idx]
        anchors, mirrored = _transform_anchors(gp, scale, flip_y, mirror)
        use_bez = curve_mode == "bezier" and not mirrored and gp.source == "binary"
        pts = []
        if use_bez:
            n = len(anchors)
            for i, a in enumerate(anchors):
                nxt = anchors[(i + 1) % n]
                has = bool(a.cout or nxt.cin)
                kw = dict(x=a.x, y=a.y, point_type=curve if has else corner,
                          is_grade_point=True)
                if has:
                    c1 = a.cout or (a.x, a.y)
                    c2 = nxt.cin or (nxt.x, nxt.y)
                    kw.update(ctrl_x=c1[0], ctrl_y=c1[1], ctrl2_x=c2[0], ctrl2_y=c2[1])
                pts.append(PatternPoint(**_ctor_kwargs(PatternPoint, kw)))
        else:
            anchor_xy = {(round(a.x, 3), round(a.y, 3)) for a in anchors}
            for x, y in _dedupe(_flatten(anchors)):
                pts.append(PatternPoint(**_ctor_kwargs(PatternPoint, dict(
                    x=x, y=y, point_type=corner,
                    is_grade_point=(round(x, 3), round(y, 3)) in anchor_xy))))
        if len(pts) < 3:
            raise GeminiImportError(f"Piece '{gp.name}' has fewer than 3 valid points.")
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        gl = _make_grainline(sample, w, h)
        pos = _make_position(sample, gp, scale)
        if int_ids:
            pid: Any = next_int
            next_int += 1
        else:
            pid = f"gem_{uuid.uuid4().hex[:10]}"
        base = re.sub(r"[^A-Za-z0-9]+", "", gp.name).upper()[:10] or "PIECE"
        code, k = base, 1
        while code in codes:
            k += 1
            code = f"{base}{k}"
        codes.add(code)
        kwargs = dict(id=pid, name=gp.name, code=code, points=pts, internal_lines=[],
                      seam_allowance_mm=SEAM_ALLOWANCE_MM, position=pos, grainline=gl)
        out.append(PatternPiece(**_ctor_kwargs(PatternPiece, kwargs)))
    return out


def _make_position(sample: Any, gp: GeminiPiece, scale: float) -> Any:
    xy = (0.0, 0.0)
    if gp.layout_offset:
        xy = (gp.layout_offset[0] * scale, gp.layout_offset[1] * scale)
    pos = getattr(sample, "position", None)
    if isinstance(pos, dict):
        return {"x": xy[0], "y": xy[1]}
    if isinstance(pos, list):
        return [xy[0], xy[1]]
    return xy


def _make_grainline(sample: Any, w: float, h: float) -> Any:
    """Horizontal grainline through the piece centre (mimics existing format)."""
    x1, x2, y = w * 0.1, w * 0.9, h / 2.0
    gl = getattr(sample, "grainline", None)
    if isinstance(gl, dict):
        keys = list(gl.keys())
        if {"x1", "y1", "x2", "y2"} <= set(keys):
            return {**gl, "x1": x1, "y1": y, "x2": x2, "y2": y}
        if {"start", "end"} <= set(keys):
            return {**gl, "start": (x1, y), "end": (x2, y)}
    if isinstance(gl, list):
        return [(x1, y), (x2, y)]
    return ((x1, y), (x2, y))

parse_gemini_file = import_gemini_file
