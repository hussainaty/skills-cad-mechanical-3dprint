import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import sheet_metal as sm  # noqa: E402


class Formulas(unittest.TestCase):
    def test_textbook_90_degree_bend(self):
        # T 2, R 2, K 0.44: BA = pi/2 (2 + 0.88) = 4.524; OSSB = tan45 (2 + 2) = 4; BD = 8 - 4.524 = 3.476
        b = sm.bend(2, 2, 90, 0.44)
        self.assertAlmostEqual(b["BA"], math.pi / 2 * 2.88, places=9)
        self.assertAlmostEqual(b["OSSB"], 4.0, places=9)
        self.assertAlmostEqual(b["BD"], 8 - math.pi / 2 * 2.88, places=9)

    def test_outside_and_inside_dims_agree(self):
        # U-channel 50/80/50 to the outside mould lines is 48/76/48 to the inside ones (T less per bend side)
        t, r, k = 2.0, 2.0, 0.44
        out, _ = sm.flat_length(t, r, [50, 80, 50], [90, 90], k, "outside")
        ins, _ = sm.flat_length(t, r, [48, 76, 48], [90, 90], k, "inside")
        self.assertAlmostEqual(out, ins, places=9)
        self.assertAlmostEqual(out, 180 - 2 * (8 - math.pi / 2 * 2.88), places=9)

    def test_flat_part(self):
        length, bends = sm.flat_length(1.5, 1, [120], [], 0.4)
        self.assertEqual((length, bends), (120, []))

    def test_k_factor_table(self):
        self.assertEqual(sm.k_factor(0.5, 2), 0.33)
        self.assertEqual(sm.k_factor(2, 1), 0.40)
        self.assertEqual(sm.k_factor(10, 1), 0.50)


class Rules(unittest.TestCase):
    def ids(self, res, status):
        return {r["id"] for r in res if r["status"] == status}

    def test_good_bracket(self):
        res, _ = sm.checks(2, 2, [30, 60, 30], [90, 90], 0.44, "mild-steel", [9], None, "outside")
        self.assertEqual(self.ids(res, "FAIL") | self.ids(res, "WARN"), set(), res)

    def test_cracking_radius(self):
        res, _ = sm.checks(3, 2, [40, 40], [90], 0.4, "aluminium-6061-t6", [], None, "outside")
        self.assertIn("min-radius", self.ids(res, "FAIL"))

    def test_short_flange_and_hole(self):
        res, _ = sm.checks(2, 2, [6, 60], [90], 0.44, "mild-steel", [3], None, "outside")
        self.assertEqual(self.ids(res, "FAIL"), {"flange", "hole-to-bend"})

    def test_hem_is_refused_instead_of_given_a_wild_length(self):
        for ang, dims in (("180", "inside"), ("179.9", "outside"), ("0", "outside"), ("-90", "inside")):
            self.assertEqual(sm.main(["--t", "1", "--r", "1", "--flanges", "30,30", f"--angles={ang}", "--dims", dims]), 2)

    def test_cli(self):
        self.assertEqual(sm.main(["--t", "2", "--r", "2", "--flanges", "30,60,30", "--angles", "90,90"]), 0)
        self.assertEqual(sm.main(["--t", "2", "--r", "2", "--flanges", "30,60", "--angles", "90,90"]), 2)
        self.assertEqual(sm.main(["--t", "2", "--r", "1", "--flanges", "5,60", "--angles", "90"]), 1)


if __name__ == "__main__":
    unittest.main()
