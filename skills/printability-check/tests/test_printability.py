import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import printability as pr  # noqa: E402


def box(x0, y0, z0, x1, y1, z1):
    """12 outward-facing triangles (counter-clockwise seen from outside)."""
    p = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    tris = []
    for a, b, c, d in quads:
        tris += [(p[a], p[b], p[c]), (p[a], p[c], p[d])]
    return tris


def status(results, cid):
    return {r["id"]: r["status"] for r in results}[cid]


class Mesh(unittest.TestCase):
    def test_clean_cube(self):
        r, s = pr.analyse(box(0, 0, 0, 20, 20, 20))
        self.assertEqual({x["status"] for x in r}, {"PASS"}, r)
        self.assertAlmostEqual(s["volume_mm3"], 8000, places=3)

    def test_open_mesh_fails(self):
        r, _ = pr.analyse(box(0, 0, 0, 20, 20, 20)[:-2])
        self.assertEqual(status(r, "watertight"), "FAIL")
        self.assertEqual(status(r, "volume"), "WARN")

    def test_flipped_face_fails(self):
        t = box(0, 0, 0, 20, 20, 20)
        a, b, c = t[3]
        t[3] = (a, c, b)
        r, _ = pr.analyse(t)
        self.assertEqual(status(r, "normals"), "FAIL")

    def test_inside_out_volume_fails(self):
        r, _ = pr.analyse([(a, c, b) for a, b, c in box(0, 0, 0, 10, 10, 10)])
        self.assertEqual(status(r, "volume"), "FAIL")

    def test_bed_fit(self):
        r, _ = pr.analyse(box(0, 0, 0, 300, 50, 10))
        self.assertEqual(status(r, "bed-fit"), "FAIL")
        r, _ = pr.analyse(box(0, 0, 0, 50, 210, 10), bed=(220, 180, 200))   # 50x210 fits a 220x180 bed only after turning it 90 degrees
        self.assertEqual(status(r, "bed-fit"), "PASS")

    def test_overhang_mushroom(self):
        # a 10 mm stem with a 60x60 mm cap: the cap's underside hangs in the air
        r, s = pr.analyse(box(25, 25, 0, 35, 35, 30) + box(0, 0, 30, 60, 60, 35))
        self.assertEqual(status(r, "overhang"), "WARN")
        self.assertGreater(s["overhang_fraction"], 0.1)

    def test_thin_wall(self):
        r, _ = pr.analyse(box(0, 0, 0, 40, 40, 0.4))
        self.assertEqual(status(r, "thin-wall"), "WARN")
        r, _ = pr.analyse(box(0, 0, 0, 40, 40, 3))
        self.assertEqual(status(r, "thin-wall"), "PASS")

    def test_two_shells_and_units(self):
        r, s = pr.analyse(box(0, 0, 0, 10, 10, 10) + box(20, 0, 0, 30, 10, 10))
        self.assertEqual(s["shells"], 2)
        self.assertEqual(status(r, "shells"), "WARN")
        r, _ = pr.analyse(box(0, 0, 0, 0.05, 0.05, 0.02))          # a part drawn in metres
        self.assertEqual(status(r, "units"), "WARN")
        r, s = pr.analyse(box(0, 0, 0, 0.05, 0.05, 0.02), scale=1000)
        self.assertAlmostEqual(s["size_mm"][0], 50)


class Files(unittest.TestCase):
    def test_binary_and_ascii_and_bad(self):
        tris = box(0, 0, 0, 10, 10, 10)
        with tempfile.TemporaryDirectory() as d:
            b = Path(d, "b.stl")
            b.write_bytes(b"\0" * 80 + struct.pack("<I", len(tris)) + b"".join(
                struct.pack("<12fH", 0, 0, 0, *t[0], *t[1], *t[2], 0) for t in tris))
            a = Path(d, "a.stl")
            a.write_text("solid x\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join(f"vertex {v[0]} {v[1]} {v[2]}\n" for v in t)
                                               + "endloop\nendfacet\n" for t in tris) + "endsolid x\n", encoding="utf-8")
            bad = Path(d, "bad.stl"); bad.write_text("hello" * 30, encoding="utf-8")
            self.assertEqual(len(pr.read_stl(b)), 12)
            self.assertEqual(len(pr.read_stl(a)), 12)
            self.assertEqual(pr.main([str(b)]), 0)
            self.assertEqual(pr.main([str(a), "--bed", "5x5x5"]), 1)
            self.assertEqual(pr.main([str(bad)]), 2)


if __name__ == "__main__":
    unittest.main()
