"""`incentive-ci init --scorer`: finding the function, the files it writes, and one end-to-end run on a small subnet whose layout is
nothing like the template's. The subnet has one planted hole (it pays copies) and imports bittensor submodules that are not installed."""
import ast
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from incentive_ci import init_scorer, scorer
from incentive_ci.cli import main

SCORING = '''import bittensor as bt
from bittensor.core.metagraph import AsyncMetagraph
from bittensor_wallet.wallet import Wallet
from .helpers import error


class Book:
    def __init__(self, alpha=0.5):
        self.alpha, self.ema = alpha, {}

    def update(self, answers: dict, truth: float):
        bt.logging.info("scoring")
        for h in set(self.ema) | set(answers):
            now = max(0.0, 1.0 - error(answers[h], truth)) if h in answers else 0.0
            self.ema[h] = self.alpha * now + (1 - self.alpha) * self.ema.get(h, 0.0)
        return {h: v ** 4 for h, v in self.ema.items() if h in answers}


def weights(answers: list[float]) -> list[float]:
    return [max(0.0, 1.0 - error(a, 0.5)) for a in answers]


async def later(answers: dict[str, float], *, truth: float = 0.5):
    return {h: max(0.0, 1.0 - error(a, truth)) for h, a in answers.items()}


def by_position(answers):
    return [1.0 / (i + 1) for i in range(len(answers))]


def two(answers, truth):
    return answers
'''
HELPERS = "def error(a, b):\n    return abs(a - b) * 2\n"
FILL = {
    'raise NotImplementedError\n\n\ndef garbage': 'return 0.5 + random.Random(f"{rnd}-{i}").uniform(-0.05, 0.05)\n\n\ndef garbage',
    'raise NotImplementedError\n\n\ndef baseline': 'return 9.0\n\n\ndef baseline',
    'import copy\n': 'import copy\nimport random\n',
}


def subnet(root, base=""):
    d = os.path.join(root, base, "mynet", "validator")
    os.makedirs(d)
    for rel, text in {"mynet/__init__.py": "", "mynet/validator/__init__.py": "", "mynet/validator/scoring.py": SCORING,
                      "mynet/validator/helpers.py": HELPERS}.items():
        with open(os.path.join(root, base, rel), "w") as f:
            f.write(text)
    return root


def call(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(["init", *args])
    return rc, out.getvalue(), err.getvalue()


def adapter(root, todo, edits=()):
    p = os.path.join(root, "tests/incentives/adapter.py")
    s = open(p).read()
    for a, b in [*FILL.items(), (f"TODO = {todo!r}", "TODO = []"), *edits]:
        assert s.count(a) == 1, (s.count(a), a)
        s = s.replace(a, b)
    open(p, "w").write(s)


def run(root, *extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("INCENTIVE_CI", "GITHUB_"))}
    env["PYTHONPATH"] = os.path.dirname(os.path.dirname(os.path.abspath(init_scorer.__file__)))
    p = subprocess.run([sys.executable, "-m", "incentive_ci.cli", "run", "tests/incentives", "-rfEx", "--tb=line", *extra], cwd=root, env=env,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


class Find(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = subnet(os.path.realpath(t.name))

    def test_kinds_of_function(self):
        f = lambda q: init_scorer.find(self.root, "mynet.validator.scoring:" + q)
        self.assertEqual((f("weights").required, f("weights").first_annotation), (["answers"], "list[float]"))
        self.assertEqual((f("later").required, f("later").is_async), (["answers"], True))
        self.assertEqual((f("Book.update").required, f("Book.update").needs_instance), (["answers", "truth"], True))

    def test_refusals_write_nothing(self):
        for spec, word in [("mynet.validator.scoring:nope", "Book.update"), ("mynet.nothing:f", "no readable"), ("../x:f", "wants"),
                           ("mynet.validator.scoring", "wants"), ("a:b;import os", "wants")]:
            rc, _, err = call(self.root, "--scorer", spec)
            self.assertEqual(rc, 2, spec)
            self.assertIn(word, err)
        self.assertFalse(os.path.exists(os.path.join(self.root, "tests")))

    def test_generated_files_parse_and_are_not_overwritten(self):
        for q in ("weights", "later", "Book.update", "two"):
            rc, out, err = call(self.root, "--scorer", "mynet.validator.scoring:" + q, "--force")
            self.assertEqual((rc, err), (0, ""))
            for n in ("adapter.py", "test_incentives.py"):
                ast.parse(open(os.path.join(self.root, "tests/incentives", n)).read())
        rc, _, err = call(self.root, "--scorer", "mynet.validator.scoring:weights")
        self.assertEqual(rc, 1)
        self.assertIn("refusing to overwrite", err)

    def test_gitlab(self):
        self.assertEqual(call(self.root, "--scorer", "mynet.validator.scoring:weights", "--ci", "gitlab")[0], 0)
        self.assertTrue(os.path.exists(os.path.join(self.root, ".gitlab/incentive-ci.yml")))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".github")))


