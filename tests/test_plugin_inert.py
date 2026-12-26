"""The pytest11 plugin must be completely inert in anybody else's pytest run.

incentive_ci is a pytest11 entry point, so once the package is installed its plugin loads in EVERY pytest session on the
machine, including projects that have nothing to do with incentive-ci. The "no test body ran -> not a pass" guard (0.4.8)
must therefore fire ONLY for our own `incentive-ci run`; for a plain `pytest` it must change nothing.

Each inertness test runs a plain `pytest` (with the plugin loaded, as it is when installed) in a throwaway project and
compares its exit code with the same run under `-p no:incentive_ci` (plugin disabled). They must be identical. The last
two tests confirm our own command still behaves: `incentive-ci run` on an all-skipped suite is non-zero, and
`incentive-ci run --collect-only` is zero.
"""
import os
import subprocess
import sys
import tempfile
import unittest


def write(d, name, body):
    with open(os.path.join(d, name), "w") as f:
        f.write(body)


def _env():
    # A clean environment: never inherit a mutation flag or an xdist-worker marker from the caller.
    return {k: v for k, v in os.environ.items()
            if k not in ("INCENTIVE_CI_MUTATION", "INCENTIVE_CI_EDIT", "PYTEST_XDIST_WORKER")}


def plain_pytest(path, *extra):
    """Run a plain `pytest` the way a normal user would (plugin auto-loaded because the package is installed)."""
    cmd = [sys.executable, "-m", "pytest", path, "-p", "no:cacheprovider", "--tb=no", *extra]
    p = subprocess.run(cmd, env=_env(), capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout + p.stderr


def incentive_run(path, *extra):
    cmd = [sys.executable, "-m", "incentive_ci.cli", "run", path, "--tb=no", *extra]
    p = subprocess.run(cmd, env=_env(), capture_output=True, text=True, timeout=300)
    return p.returncode, p.stdout + p.stderr


class PluginInert(unittest.TestCase):
    """For a project that does NOT use incentive-ci, the plugin must not change the exit code of plain pytest."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.d, ignore_errors=True))

    def assert_same_as_without_plugin(self, *extra):
        """Plain pytest WITH our plugin must exit exactly as it does WITHOUT it (-p no:incentive_ci)."""
        with_rc, with_out = plain_pytest(self.d, *extra)
        without_rc, without_out = plain_pytest(self.d, "-p", "no:incentive_ci", *extra)
        self.assertEqual(
            with_rc, without_rc,
            f"plugin changed the exit code (with={with_rc}, without={without_rc})\n"
            f"--- with plugin ---\n{with_out}\n--- without plugin ---\n{without_out}")
        # And the plugin must never leave its "not a pass" line in someone else's run.
        self.assertNotIn("no incentive tests ran", with_out)
        return with_rc

    def test_collect_only_unchanged(self):
        """Editors run --collect-only constantly; the plugin must not turn it red."""
        write(self.d, "test_c.py", "def test_a(): assert True\n")
        rc = self.assert_same_as_without_plugin("--collect-only")
        self.assertEqual(rc, 0)

    def test_all_skipped_unchanged(self):
        """A suite where every test skips exits 0 for plain pytest; the plugin must not change that."""
        write(self.d, "test_s.py",
              "import pytest\n"
              "@pytest.mark.skip(reason='x')\ndef test_a(): assert True\n"
              "@pytest.mark.skip(reason='x')\ndef test_b(): assert True\n")
        rc = self.assert_same_as_without_plugin()
        self.assertEqual(rc, 0)

    def test_no_tests_found_unchanged(self):
        """No tests collected: plain pytest exits 5 (nothing to run); the plugin must not change that."""
        write(self.d, "test_empty.py", "x = 1  # no test functions\n")
        rc = self.assert_same_as_without_plugin()
        self.assertEqual(rc, 5)

    def test_normal_pass_unchanged(self):
        write(self.d, "test_p.py", "def test_ok(): assert True\n")
        rc = self.assert_same_as_without_plugin()
        self.assertEqual(rc, 0)

    def test_normal_failure_unchanged(self):
        write(self.d, "test_f.py", "def test_bad(): assert False\n")
        rc = self.assert_same_as_without_plugin()
        self.assertEqual(rc, 1)


class OwnCommandStillGuards(unittest.TestCase):
    """The guard must still protect our own `incentive-ci run`."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.d, ignore_errors=True))

    def test_run_all_skipped_is_not_a_pass(self):
        write(self.d, "test_s.py",
              "import pytest\n"
              "@pytest.mark.skip(reason='x')\ndef test_a(): assert True\n")
        rc, out = incentive_run(self.d)
        self.assertNotEqual(rc, 0, out)
        self.assertIn("no incentive tests ran", out)

    def test_run_collect_only_is_zero(self):
        write(self.d, "test_c.py", "def test_a(): assert True\n")
        rc, out = incentive_run(self.d, "--collect-only")
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
