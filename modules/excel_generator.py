import re

import openpyxl

from core.spd_model import PatternNode, PatternPiece


def parse_measurement(val, unit="CM") -> float:
    if val is None:
        return 0.0
    s = str(val).strip()
    if not s:
        return 0.0
    total = 0.0
    parts = s.split()
    for p in parts:
        if "/" in p:
            num, den = p.split("/")
            total += float(num) / float(den)
        else:
            clean = re.sub(r"[^0-9.]", "", p)
            if clean:
                total += float(clean)
    return round(total * 25.4 if unit.upper() == "INCH" else total * 10.0, 2)

def generate_from_excel(filepath: str, unit: str = "CM") -> list:
    wb = openpyxl.load_workbook(filepath, data_only=True)
    sheet = wb.active
    meas = {}
    for row in sheet.iter_rows(values_only=True):
        if row and len(row) >= 2 and row:
            key = str(row).strip().upper()
            val = parse_measurement(row, unit)
            if val > 0:
                meas[key] = val

    # Default fallback dimensions in mm if keys vary
    length = meas.get("BODY LENGTH", meas.get("HPS LENGTH", 700.0))
    chest = meas.get("HALF CHEST", meas.get("CHEST", 520.0))
    shoulder = meas.get("ACROSS SHOULDER", meas.get("SHOULDER", 440.0))
    neck_w = meas.get("NECK WIDTH", 190.0)
    front_drop = meas.get("FRONT NECK DROP", 85.0)
    back_drop = meas.get("BACK NECK DROP", 25.0)
    armhole = meas.get("ARMHOLE STRAIGHT", 230.0)

    half_chest = chest / 2.0
    half_sh = shoulder / 2.0
    half_neck = neck_w / 2.0

    front = PatternPiece(
        name="EXCEL_FRONT_BODY", code="EX-F01", fabric="SHELL",
        nodes=[
            PatternNode(0, front_drop, False, True, 0, -4),
            PatternNode(half_neck * 0.6, front_drop * 0.85, True, True, 2, -4),
            PatternNode(half_neck, 0, False, True, 4, -5),
            PatternNode(half_sh, 25, False, True, 8, -5),
            PatternNode(half_sh - 12, armhole * 0.65, True, True, 10, 0),
            PatternNode(half_chest, armhole, False, True, 14, 0),
            PatternNode(half_chest, length, False, True, 14, 15),
            PatternNode(0, length, False, True, 0, 15)
        ],
        grainline=((50, 120), (50, length - 80))
    )

    back = PatternPiece(
        name="EXCEL_BACK_BODY", code="EX-B01", fabric="SHELL",
        nodes=[
            PatternNode(half_chest + 80, back_drop, False, True, 0, -4),
            PatternNode(half_chest + 80 + half_neck * 0.6, back_drop * 0.85, True, True, 2, -4),
            PatternNode(half_chest + 80 + half_neck, 0, False, True, 4, -5),
            PatternNode(half_chest + 80 + half_sh, 25, False, True, 8, -5),
            PatternNode(half_chest + 80 + half_sh - 10, armhole * 0.65, True, True, 10, 0),
            PatternNode(half_chest * 2 + 80, armhole, False, True, 14, 0),
            PatternNode(half_chest * 2 + 80, length, False, True, 14, 15),
            PatternNode(half_chest + 80, length, False, True, 0, 15)
        ],
        grainline=((half_chest + 130, 120), (half_chest + 130, length - 80))
    )
    return [front, back]