class EndToEnd(unittest.TestCase):
    def make(self, q, base=""):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root = subnet(os.path.realpath(t.name), base)
        self.assertEqual(call(root, "--scorer", "mynet.validator.scoring:" + q)[0], 0)
        return root

    def test_unfilled_adapter_says_what_is_missing(self):
        rc, out = run(self.make("weights"))
        self.assertNotEqual(rc, 0)
        self.assertIn("fill in honest, garbage", out)

    def test_plain_function_finds_the_hole_and_known_keeps_it(self):
        root = self.make("weights", base="src")
        adapter(root, ["honest", "garbage"])
        rc, out = run(root)
        self.assertEqual(rc, 1, out)
        failed = {l.split("::")[1].split(" ")[0] for l in out.splitlines() if l.startswith("FAILED")}
        self.assertEqual(failed, {"test_copying_does_not_pay[1]", "test_copying_does_not_pay[3]", "test_copying_does_not_pay[9]",
                                  "test_copiers_do_not_dilute_the_miner_they_copy"})
        p = os.path.join(root, "tests/incentives/test_incentives.py")
        s = open(p).read().replace("KNOWN = {\n", 'KNOWN = {\n    "test_copying_does_not_pay": "copies are paid",\n'
                                   '    "test_copiers_do_not_dilute_the_miner_they_copy": "copies are paid",\n')
        open(p, "w").write(s)
        rc, out = run(root)
        self.assertEqual(rc, 0, out)
        self.assertIn("4 xfailed", out)
        self.assertEqual(run(root, "--mutate", "scorer:equal_pay")[0], 1)          # positive control
        sc = os.path.join(root, "src/mynet/validator/scoring.py")                   # the hole is closed: the known marks must go red
        s = open(sc).read().replace("    return [max(0.0, 1.0 - error(a, 0.5)) for a in answers]",
                                    "    return [max(0.0, 1.0 - error(a, 0.5)) if answers.count(a) == 1 or answers.index(a) == i else 0.0\n"
                                    "            for i, a in enumerate(answers)]")
        open(sc, "w").write(s)
        rc, out = run(root)
        self.assertEqual(rc, 1, out)
        self.assertIn("XPASS(strict)", out)

    def test_known_can_name_one_case(self):
        """A rule that pays one copy and stops three or nine: only that case is known, the other two must keep passing. Found by the
        maker of Loophole, reading the generated file."""
        root = self.make("weights", base="src")
        adapter(root, ["honest", "garbage"])
        sc, p = os.path.join(root, "src/mynet/validator/scoring.py"), os.path.join(root, "tests/incentives/test_incentives.py")
        s = open(sc).read(); old = "    return [max(0.0, 1.0 - error(a, 0.5)) for a in answers]"
        self.assertEqual(s.count(old), 1)
        open(sc, "w").write(s.replace(old, "    return [max(0.0, 1.0 - error(a, 0.5)) if answers.count(a) <= 2 else 0.0 for a in answers]"))
        rc, out = run(root)
        failed = {l.split("::")[1].split(" ")[0] for l in out.splitlines() if l.startswith("FAILED")}
        self.assertEqual(failed, {"test_copying_does_not_pay[1]", "test_copiers_do_not_dilute_the_miner_they_copy"}, out)
        fresh = open(p).read()
        known = lambda *names: open(p, "w").write(fresh.replace("KNOWN = {\n", "KNOWN = {\n" + "".join(f'    "{n}": "one copy is paid",\n' for n in names)))
        known("test_copying_does_not_pay[1]", "test_copiers_do_not_dilute_the_miner_they_copy")
        rc, out = run(root)
        self.assertEqual(rc, 0, out)
        self.assertIn("2 xfailed", out)
        known("test_copying_does_not_pay", "test_copiers_do_not_dilute_the_miner_they_copy")     # the whole test: two cases pass, so it is not true
        rc, out = run(root)
        self.assertEqual(rc, 1, out)
        self.assertIn("name the case", out)

    def test_the_best_miner_stops(self):
        """A floor of 0.01 for every answer: next to 20 honest miners it is nothing, but once the only good miner stops it takes all the pay.
        Then a baseline of its own: a miner that always sends the same middling answer."""
        root = self.make("weights", base="src")
        adapter(root, ["honest", "garbage"])
        name = "test_when_the_best_miner_stops_its_pay_does_not_go_to_the_baseline"
        self.assertNotIn(name, run(root)[1])
        sc, a = os.path.join(root, "src/mynet/validator/scoring.py"), os.path.join(root, "tests/incentives/adapter.py")
        good = open(sc).read(); floor = good.replace("return [max(0.0, 1.0 - error(a, 0.5))", "return [max(0.01, 1.0 - error(a, 0.5))")
        self.assertNotEqual(good, floor)
        open(sc, "w").write(floor)
        rc, out = run(root)
        self.assertEqual(rc, 1, out)
        self.assertIn("FAILED tests/incentives/test_incentives.py::" + name, out)
        self.assertNotIn("test_garbage_earns_almost_nothing", out)                    # the other tests do not see it
        open(sc, "w").write(good)
        s = open(a).read(); self.assertEqual(s.count("    return garbage(rnd)\n"), 1)
        open(a, "w").write(s.replace("    return garbage(rnd)\n", "    return 0.8\n"))      # scored 0.4: paid, although it is only the baseline
        self.assertIn(name, run(root)[1])

    def test_async_function_and_order(self):
        root = self.make("later")
        adapter(root, ["honest", "garbage"])
        self.assertIn("4 failed", run(root)[1])
        root = self.make("by_position")
        adapter(root, ["honest", "garbage"])
        self.assertIn("test_the_order_of_the_hotkeys_changes_nothing", run(root)[1])

    def test_class_with_state(self):
        root = self.make("Book.update")
        adapter(root, ["new_scorer", "honest", "garbage"], [("obj.update(answers, truth)", "obj.update(miners, 0.5)")])
        rc, out = run(root)
        self.assertIn("4 failed", out)
        self.assertNotIn("test_a_miner_that_stops_loses_its_pay", out)


    def test_mutants_of_an_own_scoring_file(self):
        root = self.make("weights", base="src")
        adapter(root, ["honest", "garbage"])
        t, m, sc = (os.path.join(root, x) for x in ("tests/incentives/test_incentives.py", "tests/incentives/mutations.py", "src/mynet/validator/scoring.py"))
        s = open(t).read().replace("KNOWN = {\n", 'KNOWN = {\n    "test_copying_does_not_pay": "x",\n    "test_copiers_do_not_dilute_the_miner_they_copy": "x",\n')
        open(t, "w").write(s)
        go = lambda *a: self.cli(root, "mutants", "tests/incentives", *a)
        rc, out = go()                                                             # the generated list is empty: says what to write
        self.assertEqual(rc, 2, out); self.assertIn("MUTATIONS = {", out)
        before = open(sc).read()
        open(m, "w").write("""MUTATIONS = {
    "no_floor": ("mynet/validator/scoring.py", "return [max(0.0, 1.0 - error(a, 0.5)) for a in answers]", "return [1.0 for a in answers]"),
    "steeper": ("mynet/validator/helpers.py", "abs(a - b) * 2", "abs(a - b) * 2.5"),
    "stale": ("mynet/validator/scoring.py", "this line is gone", "x"),
    "no_file": ("mynet/other.py", "a", "b"),
}
""")
        rc, out = go()
        row = {l.split("`")[1]: l for l in out.splitlines() if l.startswith("| `own:")}
        self.assertEqual(rc, 1, out)
        self.assertIn("| caught | test_garbage_earns_almost_nothing", row["own:no_floor"])
        self.assertIn("SURVIVED", row["own:steeper"])
        self.assertIn("ERROR", row["own:stale"]); self.assertIn("exactly once", row["own:stale"])
        self.assertIn("ERROR", row["own:no_file"])
        self.assertEqual(open(sc).read(), before)
        c = os.path.join(root, "tests/conftest.py")                                 # the repository's own tests import the scoring first
        open(c, "w").write("import os, sys\nsys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))\nimport mynet.validator.helpers\n")
        rc, out = go(); self.assertIn("| `own:steeper`", out); self.assertIn("SURVIVED", out)
        self.assertNotIn("not applied: the scoring never imported mynet/validator/helpers.py", out); os.remove(c)
        rc, out = go("--known", "own:steeper,own:stale,own:no_file")               # an error is never accepted as known
        self.assertEqual(rc, 1, out)
        self.assertEqual(run(root)[0], 0)
        self.assertEqual(run(root, "--mutate", "own:no_floor")[0], 1)
        self.assertEqual(run(root, "--mutate", "own:typo")[0], 2)
        open(os.path.join(root, "src/mynet/unused.py"), "w").write("x = 1\n")        # never imported: not a survivor, an error
        open(m, "w").write('MUTATIONS = {"unused": ("mynet/unused.py", "x = 1", "x = 2")}\n')
        rc, out = go()
        self.assertEqual(rc, 1, out); self.assertIn("ERROR (exit 3)", out); self.assertIn("never imported", out)
        open(m, "w").write('MUTATIONS = {"a": open("x")}\n')                       # read as text, never run
        rc, out = go()
        self.assertEqual(rc, 2, out); self.assertIn("plain dictionary", out)

    def test_the_json_format_other_tools_read(self):
        """Subnet Red Team Kit imports this file. If this test fails, the change needs a new schema name, not a new test."""
        root = self.make("weights", base="src")
        adapter(root, ["honest", "garbage"])
        out = os.path.join(root, "run.json")
        run(root, "--json", out)
        with open(out) as f:
            d = json.load(f)
        self.assertEqual((sorted(d), d["schema"]), (["rows", "schema"], "incentive-ci/run-v1"))
        self.assertGreater(len(d["rows"]), 10)
        for r in d["rows"]:
            self.assertEqual({k: type(r[k]) for k in ("case", "strategy", "hotkeys", "share", "per_hotkey")},
                             {"case": str, "strategy": str, "hotkeys": int, "share": float, "per_hotkey": float})
            self.assertAlmostEqual(r["per_hotkey"] * r["hotkeys"], r["share"])
        self.assertTrue({"field", "honest", "copier", "garbage"} <= {r["strategy"] for r in d["rows"]})

    def cli(self, root, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INCENTIVE_CI", "GITHUB_"))}
        env["PYTHONPATH"] = os.path.dirname(os.path.dirname(os.path.abspath(init_scorer.__file__)))
        p = subprocess.run([sys.executable, "-m", "incentive_ci.cli", *args], cwd=root, env=env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr


_BLOCK_SITECUSTOMIZE = (
    "import sys\n"
    "class _Block:\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name == 'incentive_ci' or name.startswith('incentive_ci.'):\n"
    "            raise ModuleNotFoundError(f'No module named {name!r}')\n"
    "        return None\n"
    "sys.meta_path.insert(0, _Block())\n"
)


class SkipsWithoutPackage(unittest.TestCase):
    """A --scorer suite written by init must SKIP (not error) under a plain `pytest` when incentive-ci is not installed."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = subnet(os.path.realpath(t.name))
        self.assertEqual(call(self.root, "--scorer", "mynet.validator.scoring:weights")[0], 0)
        self.block = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(self.block, ignore_errors=True))
        with open(os.path.join(self.block, "sitecustomize.py"), "w") as f:
            f.write(_BLOCK_SITECUSTOMIZE)

    def test_importorskip_is_before_the_incentive_ci_import(self):
        gen = open(os.path.join(self.root, "tests/incentives/test_incentives.py")).read()
        self.assertIn('pytest.importorskip("incentive_ci"', gen)
        self.assertLess(gen.index('pytest.importorskip("incentive_ci"'), gen.index("from incentive_ci.scorer import"))

    def test_plain_pytest_skips_instead_of_erroring(self):
        with open(os.path.join(self.root, "test_maintainer_feature.py"), "w") as f:
            f.write("def test_their_own_feature():\n    assert True\n")
        env = {k: v for k, v in os.environ.items() if k not in ("INCENTIVE_CI_MUTATION", "PYTHONPATH")}
        env["PYTHONPATH"] = self.block
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        p = subprocess.run([sys.executable, "-m", "pytest", ".", "-p", "no:cacheprovider", "-q"],
                           cwd=self.root, env=env, capture_output=True, text=True, timeout=300)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("1 passed", out)
        self.assertIn("skipped", out)
        self.assertNotIn("No module named 'incentive_ci'", out)


class Weights(unittest.TestCase):
    def test_unclear_results_are_errors(self):
        for bad in (None, [1.0], [1.0, float("nan")], {"a": 1.0, "zz": 2.0}, {"a": float("inf")}):
            with self.assertRaises(ValueError):
                scorer.as_weights(bad, ["a", "b"])
        self.assertEqual(scorer.as_weights({"a": 1}, ["a", "b"]), {"a": 1.0, "b": 0.0})
        self.assertEqual(scorer.as_weights((1, 2), ["a", "b"]), {"a": 1.0, "b": 2.0})
        self.assertEqual(scorer.as_weights({"z": 3}, ["a"], ["a", "z"]), {"a": 0.0, "z": 3.0})

    def test_a_scorer_that_pays_a_registered_miner_that_sent_nothing_is_seen(self):
        s = scorer.ScorerSubnet(lambda hotkeys: lambda rnd, miners: {h: 1.0 for h in hotkeys}, lambda rnd, n: n, lambda rnd: -1)
        w = s.weights({"a": scorer.Honest(0), "gone": scorer.Idle(1, active_until=2)}, 5)
        self.assertEqual(w, {"a": 1.0, "gone": 1.0})

    def test_real_bittensor_is_put_back(self):
        fake = type(sys)("bittensor")
        sys.modules["bittensor"], saved = fake, sys.modules.get("bittensor")
        try:
            with scorer._offline_bittensor():
                import bittensor.core.metagraph as m
                self.assertIsNot(sys.modules["bittensor"], fake)
                self.assertTrue(m.Anything)
            self.assertIs(sys.modules["bittensor"], fake)
            self.assertNotIn("bittensor.core", sys.modules)
        finally:
            sys.modules.pop("bittensor") if saved is None else sys.modules.update(bittensor=saved)


if __name__ == "__main__":
    unittest.main()
