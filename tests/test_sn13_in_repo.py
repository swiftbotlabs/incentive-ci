"""SN13 in-repo kit (examples/sn13-in-repo/): the suite a data-universe repository runs on its own code in its own CI.

No SN13 code runs here. Checked: (1) the kit's test file is the SN13 example suite with only the adapter swapped, so the two cannot
drift; (2) load_sn13 imports from the checkout it is given and refuses a module that resolves anywhere else (positive control: a
module planted outside the checkout is refused); (3) it refuses to run with a real bittensor package loaded.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
KIT = os.path.join(REPO, "examples", "sn13-in-repo")

FAKE = {   # the 8 modules load_sn13 imports, each with the names it reads; nothing else
    "rewards/miner_scorer.py": "class MinerScorer: pass\n",
    "rewards/data_value_calculator.py": "class DataValueCalculator: pass\n",
    "rewards/data.py": "class DataDesirabilityLookup: pass\nclass DataSourceDesirability: pass\n",
    "rewards/data_desirability_lookup.py": "LOOKUP = None\n",
    "storage/validator/sqlite_memory_validator_storage.py": "class SqliteMemoryValidatorStorage: pass\n",
    "scraping/scraper.py": "class ValidationResult: pass\n",
    "common/data.py": "class CompressedMinerIndex: pass\nclass CompressedEntityBucket: pass\nclass DataSource: X = 2\n"
                      "class TimeBucket: pass\n",
    "common/data_v2.py": "",
}


def _fake_checkout(root):
    for rel, text in FAKE.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)


def _run(code, cwd):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONPATH"] = REPO
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=cwd, env=env, capture_output=True, text=True)


class Kit(unittest.TestCase):
    def test_kit_suite_is_the_example_suite_with_only_the_adapter_swapped(self):
        ex = open(os.path.join(REPO, "examples", "sn13", "test_incentives.py")).read()
        kit = open(os.path.join(KIT, "incentive_tests", "test_incentives.py")).read()
        body = lambda s: s[s.index('"""', 3) + 3:]
        swapped = (body(ex)
                   .replace("import pytest\n", "import os\n\nimport pytest\n", 1)
                   .replace("from incentive_ci.adapters.sn13 import SN13, Burst,",
                            "from incentive_ci.adapters.sn13_real import RealSN13, load_sn13\n"
                            "from incentive_ci.adapters.sn13 import Burst,", 1)
                   .replace("\nS = 50_000_000\n", "\nROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))"
                            "   # the repository root\nS = 50_000_000\n", 1)
                   .replace("\nSN = SN13()\n", "\nSN = RealSN13(load_sn13(ROOT))   # this repository's own scoring code, unmodified\n", 1))
        self.assertEqual(body(kit), swapped)

    def test_kit_economics_is_the_example_snapshot(self):
        a = open(os.path.join(REPO, "examples", "sn13", "economics.toml")).read()
        self.assertEqual(open(os.path.join(KIT, "incentive_tests", "economics.toml")).read(), a)

    def test_workflow_pins_a_release_and_has_no_secrets(self):
        wf = open(os.path.join(KIT, ".github", "workflows", "incentive-ci.yml")).read()
        self.assertIn("uses: swiftbotlabs/incentive-ci@v", wf)
        self.assertIn("pull_request:", wf)
        self.assertIn("contents: read", wf)
        self.assertNotIn("secrets.", wf)


class LoadSN13(unittest.TestCase):
    def test_imports_every_module_from_the_checkout(self):
        with tempfile.TemporaryDirectory() as d:
            _fake_checkout(d)
            r = _run(f"""
                from incentive_ci.adapters.sn13_real import load_sn13
                sn = load_sn13({d!r})
                import rewards.miner_scorer as m
                assert m.__file__.startswith({os.path.realpath(d)!r}), m.__file__
                print("OK", sn.MinerScorer.__name__, sn.DataSource.X)
            """, cwd=d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("OK MinerScorer 2", r.stdout)

    def test_refuses_a_module_from_outside_the_checkout(self):
        # positive control: common/data_v2 is missing from the checkout and planted elsewhere on sys.path
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
            _fake_checkout(d)
            os.remove(os.path.join(d, "common", "data_v2.py"))
            os.makedirs(os.path.join(other, "common"))
            open(os.path.join(other, "common", "data_v2.py"), "w").close()
            r = _run(f"""
                import sys
                sys.path.insert(0, {other!r})
                import common.data_v2
                from incentive_ci.adapters.sn13_real import load_sn13
                load_sn13({d!r})
            """, cwd=d)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not from the SN13 checkout", r.stderr)

    def test_refuses_a_real_bittensor_package(self):
        with tempfile.TemporaryDirectory() as d:
            _fake_checkout(d)
            r = _run(f"""
                import sys, types
                bt = types.ModuleType("bittensor"); bt.__file__ = "/site-packages/bittensor/__init__.py"
                sys.modules["bittensor"] = bt
                from incentive_ci.adapters.sn13_real import load_sn13
                load_sn13({d!r})
            """, cwd=d)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("real bittensor package", r.stderr)


if __name__ == "__main__":
    unittest.main()
