from enum import Enum


class LengthUnit(Enum):
    MM = "mm"
    CM = "cm"
    M = "m"
    INCH = "inch"

TO_MM = {
    LengthUnit.MM: 1.0,
    LengthUnit.CM: 10.0,
    LengthUnit.M: 1000.0,
    LengthUnit.INCH: 25.4,
}

def to_mm(value: float, unit: LengthUnit) -> float:
    return float(value) * TO_MM[unit]

def from_mm(value_mm: float, unit: LengthUnit) -> float:
    return float(value_mm) / TO_MM[unit]

def parse_unit(unit_str: str) -> LengthUnit:
    u = unit_str.strip().lower()
    if u in ("cm", "centimeter"):
        return LengthUnit.CM
    if u in ("inch", "in", "inches"):
        return LengthUnit.INCH
    if u in ("m", "meter"):
        return LengthUnit.M
    return LengthUnit.MM
