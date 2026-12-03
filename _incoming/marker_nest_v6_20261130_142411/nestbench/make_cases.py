"""Writes SYNTHETIC test cases (not real garment patterns)."""
import json, math
from pathlib import Path

def rect(w, h): return [[0,0],[w,0],[w,h],[0,h]]
def piece(i, pts, q=0, mq=0, rot=(0,180)):
    return dict(id=i, points=pts, quantity=q, mirrored_quantity=mq, rotations=list(rot))
def curve(cx, cy, rx, ry, a0, a1, n=8):
    return [[round(cx+rx*math.cos(math.radians(a0+(a1-a0)*k/n)),3),
             round(cy+ry*math.sin(math.radians(a0+(a1-a0)*k/n)),3)] for k in range(n+1)]

body = [[0,0],[720,0],[720,90]] + curve(720,200,170,110,270,180)[1:] + [[550,360]] \
       + curve(720,360,170,110,180,90)[1:] + [[720,560],[0,560]]
sleeve = [[0,90],[160,0]] + curve(160,220,120,220,270,450,12)[1:] + [[0,350]]
collar = [[0,0],[60,0],[75,220],[60,440],[0,440],[22,220]]
shirt = [piece("front", body, 6), piece("back", body, 6),
         piece("sleeve", sleeve, 6, 6), piece("collar", collar, 6)]
cases = {
 "01_exact_fit": dict(fabric_width=1000, spacing=0, pieces=[piece("sq", rect(250,250), 16)]),
 "02_spacing": dict(fabric_width=1000, spacing=3, pieces=[piece("r", rect(300,200), 20)]),
 "03_shirt_synthetic": dict(fabric_width=1500, spacing=2, pieces=shirt),
 "04_one_way_fabric": dict(fabric_width=1500, spacing=2,
     pieces=[dict(p, rotations=[0]) for p in shirt]),
 "05_too_wide_piece": dict(fabric_width=800, spacing=0,
     pieces=[piece("ok", rect(200,200), 4), piece("wide", rect(900,900), 1)]),
 "06_load_240_pieces": dict(fabric_width=1600, spacing=2,
     pieces=[dict(p, quantity=p["quantity"]*8, mirrored_quantity=p["mirrored_quantity"]*8) for p in shirt]),
}
Path("cases").mkdir(exist_ok=True)
for name, c in cases.items():
    Path(f"cases/{name}.json").write_text(json.dumps(c), encoding="utf-8")
