"""On GitHub Actions a failed incentive test must be readable on the run page without opening the log: one annotation per failure and
the earnings table in the job summary. Outside Actions nothing extra is printed or written."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST = '''
import pytest
class A:
    name = "demo"
    def weights(self, population, epochs):
        return {"honest": 1.0, "copy": 1.0}

@pytest.mark.parametrize("n", ["a,b:c"])
def test_copy_earns_less(incentive, n):
    r = incentive.simulate(A(), {"honest": 1, "copy": 1}, {"honest": ["honest"], "copy|er": ["copy"]}, label="copy <case>")
    assert r.share("copy|er") < r.share("honest"), "100% wrong\\n::error::injected"

def test_holds(incentive):
    assert True
'''


def run(actions: bool):
    with tempfile.TemporaryDirectory() as d:
        t, summary = os.path.join(d, "test_demo.py"), os.path.join(d, "summary.md")
        with open(t, "w") as f:
            f.write(TEST)
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY", "INCENTIVE_CI_MUTATION")}
        env.update(PYTHONPATH=ROOT, GITHUB_STEP_SUMMARY=summary, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        if actions:
            env["GITHUB_ACTIONS"] = "true"
        p = subprocess.run([sys.executable, "-m", "pytest", t, "-q", "-p", "incentive_ci.pytest_plugin", "-p", "no:cacheprovider"],
                           env=env, cwd=d, capture_output=True, text=True)
        return p.returncode, p.stdout, open(summary).read() if os.path.exists(summary) else None


class GitHubPage(unittest.TestCase):
    def test_failure_is_named_on_the_page(self):
        rc, out, summary = run(True)
        self.assertEqual(rc, 1, out)
        ann = [l for l in out.splitlines() if l.startswith("::")]
        self.assertEqual(len(ann), 1, ann)                                  # the message cannot start a second command
        self.assertTrue(ann[0].startswith("::error title=incentive-ci%3A test_copy_earns_less[a%2Cb%3Ac]::"), ann[0])
        self.assertIn("100%25 wrong", ann[0])
        self.assertIn("### Incentive CI: 1 failed", summary)
        self.assertIn("| copy &lt;case> | copy\\|er | 1 | 0.50000 | 0.50000 |", summary)

    def test_nothing_extra_outside_actions(self):
        rc, out, summary = run(False)
        self.assertEqual(rc, 1, out)
        self.assertNotIn("::error title", out)
        self.assertIsNone(summary)


if __name__ == "__main__":
    unittest.main()
