"""`incentive-ci init`: layout detection (template, renamed, src/, partial), refuse-overwrite, --force, symlink refusal, no layout,
and one end-to-end run of the generated suite on a miniature template-shaped subnet (needs numpy)."""
import ast
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from incentive_ci import init
from incentive_ci.cli import main

REWARD = '''import numpy as np
from typing import List
import bittensor as bt


def reward(query: int, response: int) -> float:
    return 1.0 if response == query * 2 else 0


def get_rewards(self, query: int, responses: List[float]) -> np.ndarray:
    return np.array([reward(query, response) for response in responses])
'''

VALIDATOR = '''import numpy as np
from typing import List
import bittensor as bt
from {pkg}.base.neuron import BaseNeuron


class BaseValidatorNeuron(BaseNeuron):
    def update_scores(self, rewards: np.ndarray, uids: List[int]):
        rewards = np.nan_to_num(np.asarray(rewards), nan=0)
        scattered = np.zeros_like(self.scores)
        scattered[np.asarray(uids)] = rewards
        alpha = self.config.neuron.moving_average_alpha
        self.scores = alpha * scattered + (1 - alpha) * self.scores
'''

CONFIG = '''def add_args(cls, parser):
    parser.add_argument("--neuron.sample_size", type=int, help="miners per step", default={ss})
    parser.add_argument("--neuron.moving_average_alpha", type=float, help="EMA", default={alpha})
'''

FORWARD = '''from {pkg}.validator.reward import get_rewards
async def forward(self):
    rewards = get_rewards(self, query=self.step, responses=[])
    self.update_scores(rewards, [])
'''


def make_subnet(root, pkg="template", ss=50, alpha=0.1, reward=True, base=True, tests_init=True):
    p = os.path.join(root, *pkg.split("/"))
    for d in ("validator", "base", "utils"):
        os.makedirs(os.path.join(p, d), exist_ok=True)
    files = {"__init__.py": "", "utils/config.py": CONFIG.format(ss=ss, alpha=alpha),
             "validator/forward.py": FORWARD.format(pkg=pkg.split("/")[-1])}
    if reward:
        files["validator/reward.py"] = REWARD
    if base:
        files["base/validator.py"] = VALIDATOR.format(pkg=pkg.split("/")[-1])
    for rel, text in files.items():
        with open(os.path.join(p, *rel.split("/")), "w") as f:
            f.write(text)
    os.makedirs(os.path.join(root, "tests"), exist_ok=True)
    if tests_init:
        open(os.path.join(root, "tests", "__init__.py"), "w").close()


