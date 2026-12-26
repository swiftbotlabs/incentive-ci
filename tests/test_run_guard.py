"""`incentive-ci run` must not report success when no test body actually ran.

The companion to the importorskip guard: a failed install (or any reason the generated files all skip) makes pytest collect only
skips, and `pytest.main` returns 0 — a green check though nothing ran. `incentive-ci run` must exit non-zero in that case, so CI,
where the package is meant to be installed, goes red and visible. A legitimate all-xfail suite (bodies ran) stays green.
"""
import os
import subprocess
import sys
import tempfile
import unittest


def write(d, name, body):
    with open(os.path.join(d, name), "w") as f:
        f.write(body)


def run(path):
    env = {k: v for k, v in os.environ.items() if k != "INCENTIVE_CI_MUTATION"}
    p = subprocess.run([sys.executable, "-m", "incentive_ci.cli", "run", path, "--tb=no"],
                       env=env, capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout + p.stderr


class RunGuard(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.d, ignore_errors=True))

    def test_all_skipped_is_not_a_pass(self):
        """Collected but every test skipped: pytest would exit 0; `incentive-ci run` must not."""
        write(self.d, "test_s.py",
              "import pytest\n"
              "@pytest.mark.skip(reason='x')\ndef test_a(): assert True\n"
              "@pytest.mark.skip(reason='x')\ndef test_b(): assert True\n")
        rc, out = run(self.d)
        self.assertNotEqual(rc, 0, out)
        self.assertIn("no incentive tests ran", out)
        self.assertIn("skipped", out)

    def test_importorskip_whole_module_is_not_a_pass(self):
        """A module skipped by importorskip (the failed-install shape) collects nothing runnable: must be non-zero, not green."""
        write(self.d, "test_s.py",
              "import pytest\n"
              "pytest.importorskip('a_module_that_is_not_installed_xyz')\n"
              "def test_a(): assert True\n")
        rc, out = run(self.d)
        self.assertNotEqual(rc, 0, out)

    def test_all_xfail_is_a_pass(self):
        """Strict xfails run their body (a real guard), so an all-xfail suite is a legitimate green and the guard stays silent."""
        write(self.d, "test_x.py",
              "import pytest\n"
              "@pytest.mark.xfail(strict=True, reason='KNOWN')\ndef test_known(): assert False\n")
        rc, out = run(self.d)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("no incentive tests ran", out)
        self.assertIn("xfailed", out)

    def test_a_passing_test_is_a_pass(self):
        write(self.d, "test_p.py", "def test_ok(): assert True\n")
        rc, out = run(self.d)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("no incentive tests ran", out)

    def test_a_failing_test_still_fails(self):
        write(self.d, "test_f.py", "def test_bad(): assert False\n")
        rc, out = run(self.d)
        self.assertEqual(rc, 1, out)


if __name__ == "__main__":
    unittest.main()
