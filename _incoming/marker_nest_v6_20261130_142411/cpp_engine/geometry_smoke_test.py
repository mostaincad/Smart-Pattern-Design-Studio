import ctypes
import sys

dll_path = sys.argv[1]
lib = ctypes.CDLL(dll_path)

DoublePtr = ctypes.POINTER(ctypes.c_double)

lib.markernest_engine_health.restype = ctypes.c_int
lib.markernest_engine_version.restype = ctypes.c_char_p

lib.mn_polygons_overlap.argtypes = [
    DoublePtr, DoublePtr, ctypes.c_int,
    DoublePtr, DoublePtr, ctypes.c_int
]
lib.mn_polygons_overlap.restype = ctypes.c_int

lib.mn_polygon_bounds.argtypes = [
    DoublePtr, DoublePtr, ctypes.c_int,
    DoublePtr, DoublePtr, DoublePtr, DoublePtr
]
lib.mn_polygon_bounds.restype = ctypes.c_int

def polygon(values):
    xs = (ctypes.c_double * len(values))(*[p[0] for p in values])
    ys = (ctypes.c_double * len(values))(*[p[1] for p in values])
    return xs, ys

def overlap(a, b):
    ax, ay = polygon(a)
    bx, by = polygon(b)
    return lib.mn_polygons_overlap(ax, ay, len(a), bx, by, len(b))

if lib.markernest_engine_health() != 1:
    raise RuntimeError("Engine health failed")

print("ENGINE:", lib.markernest_engine_version().decode())

# Overlapping rectangles
a = [(0,0),(10,0),(10,10),(0,10)]
b = [(5,5),(15,5),(15,15),(5,15)]
assert overlap(a,b) == 1, "Overlap test failed"

# Separate rectangles
c = [(20,0),(30,0),(30,10),(20,10)]
assert overlap(a,c) == 0, "Separation test failed"

# Fully contained rectangle
d = [(2,2),(8,2),(8,8),(2,8)]
assert overlap(a,d) == 1, "Containment test failed"

# Edge-touching rectangles: no positive-area overlap
e = [(10,0),(20,0),(20,10),(10,10)]
assert overlap(a,e) == 0, "Touching test failed"

# Bounding box test
ax, ay = polygon(a)
values = [ctypes.c_double() for _ in range(4)]
assert lib.mn_polygon_bounds(
    ax, ay, len(a),
    ctypes.byref(values[0]), ctypes.byref(values[1]),
    ctypes.byref(values[2]), ctypes.byref(values[3])
) == 1

assert [v.value for v in values] == [0,0,10,10]

print("PASS: Overlap test")
print("PASS: Separation test")
print("PASS: Containment test")
print("PASS: Edge-touch test")
print("PASS: Bounding-box test")
print("ALL GEOMETRY SMOKE TESTS PASSED")
