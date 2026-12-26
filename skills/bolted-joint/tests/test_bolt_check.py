import contextlib
import io
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bolt_check as b


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = b.main([str(a) for a in argv])
        except SystemExit as e:
            code = e.code
    return code, out.getvalue() + err.getvalue()


M10 = ("joint", "--d", 10, "--pitch", 1.5, "--proof", 580, "--tensile", 800)


def status(text, name):
    return next(l.split()[0] for l in text.splitlines() if l.split()[1:2] == [name])


class Formulas(unittest.TestCase):
    def test_nasa_table_of_torque_coefficients(self):
        for mu, k in ((0.05, 0.074), (0.10, 0.133), (0.15, 0.189), (0.20, 0.250)):   # RP-1228 table VI
            self.assertAlmostEqual(b.torque_coefficient(0.5, 1 / 20, mu, mu), k, delta=0.003)       # 1/2-20 bolt
            self.assertAlmostEqual(b.torque_coefficient(0.5, 1 / 13, mu, mu), k, delta=0.01)        # coarse thread: a little more

    def test_stress_area_matches_the_metric_table(self):
        for d, p, area in ((6, 1, 20.1), (10, 1.5, 58.0), (16, 2, 157), (24, 3, 353)):   # ISO 898-1
            self.assertAlmostEqual(b.stress_area(d, p), area, delta=area * 0.005)

    def test_pullout_by_hand(self):
        self.assertAlmostEqual(b.pullout(10, 1.5, 180, 15), math.pi * 9.02575 * 180 * 15 / 3, places=3)

    def test_shear_group_by_hand(self):
        # four bolts on an 80 mm square, 10 kN down, 160 mm right of the centroid
        f, m = b.shear_group([(0, 0), (80, 0), (0, 80), (80, 80)], (0, -10), (200, 40))
        self.assertAlmostEqual(m, -1600)
        self.assertAlmostEqual(f[1], math.hypot(5, 7.5))      # 1600*40/12800 = 5 each way, 2.5 direct
        self.assertAlmostEqual(f[0], math.hypot(5, 2.5))

    def test_shear_group_is_in_balance(self):
        bolts, load, at = [(0, 0), (50, 10), (20, 90)], (3, -7), (150, 60)
        f, m = b.shear_group(bolts, load, at)
        self.assertEqual(len(f), 3)
        self.assertAlmostEqual(b.shear_group(bolts, load, (70 / 3, 100 / 3))[0][0], math.hypot(3, 7) / 3)

    def test_bracket_is_in_balance(self):
        t = b.bracket([(40, 2), (120, 2)], 1.2, 0)
        self.assertAlmostEqual(sum(2 * f * r for f, r in zip(t, (40, 120))), 1200)
        self.assertAlmostEqual(t[1], 3 * t[0])


class Joint(unittest.TestCase):
    def test_good_joint(self):
        code, out = run(*M10, "--torque", 35, "--mu", 0.12, "--tension", 3, "--shear", 1, "--slip-mu", 0.2, "--edge", 20, "--spacing", 40)
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL", out)

    def test_dry_guess_on_an_oiled_bolt_overtightens(self):
        self.assertEqual(run(*M10, "--torque", 55, "--K", 0.2)[0], 1)     # 27.5 kN + 25 % is above 33.6 kN proof
        self.assertEqual(run(*M10, "--torque", 45, "--K", 0.2)[0], 0)
        self.assertEqual(run(*M10, "--torque", 45, "--K", 0.12)[0], 1)

    def test_loose_joint_opens(self):
        code, out = run(*M10, "--torque", 10, "--K", 0.2, "--tension", 4)
        self.assertEqual((code, status(out, "separation"), status(out, "tightening")), (1, "FAIL", "PASS"))

    def test_known_share_is_used_both_ways(self):
        _, out = run(*M10, "--preload", 20, "--scatter", 0, "--tension", 10, "--sf", 1, "--share", 0.25)
        self.assertIn("22.5 of", out)
        self.assertIn("against 7.5 kN", out)

    def test_open_joint_puts_the_whole_load_on_the_bolt(self):
        _, out = run(*M10, "--preload", 1, "--scatter", 0, "--tension", 30, "--sf", 1, "--share", 0.1)
        self.assertIn("30.0 of", out)

    def test_soft_threads(self):
        code, out = run(*M10, "--preload", 25, "--engage", 8, "--hole-shear", 120)
        self.assertEqual((code, status(out, "thread-pullout")), (1, "FAIL"))
        code, out = run(*M10, "--preload", 20, "--engage", 20, "--hole-shear", 180)
        self.assertEqual((code, status(out, "thread-length")), (0, "WARN" if b.pullout(10, 1.5, 180, 20) < b.stress_area(10, 1.5) * 800 else "PASS"))

    def test_slip_and_combined_load(self):
        code, out = run(*M10, "--preload", 10, "--shear", 5, "--slip-mu", 0.2, "--plate", 6, "--plate-tensile", 400)
        self.assertEqual((code, status(out, "slip"), status(out, "bearing")), (0, "WARN", "PASS"))
        self.assertEqual(status(run(*M10, "--preload", 25, "--shear", 22)[1], "shear-and-tension"), "FAIL")

    def test_edge(self):
        self.assertEqual(run(*M10, "--preload", 10, "--edge", 14)[0], 1)
        self.assertIn("WARN edge", run(*M10, "--preload", 10, "--edge", 17)[1])

    def test_usage_errors(self):
        for extra in (("--torque", 40), ("--torque", 40, "--mu", 0.1, "--K", 0.2), ("--preload", 10, "--share", 2),
                      ("--preload", 10, "--engage", 5), ("--preload", "nan"), ("--preload", -5), ("--preload", 10, "--K", 0.2), ()):
            self.assertEqual(run(*M10, *extra)[0], 2, extra)
        for rows in ("0x4", "40x0", "40x-2 50x2", "-40x2", "nanx2", "40"):
            self.assertEqual(run("bracket", f"--rows={rows}", "--moment", 1)[0], 2, rows)
        self.assertEqual(run("bracket", "--rows", "40x2", "--moment", "nan")[0], 2)
        self.assertEqual(run("shear-group", "--bolts", "0,0 nan,1", "--load", "1,0", "--at", "0,50")[0], 2)
        self.assertEqual(run("--json", Path("no", "such", "folder.json"), *M10, "--preload", 10)[0], 2)
        self.assertEqual(run("shear-group", "--bolts", "0,0 0,0", "--load", "1,0", "--at", "0,50")[0], 2)

    def test_group_commands(self):
        code, out = run("shear-group", "--bolts", "0,0 80,0 0,80 80,80", "--load=0,-10", "--at", "200,40")
        self.assertEqual(code, 0)
        self.assertIn("9.01 kN", out)
        self.assertEqual(run("shear-group", "--bolts", "0,0 80,0", "--load", "-5,0", "--at", "-40,0")[0], 0)
        self.assertIn("4.50 kN", run("bracket", "--rows", "40x2 120x2", "--moment", 1.2)[1])


if __name__ == "__main__":
    unittest.main()
