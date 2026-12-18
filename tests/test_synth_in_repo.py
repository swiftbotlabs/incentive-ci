"""Synth in-repo kit (examples/synth-in-repo/) and the loader for Synth's own code. No Synth code runs here.

Checked: (1) the kit's test file is examples/synth/test_incentives.py with only the adapter swapped; (2) load_synth imports the scoring
modules from the checkout it is given, with the four infrastructure modules stubbed, and refuses a scoring module that resolves
anywhere else (positive control: one planted outside the checkout); (3) it refuses a real bittensor package.
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(REPO, "examples", "synth-in-repo")

# A stand-in checkout: the four scoring modules, importing what Synth's files import (stubbed ones included), and nothing else.
FAKE = {
    "synth/__init__.py": "",
    "synth/validator/__init__.py": "",
    "synth/validator/crps_calculation.py": "def calculate_total_score_for_miner(*a):\n    return 0.0, []\n",
    "synth/validator/competition_config.py": textwrap.dedent("""
        class C:
            label = "Crypto 24h"; time_increment = 300; scoring_intervals = {"5min": 300}; vol_scoring_blocks = {}; softmax_beta = -0.15
        CRYPTO_24H = C()
    """),
    "synth/validator/reward.py": textwrap.dedent("""
        import bittensor as bt
        from synth.db.models import MinerPrediction, ValidatorRequest
        from synth.utils.logging import print_execution_time
        from synth.validator.miner_data_handler import MinerDataHandler
        from synth.validator.price_data_provider import PriceDataProvider
        @print_execution_time
        def compute_prompt_scores(v):
            bt.logging.info("ok")
            return v, 0, 0, None
    """),
    "synth/validator/moving_average.py": textwrap.dedent("""
        from synth.utils.logging import print_execution_time
        from synth.validator.miner_data_handler import MinerDataHandler
        def prepare_df_for_moving_average(df):
            return df
        def compute_smoothed_score(h, df, t, comp):
            return []
    """),
}


def _fake(root, skip=()):
    for rel, text in FAKE.items():
        if rel in skip:
            continue
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(text)


def _run(code, cwd):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONPATH"] = REPO
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=cwd, env=env, capture_output=True, text=True)


class Kit(unittest.TestCase):
    def test_kit_suite_is_the_example_suite_with_only_the_adapter_swapped(self):
        ex = open(os.path.join(REPO, "examples", "synth", "test_incentives.py")).read()
        kit = open(os.path.join(KIT, "incentive_tests", "test_incentives.py")).read()
        body = lambda s: s[s.index('"""', 3) + 3:]
        swapped = (body(ex)
                   .replace("import pytest\n", "import os\n\nimport pytest\n", 1)
                   .replace("Selective, Synth, ZeroPrice, field", "Selective, ZeroPrice, field\n"
                            "from incentive_ci.adapters.synth_real import SynthReal, load_synth", 1)
                   .replace("\nSN = Synth()\n", "\nROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))"
                            "   # the repository root\nSN = SynthReal(load_synth(ROOT))   # this repository's own scoring code, unmodified\n", 1))
        self.assertEqual(body(kit), swapped)

    def test_workflow_pins_a_release_and_has_no_secrets(self):
        wf = open(os.path.join(KIT, ".github", "workflows", "incentive-ci.yml")).read()
        self.assertIn("uses: swiftbotlabs/incentive-ci@v", wf)
        self.assertIn("contents: read", wf)
        self.assertNotIn("secrets.", wf)
        self.assertNotIn("schedule", wf)


class LoadSynth(unittest.TestCase):
    def test_imports_scoring_modules_from_the_checkout_with_stubs(self):
        with tempfile.TemporaryDirectory() as d:
            _fake(d)
            r = _run(f"""
                from incentive_ci.adapters.synth_real import load_synth, SynthReal, STUBBED
                import sys
                sy = load_synth({d!r})
                print("OK", sy.comp.label, sy.compute_prompt_scores([1])[0], all(not getattr(sys.modules[m], "__file__", None) for m in STUBBED))
            """, cwd=d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("OK Crypto 24h [1] True", r.stdout)

    def test_refuses_a_scoring_module_from_outside_the_checkout(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as other:
            # positive control: a `synth` package already imported from elsewhere (e.g. an installed copy) must be refused
            _fake(d)
            _fake(other)
            r = _run(f"""
                import sys
                sys.path.insert(0, {other!r})
                import synth.validator.crps_calculation
                from incentive_ci.adapters.synth_real import load_synth
                load_synth({d!r})
            """, cwd="/")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("not from the Synth checkout", r.stderr)

    def test_refuses_a_real_bittensor_package(self):
        with tempfile.TemporaryDirectory() as d:
            _fake(d)
            r = _run(f"""
                import sys, types
                bt = types.ModuleType("bittensor"); bt.__file__ = "/site-packages/bittensor/__init__.py"
                sys.modules["bittensor"] = bt
                from incentive_ci.adapters.synth_real import load_synth
                load_synth({d!r})
            """, cwd=d)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("real bittensor package", r.stderr)


if __name__ == "__main__":
    unittest.main()
