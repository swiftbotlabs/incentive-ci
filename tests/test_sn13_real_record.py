"""The port must keep reproducing the recorded run of SN13's OWN code (examples/sn13/real/results/, data-universe @588031c, run in a
sandbox). This test runs only the port; it never imports SN13. If a change to the port moves any share or any raw weight by more than
1e-6 (relative, for weights) from what SN13's own code produced, it fails. Positive control: a recorded file with one weight moved by
1e-4 must be reported as different."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL = os.path.join(ROOT, "examples", "sn13", "real")
REC = os.path.join(REAL, "results")


def compare(*args):
    return subprocess.run([sys.executable, "-I", os.path.join(REAL, "compare.py"), *args], capture_output=True, text=True)


class TestPortMatchesSN13OwnCode(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        p = subprocess.run([sys.executable, "-I", os.path.join(REAL, "run_real.py"), "--ic", ROOT, "--adapter", "port", "suite",
                            "--out", cls.tmp.name, "--tag", "port"], capture_output=True, text=True)
        cls.rc, cls.log = p.returncode, p.stdout + p.stderr

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def files(self):
        return (os.path.join(self.tmp.name, "rows-port.json"), os.path.join(REC, "rows-real-unit.json"),
                os.path.join(self.tmp.name, "weights-port.json"), os.path.join(REC, "weights-real-unit.json"))

    def test_same_test_outcomes(self):
        self.assertEqual(self.rc, 0, self.log[-2000:])
        port = json.load(open(os.path.join(self.tmp.name, "outcomes-port.json")))["outcomes"]
        real = json.load(open(os.path.join(REC, "outcomes-real-unit.json")))["outcomes"]
        self.assertTrue(port)
        self.assertEqual(port, real)

    def test_same_shares_and_weights(self):
        self.assertEqual(self.rc, 0, self.log[-2000:])
        rp, rr, wp, wr = self.files()
        p = compare(rp, rr, "--weights", wp, wr)
        self.assertEqual(p.returncode, 0, p.stdout[-3000:])
        self.assertIn("0 over 1e-06", p.stdout)

    def test_positive_control_a_moved_weight_is_caught(self):
        self.assertEqual(self.rc, 0, self.log[-2000:])
        rp, rr, wp, wr = self.files()
        w = json.load(open(wr))
        hk = next(h for h, v in w[0].items() if v > 0)
        w[0][hk] *= 1 + 1e-4
        bad = os.path.join(self.tmp.name, "weights-moved.json")
        json.dump(w, open(bad, "w"))
        p = compare(rp, rr, "--weights", wp, bad)
        self.assertEqual(p.returncode, 1, p.stdout[-3000:])


if __name__ == "__main__":
    unittest.main()
