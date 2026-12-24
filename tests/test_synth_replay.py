"""The replay of older Synth commits (examples/synth/real/replay.py, history.py), without running Synth code: a commit whose suite did
not run completely must never count as green, and the history adapter must load a checkout with the older function names."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("synth_replay", os.path.join(REPO, "examples", "synth", "real", "replay.py"))
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)

OLD = {   # the shape before 31 August 2026: no calculate_total_score_for_miner, no vol_scoring_blocks, three return values
    "synth/__init__.py": "", "synth/validator/__init__.py": "",
    "synth/validator/crps_calculation.py": "def calculate_crps_for_miner(sims, real, step, intervals):\n    return 7.0, []\n",
    "synth/validator/competition_config.py": "class C:\n    label = 'Crypto 24h'; time_increment = 300; scoring_intervals = {}; softmax_beta = -0.15\nCRYPTO_24H = C()\n",
    "synth/validator/reward.py": "def compute_prompt_scores(v):\n    return v, 1.0, 2.0\n",
    "synth/validator/moving_average.py": "def prepare_df_for_moving_average(df):\n    return df\ndef compute_smoothed_score(h, df, t, c):\n    return []\n",
}


class Verdict(unittest.TestCase):
    def test_green_red_and_not_run(self):
        ok = {"a": "passed", "b": "xfailed"}
        self.assertEqual(replay.verdict(0, ok, 2), ("green", [], []))
        self.assertEqual(replay.verdict(1, {"a": "failed", "b": "xfailed"}, 2), ("red", ["a"], []))
        self.assertEqual(replay.verdict(1, {"a": "passed", "b": "xpassed-strict"}, 2), ("red", [], ["b"]))
        self.assertEqual(replay.verdict(0, {"a": "passed"}, 2)[0], "not run")      # a test went missing
        self.assertEqual(replay.verdict(0, {}, 2)[0], "not run")
        self.assertEqual(replay.verdict(2, ok, 2)[0], "not run")                   # usage or collection error
        self.assertEqual(replay.verdict(-9, ok, 2)[0], "not run")                  # killed


class History(unittest.TestCase):
    def test_loads_the_older_function_names(self):
        with tempfile.TemporaryDirectory() as d:
            for rel, text in OLD.items():
                p = os.path.join(d, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w") as f:
                    f.write(text)
            code = f"""
                import numpy as np
                from examples.synth.real.history import SynthHistory, load_history
                s = SynthHistory(load_history({d!r}))
                assert s.score(np.ones((2, 3)), np.ones(3)) == 7.0
                assert s.score(None, np.ones(3)) == -1.0
                out = s.prompt_scores([1.0, 2.0])
                assert len(out) == 4 and out[3] is None and out[1:3] == (1.0, 2.0), out
                print("OK")
            """
            r = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=d, env={**os.environ, "PYTHONPATH": REPO},
                               capture_output=True, text=True)
            self.assertEqual(r.stdout.strip(), "OK", r.stderr)


if __name__ == "__main__":
    unittest.main()
