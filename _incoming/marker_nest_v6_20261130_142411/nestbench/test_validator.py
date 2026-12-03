import unittest
from validate import validate

SQ = [[0,0],[100,0],[100,100],[0,100]]
L = [[0,0],[100,0],[100,40],[40,40],[40,100],[0,100]]

def check(places, gap=0, shape=SQ, qty=2, rot=(0,180), unplaced=()):
    case = dict(fabric_width=500, spacing=gap,
                pieces=[dict(id="a", points=shape, quantity=qty, rotations=list(rot))])
    res = dict(placements=[dict(id="a", x=p[0], y=p[1], rotation=p[2] if len(p) > 2 else 0)
                           for p in places], unplaced=list(unplaced))
    return validate(case, res)

class T(unittest.TestCase):
    def test_touching_is_ok(self):
        r = check([(0,0),(100,0)]); self.assertTrue(r["valid"]); self.assertEqual(r["efficiency_pct"], 100*20000/(500*200))
    def test_overlap(self): self.assertFalse(check([(0,0),(99,0)])["valid"])
    def test_identical_position(self): self.assertFalse(check([(0,0),(0,0)])["valid"])
    def test_concave_interlock_ok(self): self.assertTrue(check([(0,0),(140,140,180)], shape=L)["valid"])
    def test_concave_collision(self): self.assertFalse(check([(0,0),(130,130,180)], shape=L)["valid"])
    def test_spacing_short(self): self.assertFalse(check([(0,0),(102,0)], gap=3)["valid"])
    def test_spacing_exact(self): self.assertTrue(check([(0,0),(103,0)], gap=3)["valid"])
    def test_outside_width(self): self.assertFalse(check([(0,0),(0,450)])["valid"])
    def test_bad_rotation(self): self.assertFalse(check([(0,0),(300,0,90)])["valid"])
    def test_missing(self): self.assertFalse(check([(0,0)])["valid"])
    def test_extra(self): self.assertFalse(check([(0,0),(100,0),(200,0)])["valid"])
    def test_false_unplaced(self): self.assertFalse(check([(0,0)], unplaced=["a"])["valid"])
    def test_containment(self):
        case = dict(fabric_width=500, pieces=[dict(id="big", points=SQ, quantity=1),
            dict(id="small", points=[[0,0],[10,0],[10,10],[0,10]], quantity=1)])
        res = dict(placements=[dict(id="big",x=0,y=0), dict(id="small",x=40,y=40)])
        self.assertFalse(validate(case, res)["valid"])

if __name__ == "__main__":
    unittest.main()