def run_init(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(["init", *args])
    return rc, out.getvalue(), err.getvalue()


class TestDetect(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_template_layout(self):
        make_subnet(self.root)
        lay = init.detect(self.root)
        self.assertEqual(lay.package, "template")
        self.assertEqual(lay.reward_file, "template/validator/reward.py")
        self.assertEqual((lay.update_file, lay.update_qualname), ("template/base/validator.py", "BaseValidatorNeuron.update_scores"))
        self.assertEqual((lay.sample_size, lay.alpha), (50, 0.1))
        self.assertEqual(lay.todos, [])

    def test_renamed_package_and_own_defaults(self):
        make_subnet(self.root, pkg="mysubnet", ss=16, alpha=0.05)
        os.makedirs(os.path.join(self.root, "docs", "validator"))          # not a candidate (skipped dir)
        lay = init.detect(self.root)
        self.assertEqual(lay.package, "mysubnet")
        self.assertEqual(lay.reward_file, "mysubnet/validator/reward.py")
        self.assertEqual((lay.sample_size, lay.alpha), (16, 0.05))
        self.assertIn("SAMPLE_SIZE = 16", init.render_adapter(lay, "t"))

    def test_src_layout(self):
        make_subnet(self.root, pkg="src/mysubnet")
        self.assertEqual(init.detect(self.root).package, "src/mysubnet")

    def test_neurons_override_of_update_scores_is_used(self):
        make_subnet(self.root)
        os.makedirs(os.path.join(self.root, "neurons"))
        with open(os.path.join(self.root, "neurons", "validator.py"), "w") as f:
            f.write("class Validator:\n    def update_scores(self, rewards, uids):\n        pass\n")
        lay = init.detect(self.root)
        self.assertEqual((lay.update_file, lay.update_qualname), ("neurons/validator.py", "Validator.update_scores"))
        self.assertIn("override", lay.override_note)

    def test_partial_layout_writes_todo_markers(self):
        make_subnet(self.root, base=False)                    # validator/reward.py but no base/validator.py
        lay = init.detect(self.root)
        self.assertEqual(lay.package, "template")
        self.assertIsNone(lay.update_file)
        self.assertTrue(any(t.startswith("UPDATE_SCORES") for t in lay.todos))
        src = init.render_adapter(lay, "t")
        self.assertIn("UPDATE_SCORES = None  # TODO(incentive-ci)", src)
        ast.parse(src)

    def test_changed_protocol_is_flagged(self):
        make_subnet(self.root)
        path = os.path.join(self.root, "template", "validator", "reward.py")
        with open(path) as f:
            text = f.read().replace("query * 2", "query ** 2")
        with open(path, "w") as f:
            f.write(text)
        lay = init.detect(self.root)
        self.assertTrue(any(t.startswith("honest_answer()") for t in lay.todos))
        self.assertIn("# TODO(incentive-ci):", init.render_adapter(lay, "t"))

    def test_two_candidates_need_package(self):
        make_subnet(self.root, pkg="alpha")
        make_subnet(self.root, pkg="beta")
        with self.assertRaises(init.NoLayout):
            init.detect(self.root)
        self.assertEqual(init.detect(self.root, "beta").package, "beta")

    def test_no_layout_exits_nonzero(self):
        os.makedirs(os.path.join(self.root, "pkg"))
        open(os.path.join(self.root, "pkg", "reward.py"), "w").close()
        rc, out, err = run_init(self.root)
        self.assertEqual(rc, 2)
        self.assertIn("no bittensor-subnet-template layout found", err)
        self.assertEqual(os.listdir(self.root), ["pkg"])                    # nothing written
        self.assertEqual(run_init(os.path.join(self.root, "missing"))[0], 2)


class TestWrite(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_subnet(self.root)
        self.adapter = os.path.join(self.root, "tests", "incentives", "adapter.py")
        self.wf = os.path.join(self.root, ".github", "workflows", "incentive-ci.yml")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_writes_files_and_next_command(self):
        rc, out, _ = run_init(self.root)
        self.assertEqual(rc, 0)
        for rel in ("tests/incentives/adapter.py", "tests/incentives/test_incentives.py", "tests/incentives/__init__.py",
                    ".github/workflows/incentive-ci.yml"):
            self.assertIn(f"wrote {rel}", out)
            self.assertTrue(os.path.isfile(os.path.join(self.root, *rel.split("/"))))
        self.assertIn("incentive-ci run tests/incentives", out)
        for py in ("adapter.py", "test_incentives.py"):
            with open(os.path.join(self.root, "tests", "incentives", py)) as f:
                ast.parse(f.read())
        with open(self.wf) as f:
            wf = f.read()
        self.assertIn("uses: actions/checkout@v5", wf)
        self.assertIn("uses: swiftbotlabs/incentive-ci@v0.4.8", wf)
        self.assertIn("path: tests/incentives", wf)
        self.assertIn("on:\n  pull_request:\n  push:\n    branches: [main, master]\n", wf)

    def test_refuses_to_overwrite_then_force_replaces(self):
        self.assertEqual(run_init(self.root)[0], 0)
        with open(self.adapter, "w") as f:
            f.write("# my edits\n")
        rc, out, err = run_init(self.root)
        self.assertEqual(rc, 1)
        self.assertIn("refusing to overwrite", err)
        self.assertIn("tests/incentives/adapter.py", err)
        with open(self.adapter) as f:
            self.assertEqual(f.read(), "# my edits\n")                     # untouched
        rc, out, _ = run_init(self.root, "--force")
        self.assertEqual(rc, 0)
        self.assertIn("wrote tests/incentives/adapter.py (replaced)", out)
        with open(self.adapter) as f:
            self.assertIn("IMPORT MODE", f.read())

    def test_one_existing_file_blocks_all_writes(self):
        os.makedirs(os.path.dirname(self.wf))
        with open(self.wf, "w") as f:
            f.write("name: mine\n")
        self.assertEqual(run_init(self.root)[0], 1)
        self.assertFalse(os.path.exists(self.adapter))

    def test_refuses_symlink_target_even_with_force(self):
        outside = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.dirname(self.adapter))
            victim = os.path.join(outside, "victim.py")
            with open(victim, "w") as f:
                f.write("keep\n")
            try:
                os.symlink(victim, self.adapter)
            except OSError as e:
                self.skipTest(f"this system does not allow symlinks here: {e}")      # Windows without developer mode or admin rights
            rc, _, err = run_init(self.root, "--force")
            self.assertEqual(rc, 1)
            self.assertIn("symlink", err)
            with open(victim) as f:
                self.assertEqual(f.read(), "keep\n")
        finally:
            shutil.rmtree(outside, ignore_errors=True)


class TestGitLab(unittest.TestCase):
    """--ci gitlab: a GitLab CI job instead of the GitHub workflow; the root .gitlab-ci.yml is created only when missing and an
    existing one is never edited (init prints the include lines instead). The tests and adapter are the same as for GitHub."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_subnet(self.root)
        self.job = os.path.join(self.root, ".gitlab", "incentive-ci.yml")
        self.gl = os.path.join(self.root, ".gitlab-ci.yml")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def yaml_or_skip(self, path):
        try:
            import yaml
        except ImportError:
            return None
        with open(path) as f:
            return yaml.safe_load(f)

    def test_writes_job_and_root_include(self):
        rc, out, _ = run_init(self.root, "--ci", "gitlab")
        self.assertEqual(rc, 0)
        for rel in ("tests/incentives/adapter.py", "tests/incentives/test_incentives.py", ".gitlab/incentive-ci.yml", ".gitlab-ci.yml"):
            self.assertIn(f"wrote {rel}", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".github")))           # no GitHub workflow with --ci gitlab
        with open(self.job) as f:
            job = f.read()
        self.assertIn('if: $CI_PIPELINE_SOURCE == "merge_request_event"', job)
        self.assertIn("if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH", job)
        self.assertIn("incentive-ci/archive/refs/tags/" + init.ACTION.rsplit("@", 1)[1] + ".tar.gz", job)   # same tag as the action
        self.assertIn("incentive-ci run tests/incentives --json incentive-ci.json", job)
        self.assertNotIn("$CI_JOB_TOKEN", job)
        with open(self.gl) as f:
            self.assertIn("- local: .gitlab/incentive-ci.yml", f.read())
        with open(os.path.join(self.root, "tests", "incentives", "test_incentives.py")) as f:
            self.assertIn("(in CI: .gitlab/incentive-ci.yml)", f.read())
        doc = self.yaml_or_skip(self.job)
        if doc is not None:
            j = doc["incentive-ci"]
            self.assertEqual(j["image"], "python:3.12-slim")
            self.assertEqual(j["script"][-1], "incentive-ci run tests/incentives --json incentive-ci.json")
            self.assertEqual(j["artifacts"]["paths"], ["incentive-ci.json"])
            self.assertEqual(self.yaml_or_skip(self.gl), {"include": [{"local": ".gitlab/incentive-ci.yml"}]})

    def test_same_suite_as_github(self):
        lay = init.detect(self.root)
        gh = dict((p, c) for p, c, _ in init.plan(lay, "x", "github"))
        gl = dict((p, c) for p, c, _ in init.plan(lay, "x", "gitlab"))
        self.assertEqual(gh["tests/incentives/adapter.py"], gl["tests/incentives/adapter.py"])
        strip = lambda t: t.replace(".gitlab/incentive-ci.yml", ".github/workflows/incentive-ci.yml")
        self.assertEqual(gh["tests/incentives/test_incentives.py"], strip(gl["tests/incentives/test_incentives.py"]))

    def test_existing_root_file_is_never_edited(self):
        with open(self.gl, "w") as f:
            f.write("stages: [test]\nunit:\n  script: [pytest]\n")
        rc, out, _ = run_init(self.root, "--ci", "gitlab", "--force")
        self.assertEqual(rc, 0)
        with open(self.gl) as f:
            self.assertEqual(f.read(), "stages: [test]\nunit:\n  script: [pytest]\n")     # untouched, even with --force
        self.assertIn("already exists and was not changed", out)
        self.assertIn("- local: .gitlab/incentive-ci.yml", out)
        self.assertTrue(os.path.isfile(self.job))

    def test_existing_root_that_includes_the_job_gets_no_hint(self):
        with open(self.gl, "w") as f:
            f.write("include:\n  - local: .gitlab/incentive-ci.yml\n  - local: other.yml\n")
        rc, out, _ = run_init(self.root, "--ci", "gitlab")
        self.assertEqual(rc, 0)
        self.assertNotIn("already exists", out)

    def test_existing_job_file_is_protected(self):
        os.makedirs(os.path.dirname(self.job))
        with open(self.job, "w") as f:
            f.write("mine: {}\n")
        rc, _, err = run_init(self.root, "--ci", "gitlab")
        self.assertEqual(rc, 1)
        self.assertIn(".gitlab/incentive-ci.yml", err)
        self.assertFalse(os.path.exists(os.path.join(self.root, "tests", "incentives", "adapter.py")))

    def test_unknown_ci_is_a_usage_error(self):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            main(["init", self.root, "--ci", "jenkins"])
        self.assertEqual(e.exception.code, 2)


class TestGeneratedSuiteRuns(unittest.TestCase):
    """The generated suite runs the subnet's own code: lazy + flaky pass on a correct reward, and fail when the subnet's own reward
    pays every answer (a change to the subnet's file, not to the tests). With and without tests/__init__.py."""

    def setUp(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy not installed (pip install '.[examples]')")
        self.root = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def run_suite(self, tb="--tb=no"):
        cmd = [sys.executable, "-m", "incentive_ci.cli", "run", "tests/incentives", "-k", "lazy or flaky", tb]
        env = {k: v for k, v in os.environ.items() if k != "INCENTIVE_CI_MUTATION"}
        return subprocess.run(cmd, cwd=self.root, env=env, capture_output=True, text=True, timeout=300)

    def check(self, tests_init):
        make_subnet(self.root, pkg="mysubnet", tests_init=tests_init)
        self.assertEqual(run_init(self.root)[0], 0)
        p = self.run_suite()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("2 passed", p.stdout)
        self.assertIn("mysubnet: lazy", p.stdout)
        path = os.path.join(self.root, "mysubnet", "validator", "reward.py")
        with open(path) as f:
            text = f.read().replace("return 1.0 if response == query * 2 else 0", "return 1.0")
        with open(path, "w") as f:
            f.write(text)
        p = self.run_suite()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)            # exactly 1: tests failed, not a collection error
        self.assertIn("2 failed", p.stdout)

    def test_with_tests_package(self):
        self.check(tests_init=True)

    def test_without_tests_package(self):
        self.check(tests_init=False)

    def test_unresolved_todo_stops_the_suite_with_a_message(self):
        make_subnet(self.root, base=False)
        self.assertEqual(run_init(self.root)[0], 0)
        p = self.run_suite(tb="--tb=short")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("set UPDATE_SCORES", p.stdout + p.stderr)


# meta-path finder that makes `incentive_ci` unimportable in a subprocess, to simulate a maintainer who has NOT installed the package.
_BLOCK_SITECUSTOMIZE = (
    "import sys\n"
    "class _Block:\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name == 'incentive_ci' or name.startswith('incentive_ci.'):\n"
    "            raise ModuleNotFoundError(f'No module named {name!r}')\n"
    "        return None\n"
    "sys.meta_path.insert(0, _Block())\n"
)


class TestGeneratedSuiteSkipsWithoutPackage(unittest.TestCase):
    """The defect: files written by init import incentive_ci at module load, so a maintainer's plain `pytest` (without the package
    installed) ERRORS on our file and taints their whole run. The fix: pytest.importorskip('incentive_ci') at the top, so our folder
    SKIPS and their own tests still run and pass."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.block = tempfile.mkdtemp()
        with open(os.path.join(self.block, "sitecustomize.py"), "w") as f:
            f.write(_BLOCK_SITECUSTOMIZE)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.block, ignore_errors=True)

    def _plain_pytest(self):
        """A maintainer's own passing test next to the generated suite; plain `pytest` over the repo, incentive_ci made unimportable."""
        with open(os.path.join(self.root, "test_maintainer_feature.py"), "w") as f:
            f.write("def test_their_own_feature():\n    assert 1 + 1 == 2\n")
        env = {k: v for k, v in os.environ.items() if k not in ("INCENTIVE_CI_MUTATION", "PYTHONPATH")}
        env["PYTHONPATH"] = self.block
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"      # a maintainer without the package has no incentive_ci pytest plugin either
        cmd = [sys.executable, "-m", "pytest", ".", "-p", "no:cacheprovider", "-q"]
        return subprocess.run(cmd, cwd=self.root, env=env, capture_output=True, text=True, timeout=300)

    def test_generated_file_carries_the_importorskip_guard(self):
        make_subnet(self.root, pkg="mysubnet")
        self.assertEqual(run_init(self.root)[0], 0)
        gen = open(os.path.join(self.root, "tests/incentives/test_incentives.py")).read()
        self.assertIn('pytest.importorskip("incentive_ci"', gen)
        # the guard must come before any incentive_ci import, so a plain pytest skips before the import error
        self.assertLess(gen.index('pytest.importorskip("incentive_ci"'), gen.index("from .adapter import"))

    def test_plain_pytest_skips_instead_of_erroring(self):
        make_subnet(self.root, pkg="mysubnet")
        self.assertEqual(run_init(self.root)[0], 0)
        p = self._plain_pytest()
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)                       # the maintainer's run is green...
        self.assertIn("1 passed", out)                               # ...their own test ran and passed...
        self.assertIn("skipped", out)                                # ...and our folder skipped
        self.assertNotIn("No module named 'incentive_ci'", out)      # NOT a collection error (the 0.4.7 defect)
        self.assertNotIn("error", out.lower())


if __name__ == "__main__":
    unittest.main()
