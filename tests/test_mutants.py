"""The mutation report must flag a mutation no test catches (positive control for `incentive-ci mutants`), count a caught one, and
accept a survivor only when it is listed in --known."""
import contextlib
import io
import os
import tempfile
import unittest

from incentive_ci import mutants
from incentive_ci.cli import main

TEST = '''import os
def test_rule():
    assert os.environ.get("INCENTIVE_CI_MUTATION") != "demo:break"
'''


class TestMutationReport(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "demo")
        os.makedirs(self.path)
        with open(os.path.join(self.path, "test_demo.py"), "w") as f:
            f.write(TEST)
        mutants.declare("demo:break", "breaks the rule", "demo.py L1")
        mutants.declare("demo:noop", "changes nothing a test checks", "demo.py L2")

    def tearDown(self):
        for n in ("demo:break", "demo:noop"):
            mutants.REGISTRY.pop(n, None)

    def report(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = main(["mutants", self.path, *extra])
        return rc, out.getvalue()

    def test_survivor_fails_the_report(self):
        rc, out = self.report()
        self.assertEqual(rc, 1)
        self.assertIn("| `demo:noop` | changes nothing a test checks | demo.py L2 | SURVIVED |", out)
        self.assertIn("| `demo:break` | breaks the rule | demo.py L1 | caught | test_rule |", out)
        self.assertIn("1 of 2 mutations caught.", out)

    def test_a_folder_with_spaces(self):
        new = os.path.join(self.dir, "John Doe - work", "demo")
        os.makedirs(os.path.dirname(new))
        os.rename(self.path, new)
        self.path = new
        self.assertIn("| caught | test_rule |", self.report()[1])

    def test_names_out_of_any_path(self):
        for line, name in {"FAILED C::Users::runneradmin::AppData::Local::Temp::t::demo::test_demo.py::test_rule - assert 1": "test_rule",
                           "FAILED C:\\Users\\John Doe\\demo\\test_demo.py::test_rule - AssertionError: a::b - c": "test_rule",
                           "C:/Users/me/test_demo.py::TestIt::test_rule": "TestIt::test_rule",
                           "XFAIL ../a b/test_demo.py::test_rule[2 - x y] - KNOWN: why": "test_rule[2 - x y]",
                           "test_demo.py::test_rule[no-service]": "test_rule[no-service]", "test_rule": "test_rule"}.items():
            self.assertEqual(mutants.test_name(line), name, line)

    def test_known_survivor_passes(self):
        rc, out = self.report("--known", "demo:noop")
        self.assertEqual(rc, 0)
        self.assertIn("known survivor", out)


if __name__ == "__main__":
    unittest.main()
