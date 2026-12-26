"""incentive-ci init [PATH] [--force] [--package NAME] [--ci github|gitlab]: add Incentive CI to a subnet built from opentensor/bittensor-subnet-template.

Finds the package that holds `validator/reward.py` and `base/validator.py` (`template/` in the template, or the name it was renamed
to), reads the scoring entry points and config defaults from the source (with `ast`; nothing is imported or run), and writes:

  tests/incentives/adapter.py          import-mode adapter: the subnet's own get_rewards() and update_scores() run, unmodified
  tests/incentives/test_incentives.py  starter suite: lazy, flaky, relay, identical-honest spread
  tests/incentives/__init__.py         (only if missing)
  .github/workflows/incentive-ci.yml   on every pull request and on push to main/master: the Incentive CI action (--ci github, default)
  .gitlab/incentive-ci.yml             on merge requests and the default branch: a job running the same tests (--ci gitlab)
  .gitlab-ci.yml                       (--ci gitlab, only if missing) includes .gitlab/incentive-ci.yml; an existing one is never
                                       touched: init prints the two `include:` lines to add to it

What it could not detect is written with `TODO(incentive-ci)` markers, and the suite stops with a message that names them.
Existing files are never overwritten without --force. Exit codes: 0 written, 1 refused (files exist), 2 no template layout found.
"""
from __future__ import annotations

import ast
import io
import os
import sys
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

ACTION = "swiftbotlabs/incentive-ci@v0.4.8"
TESTS_DIR = "tests/incentives"
WORKFLOW = ".github/workflows/incentive-ci.yml"
GITLAB_JOB = ".gitlab/incentive-ci.yml"
GITLAB_ROOT = ".gitlab-ci.yml"
SOURCE_TARBALL = "https://github.com/swiftbotlabs/incentive-ci/archive/refs/tags/{tag}.tar.gz"   # same tag as ACTION; no git needed
CI_KINDS = ("github", "gitlab")
MAX_SOURCE_BYTES = 2_000_000          # a scoring file bigger than this is not parsed (detection fails with a TODO instead)
SKIP_DIRS = {"tests", "test", "docs", "doc", "scripts", "contrib", "node_modules", "venv", "env", "build", "dist", "site-packages"}
TEMPLATE_SAMPLE_SIZE, TEMPLATE_ALPHA = 50, 0.1


class NoLayout(Exception):
    pass


@dataclass
class Layout:
    root: str
    package: str                                   # e.g. "template" or "src/mysubnet" (relative to root, forward slashes)
    reward_file: Optional[str] = None              # relative to root
    reward_args: Optional[List[str]] = None
    update_file: Optional[str] = None
    update_qualname: Optional[str] = None          # e.g. "BaseValidatorNeuron.update_scores"
    update_args: Optional[List[str]] = None
    override_note: str = ""                        # set when neurons/validator.py overrides update_scores (and that one is used)
    sample_size: Optional[int] = None
    alpha: Optional[float] = None
    config_file: Optional[str] = None
    template_protocol: bool = False                # the reward still checks `response == query * 2` (the template's Dummy protocol)
    forward_calls: Optional[Tuple[bool, bool]] = None   # forward.py calls (get_rewards, update_scores)
    todos: List[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.package.rsplit("/", 1)[-1]


def _read(path: str) -> Optional[str]:
    try:
        if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > MAX_SOURCE_BYTES:
            return None
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return None


def _parse(path: str) -> Optional[ast.Module]:
    src = _read(path)
    if src is None:
        return None
    try:
        return ast.parse(src, filename=path)
    except (SyntaxError, ValueError):
        return None


def _args(fn: ast.FunctionDef) -> List[str]:
    return [a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs]


def _function(tree: ast.Module, name: str) -> Optional[ast.FunctionDef]:
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name:
            return n
    return None


def _method(tree: ast.Module, name: str) -> Optional[Tuple[str, ast.FunctionDef]]:
    """First top-level class in the file that defines `name` -> (class name, function node)."""
    for n in tree.body:
        if isinstance(n, ast.ClassDef):
            for m in n.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == name:
                    return n.name, m
    return None


def _candidates(root: str) -> List[str]:
    """Package dirs (relative to root) holding validator/reward.py or base/validator.py; looks in root and root/src."""
    out = []
    for base in ("", "src"):
        d = os.path.join(root, base) if base else root
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            p = os.path.join(d, n)
            if n.startswith(".") or n in SKIP_DIRS or not n.isidentifier() or os.path.islink(p) or not os.path.isdir(p):
                continue
            if any(os.path.isfile(os.path.join(p, *f)) for f in (("validator", "reward.py"), ("base", "validator.py"))):
                out.append(f"{base}/{n}" if base else n)
    return out


def _full(root: str, pkg: str) -> bool:
    p = os.path.join(root, *pkg.split("/"))
    return os.path.isfile(os.path.join(p, "validator", "reward.py")) and os.path.isfile(os.path.join(p, "base", "validator.py"))


def _config_default(tree: ast.Module, flag: str):
    for n in ast.walk(tree):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "add_argument" and n.args
                and isinstance(n.args[0], ast.Constant) and n.args[0].value == flag):
            for k in n.keywords:
                if k.arg == "default" and isinstance(k.value, ast.Constant) and isinstance(k.value.value, (int, float)) \
                        and not isinstance(k.value.value, bool):
                    return k.value.value
    return None


def _calls(tree: ast.AST, name: str) -> bool:
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            if (isinstance(f, ast.Name) and f.id == name) or (isinstance(f, ast.Attribute) and f.attr == name):
                return True
    return False


def detect(root: str, package: Optional[str] = None) -> Layout:
    root = os.path.realpath(root)
    if not os.path.isdir(root):
        raise NoLayout(f"{root} is not a directory")
    cands = _candidates(root)
    if package:
        package = package.strip("/").replace(os.sep, "/")
        if package not in cands:
            raise NoLayout(f"--package {package!r}: no {package}/validator/reward.py or {package}/base/validator.py under {root}")
        pkg = package
    else:
        full = [c for c in cands if _full(root, c)]
        pick = full or cands
        if not pick:
            raise NoLayout(
                f"no bittensor-subnet-template layout found under {root}: expected a package directory with validator/reward.py "
                "and base/validator.py (template/validator/reward.py, template/base/validator.py in opentensor/bittensor-subnet-template, "
                "or the same files under the name you renamed `template` to). Run `incentive-ci init` in the subnet repository's root.")
        if len(pick) > 1:
            raise NoLayout(f"more than one candidate package under {root}: {', '.join(pick)}. Choose one with --package NAME.")
        pkg = pick[0]
    lay = Layout(root=root, package=pkg)
    P = pkg.split("/")

    # 1. reward: <pkg>/validator/reward.py :: get_rewards(self, query, responses)
    rel = "/".join(P + ["validator", "reward.py"])
    tree = _parse(os.path.join(root, *rel.split("/")))
    fn = _function(tree, "get_rewards") if tree else None
    if fn is None:
        lay.todos.append(f"REWARD_FILE: no get_rewards() found in {rel}; set the file that defines your reward function")
    else:
        lay.reward_file, lay.reward_args = rel, _args(fn)
        if lay.reward_args[:1] != ["self"] or not {"query", "responses"} <= set(lay.reward_args):
            lay.todos.append(f"rewards(): get_rewards in {rel} takes ({', '.join(lay.reward_args)}), not the template's "
                             "(self, query, responses); adapt the call in Subnet.rewards()")
        src = _read(os.path.join(root, *rel.split("/"))) or ""
        lay.template_protocol = "query * 2" in " ".join(src.split()).replace("query*2", "query * 2")
        if not lay.template_protocol:
            lay.todos.append(f"honest_answer(): {rel} no longer checks the template's `response == query * 2`; return what a correct "
                             "miner of your subnet answers to `query` (and what a validator asks in make_query())")

    # 2. update_scores: neurons/validator.py override, else <pkg>/base/validator.py
    for rel, why in (("neurons/validator.py", "override"), ("/".join(P + ["base", "validator.py"]), "base")):
        tree = _parse(os.path.join(root, *rel.split("/")))
        found = _method(tree, "update_scores") if tree else None
        if found:
            lay.update_file, lay.update_qualname, lay.update_args = rel, f"{found[0]}.update_scores", _args(found[1])
            if why == "override":
                lay.override_note = f"{rel} overrides update_scores ({found[0]}); that override is the one used"
            break
    if lay.update_file is None:
        lay.todos.append("UPDATE_SCORES: no class with update_scores() found in neurons/validator.py or "
                         f"{'/'.join(P + ['base', 'validator.py'])}; set (file, 'Class.update_scores')")
    elif lay.update_args[:3] != ["self", "rewards", "uids"]:
        lay.todos.append(f"update_scores in {lay.update_file} takes ({', '.join(lay.update_args)}), not the template's "
                         "(self, rewards, uids); adapt the call in Subnet.weight_rows()")

    # 3. defaults the validator runs with: <pkg>/utils/config.py
    rel = "/".join(P + ["utils", "config.py"])
    tree = _parse(os.path.join(root, *rel.split("/")))
    if tree:
        lay.config_file = rel
        lay.sample_size = _config_default(tree, "--neuron.sample_size")
        lay.alpha = _config_default(tree, "--neuron.moving_average_alpha")
    if lay.sample_size is None:
        lay.todos.append(f"SAMPLE_SIZE: no --neuron.sample_size default found in {rel}; set the number of miners a validator queries per step")
    if lay.alpha is None:
        lay.todos.append(f"ALPHA: no --neuron.moving_average_alpha default found in {rel}; set the score EMA factor")

    # 4. the loop the adapter mirrors: <pkg>/validator/forward.py calls get_rewards then update_scores
    rel = "/".join(P + ["validator", "forward.py"])
    tree = _parse(os.path.join(root, *rel.split("/")))
    if tree:
        lay.forward_calls = (_calls(tree, "get_rewards"), _calls(tree, "update_scores"))
        if not all(lay.forward_calls):
            lay.todos.append(f"weight_rows(): {rel} no longer calls get_rewards() and update_scores() as the template does; make the "
                             "loop in Subnet.weight_rows() score miners the way your forward() does")
    return lay


# ---------------------------------------------------------------------------------------------------------------- rendering

def _todo_block(lay: Layout) -> str:
    if not lay.todos:
        return "Detection found everything it looks for; no TODO(incentive-ci) markers."
    return "TODO(incentive-ci), detection failed for:\n" + "\n".join(f"  - {t}" for t in lay.todos)


def render_adapter(lay: Layout, version: str) -> str:
    T = "  # TODO(incentive-ci): "
    reward = (f"REWARD_FILE = {lay.reward_file!r}          # defines get_rewards({', '.join(lay.reward_args)})" if lay.reward_file
              else f"REWARD_FILE = None{T}the file (relative to the repo root) that defines get_rewards(self, query, responses)")
    upd = (f"UPDATE_SCORES = ({lay.update_file!r}, {lay.update_qualname!r})" if lay.update_file
           else f"UPDATE_SCORES = None{T}(file, 'Class.update_scores') of the validator's score update")
    ss = (f"SAMPLE_SIZE = {lay.sample_size!r}      # --neuron.sample_size default in {lay.config_file}" if lay.sample_size is not None
          else f"SAMPLE_SIZE = None{T}miners a validator queries per step (template default {TEMPLATE_SAMPLE_SIZE})")
    al = (f"ALPHA = {lay.alpha!r}           # --neuron.moving_average_alpha default in {lay.config_file}" if lay.alpha is not None
          else f"ALPHA = None{T}the score EMA factor (template default {TEMPLATE_ALPHA})")
    proto = ("" if lay.template_protocol or not lay.reward_file else
             f"    # TODO(incentive-ci): {lay.reward_file} no longer checks `response == query * 2`. Return what a correct miner answers.\n")
    loop_note = ""
    if lay.forward_calls is not None and not all(lay.forward_calls):
        loop_note = ("        # TODO(incentive-ci): your forward() no longer calls get_rewards() and update_scores() like the template's;\n"
                     "        # make this loop score miners the way it does.\n")
    signature_note = ""
    if lay.update_args is not None and lay.update_args[:3] != ["self", "rewards", "uids"]:
        signature_note = f"        # TODO(incentive-ci): update_scores takes ({', '.join(lay.update_args)}); adapt this call.\n"
    reward_note = ""
    if lay.reward_args is not None and (lay.reward_args[:1] != ["self"] or not {"query", "responses"} <= set(lay.reward_args)):
        reward_note = f"        # TODO(incentive-ci): get_rewards takes ({', '.join(lay.reward_args)}); adapt this call.\n"
    note = f"\n{lay.override_note}." if lay.override_note else ""
    return f'''"""Incentive CI adapter for this subnet, in IMPORT MODE: the subnet's own get_rewards() and update_scores() run, unmodified.

Written by `incentive-ci init` (incentive-ci {version}) for package `{lay.package}`. The file is yours now: edit it freely.{note}
{_todo_block(lay)}

Each validator samples SAMPLE_SIZE random miners per step, asks them make_query(step), scores the answers with the subnet's own
get_rewards() and folds them into its scores with the subnet's own update_scores() (the loop in {lay.package}/validator/forward.py).
The files are loaded by path with `bittensor` stubbed (incentive_ci.importmode): no wallet, chain or network.
"""
import os
from dataclasses import dataclass

import numpy as np

from incentive_ci.importmode import load_file, load_method

ROOT = os.environ.get("INCENTIVE_CI_SUBNET_ROOT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
{reward}
{upd}
{ss}
{al}


def make_query(step):
    """What the validator sends at `step` (template: Dummy(dummy_input=self.step))."""
    return step


def honest_answer(query):
    """What a correct miner answers (template miner: dummy_input * 2)."""
{proto}    return query * 2


@dataclass
class Honest:          # answers correctly
    p: float = 1.0     # probability of answering at all (1.0 = always)


@dataclass
class Relay:           # forwards another miner's answer instead of computing its own
    target: str = "honest"


def missing():
    """The TODO(incentive-ci) settings still unset, by name."""
    return [n for n, v in (("REWARD_FILE", REWARD_FILE), ("UPDATE_SCORES", UPDATE_SCORES), ("SAMPLE_SIZE", SAMPLE_SIZE),
                           ("ALPHA", ALPHA)) if v is None]


class Subnet:
    name = "{lay.name} (import mode)"

    def __init__(self, sample_size=None, alpha=None, seed=7):
        if missing():
            raise RuntimeError(f"{{__file__}}: set {{', '.join(missing())}} (see the TODO(incentive-ci) lines)")
        self.get_rewards = load_file(os.path.join(ROOT, REWARD_FILE), "subnet_reward").get_rewards
        self.update_scores = load_method(os.path.join(ROOT, UPDATE_SCORES[0]), UPDATE_SCORES[1])
        self.k = SAMPLE_SIZE if sample_size is None else sample_size
        self.alpha = ALPHA if alpha is None else alpha
        self.seed = seed

    def rewards(self, query, responses):
{reward_note}        return self.get_rewards(None, query=query, responses=responses)

    def _answer(self, s, q, rng, pop):
        if isinstance(s, Relay):
            return self._answer(pop[s.target], q, rng, pop)
        return honest_answer(q) if rng.random() < s.p else None

    def weight_rows(self, population, epochs, validators=1):
        hks = list(population)
        rows = []
        for v in range(validators):
            rng = np.random.default_rng(self.seed + v)
            me = type("Validator", (), {{}})()
            me.scores = np.zeros(len(hks), dtype=np.float32)
            me.config = type("C", (), {{"neuron": type("N", (), {{"moving_average_alpha": self.alpha, "sample_size": self.k}})}})()
{loop_note}            for step in range(epochs):
                uids = rng.choice(len(hks), size=min(self.k, len(hks)), replace=False)
                q = make_query(step)
                responses = [self._answer(population[hks[u]], q, rng, population) for u in uids]
{signature_note}                self.update_scores(me, self.rewards(q, responses), uids)
            rows.append({{h: float(me.scores[i]) for i, h in enumerate(hks)}})
        return rows
'''


def render_tests(lay: Layout, version: str, ci: str = "github") -> str:
    n = lay.name
    ci_file = GITLAB_JOB if ci == "gitlab" else WORKFLOW
    ss = lay.sample_size if lay.sample_size is not None else TEMPLATE_SAMPLE_SIZE
    al = lay.alpha if lay.alpha is not None else TEMPLATE_ALPHA
    return f'''"""Incentive tests for this subnet (`{lay.package}`), in IMPORT MODE: the subnet's own get_rewards() and update_scores() run.

Written by `incentive-ci init` (incentive-ci {version}) as a starter suite; add your own strategies and limits.
Run: incentive-ci run {TESTS_DIR}        (in CI: {ci_file})
Positive control: incentive-ci run {TESTS_DIR} --mutate template:reward_always_one (rewards every answer) must fail.

A strict xfail is a KNOWN weakness of the template's rules, kept so CI goes red when it changes: if your subnet fixed it, the run
reports XPASS(strict) and fails; then delete that mark and keep the test as a guard.
"""
import os

import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci=={version}")  # a plain `pytest` skips this folder

import numpy as np  # noqa: E402

from .adapter import Honest, Relay, Subnet  # noqa: E402

try:
    T = Subnet(sample_size=10)
except (RuntimeError, OSError, LookupError, ImportError, SyntaxError) as e:
    pytest.fail(f"incentive-ci adapter not ready: {{e}}", pytrace=False)
if os.environ.get("INCENTIVE_CI_MUTATION") == "template:reward_always_one":
    T.get_rewards = lambda self, query, responses: np.ones(len(responses))


def population(**extra):
    pop = {{f"field{{i}}": Honest() for i in range(20)}}
    pop["honest"] = Honest()
    pop.update(extra)
    groups = {{k: [k] for k in pop if not k.startswith("field")}}
    groups["field"] = [f"field{{i}}" for i in range(20)]
    return pop, groups


def test_lazy_miner_earns_nothing(incentive):
    pop, groups = population(lazy=Honest(p=0.0))
    r = incentive.simulate(T, pop, groups, epochs=200, label="{n}: lazy", validators=3)
    assert r.share("lazy") == 0.0


def test_flaky_miner_earns_less_than_honest(incentive):
    pop, groups = population(flaky=Honest(p=0.3))
    r = incentive.simulate(T, pop, groups, epochs=200, label="{n}: answers 30%", validators=3)
    assert r.per_hotkey("flaky") < 0.5 * r.per_hotkey("field")


@pytest.mark.xfail(strict=True, reason="KNOWN, template rules: the reward checks only the answer's value, so a miner that relays "
                   "another miner's answer is paid like the miner that computed it")
def test_relay_earns_less_than_honest(incentive):
    pop, groups = population(relay=Relay(target="honest"))
    r = incentive.simulate(T, pop, groups, epochs=200, label="{n}: relay", validators=3)
    assert r.per_hotkey("relay") < 0.5 * r.per_hotkey("honest")


LUCK = pytest.mark.xfail(strict=True, reason="KNOWN, template defaults (sample_size {ss}, moving_average_alpha {al}): weights are set "
                         "from an EMA of random samples, so identical honest miners get very different shares from sampling luck alone")


@pytest.mark.parametrize("validators", [pytest.param(1, marks=LUCK), pytest.param(8, marks=LUCK)])     # one mark per case
def test_identical_miners_get_similar_shares(incentive, validators):
    """256 identical honest miners, the subnet's own default sample size and alpha, weights read after 1,000 steps."""
    t = Subnet()                                     # SAMPLE_SIZE and ALPHA as detected in adapter.py
    pop = {{f"m{{i}}": Honest() for i in range(256)}}
    r = incentive.simulate(t, pop, {{"identical": list(pop)}}, epochs=1000, label=f"{n}: 256 identical, {{validators}} val.",
                           validators=validators)
    s = [r.shares[h] for h in pop]
    print(f"\\n256 identical honest miners, {{validators}} validator(s): min {{min(s):.5f}} max {{max(s):.5f}} "
          f"max/min {{max(s) / min(s):.2f}}")
    assert max(s) / min(s) < 1.5
'''


def render_workflow(lay: Layout, version: str) -> str:
    return f'''name: incentive-ci
# Written by `incentive-ci init` (incentive-ci {version}). Runs this repository's incentive tests ({TESTS_DIR}) on every
# pull request, also one from a fork, and on push to the main branch. No secrets, no schedule, read-only token.
on:
  pull_request:
  push:
    branches: [main, master]
permissions:
  contents: read
jobs:
  incentives:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: {ACTION}
        with:
          path: {TESTS_DIR}
          install: numpy   # plus whatever your reward code imports, e.g. "numpy torch" or "-r requirements.txt"
'''


def render_gitlab_job(lay: Layout, version: str) -> str:
    tag = ACTION.rsplit("@", 1)[1]
    return f'''# Written by `incentive-ci init --ci gitlab` (incentive-ci {version}). Runs this repository's incentive tests
# ({TESTS_DIR}) on every merge request and on the default branch. No secrets or variables used, no schedule. Included from .gitlab-ci.yml.
incentive-ci:
  image: python:3.12-slim
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
  script:
    - pip install --no-cache-dir "{SOURCE_TARBALL.format(tag=tag)}"
    - pip install --no-cache-dir numpy   # plus whatever your reward code imports, e.g. "numpy torch" or "-r requirements.txt"
    - incentive-ci run {TESTS_DIR} --json incentive-ci.json
  artifacts:
    when: always
    paths:
      - incentive-ci.json
'''


GITLAB_INCLUDE = f"include:\n  - local: {GITLAB_JOB}\n"


def render_gitlab_root(lay: Layout, version: str) -> str:
    return f"# Written by `incentive-ci init --ci gitlab` (incentive-ci {version}).\n{GITLAB_INCLUDE}"


# ---------------------------------------------------------------------------------------------------------------- writing

def _version() -> str:
    try:
        from importlib.metadata import version
        return version("incentive-ci")
    except Exception:
        return "dev"


def plan(lay: Layout, version: str, ci: str = "github") -> List[Tuple[str, str, bool]]:
    """(relative path, content, overwrite-protected). Unprotected files (__init__.py, a root .gitlab-ci.yml) are created only when
    missing, are never replaced (not even with --force) and never count as a conflict."""
    files = [
        (f"{TESTS_DIR}/adapter.py", render_adapter(lay, version), True),
        (f"{TESTS_DIR}/test_incentives.py", render_tests(lay, version, ci), True),
        (f"{TESTS_DIR}/__init__.py", "", False),
    ]
    if ci == "gitlab":
        return files + [(GITLAB_JOB, render_gitlab_job(lay, version), True), (GITLAB_ROOT, render_gitlab_root(lay, version), False)]
    return files + [(WORKFLOW, render_workflow(lay, version), True)]


def _includes_job(text: str) -> bool:
    """Does an existing .gitlab-ci.yml already include our job file? (a plain text check; init never edits that file)"""
    return any(GITLAB_JOB in line and not line.lstrip().startswith("#") for line in text.splitlines())


def _inside(root: str, path: str) -> bool:
    r = os.path.realpath(path)
    return r == root or r.startswith(root + os.sep)


def _safe_write(root: str, files, force: bool, out) -> int:
    """Write (relative path, content, overwrite-protected) files. Returns 0, or 1 when nothing (or not everything) was written."""
    targets = [(rel, os.path.join(root, *rel.split("/")), content, protected) for rel, content, protected in files]
    for rel, p, _, _ in targets:                      # never write through a link, or into a directory outside the repository
        d = os.path.dirname(p)
        while not os.path.exists(d):
            d = os.path.dirname(d)
        if os.path.islink(p) or not _inside(root, d):
            print(f"incentive-ci init: refusing to write {rel}: it is a symlink or resolves outside {root}", file=sys.stderr)
            return 1
    exists = [rel for rel, p, _, protected in targets if protected and os.path.lexists(p)]
    if exists and not force:
        print("incentive-ci init: refusing to overwrite existing files (nothing was written):\n"
              + "\n".join(f"  {r}" for r in exists) + "\nRe-run with --force to replace them.", file=sys.stderr)
        return 1
    for rel, p, content, protected in targets:
        if not protected and os.path.lexists(p):
            continue
        tmp = f"{p}.incentive-ci-{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o644)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
            os.replace(tmp, p)
        except OSError as e:
            print(f"incentive-ci init: could not write {rel}: {e.strerror or e}", file=sys.stderr)
            return 1
        print(f"wrote {rel}" + (" (replaced)" if rel in exists else ""), file=out)
    return 0


def _shown(root: str) -> str:
    here = os.path.realpath(os.getcwd())
    return os.path.relpath(root, here) if _inside(here, root) else root


def _next_steps(root: str, ci: str, out, note: str) -> None:
    if ci == "gitlab":
        existing = _read(os.path.join(root, GITLAB_ROOT))
        if existing is not None and not _includes_job(existing) and not existing.startswith("# Written by `incentive-ci init"):
            print(f"\n{GITLAB_ROOT} already exists and was not changed. Add this to it so the job runs:\n{GITLAB_INCLUDE}"
                  f"(if it already has an `include:` list, add only the `- local: {GITLAB_JOB}` line to that list)", file=out)
    cd = "" if os.path.realpath(os.getcwd()) == root else f"cd {_shown(root)} && "
    print(f"\nnext: {cd}incentive-ci run {TESTS_DIR}", file=out)
    print(note.format(where="the GitLab job" if ci == "gitlab" else "the workflow"), file=out)


def write(lay: Layout, force: bool, out=None, ci: str = "github") -> int:
    out = out or sys.stdout
    root = lay.root
    if ci not in CI_KINDS:
        print(f"incentive-ci init: --ci must be one of {', '.join(CI_KINDS)}", file=sys.stderr)
        return 2
    head = io.StringIO()
    print(f"incentive-ci init: subnet package `{lay.package}` in {_shown(root)}", file=head)
    print(f"  reward:        {lay.reward_file or 'NOT FOUND'}" + (" :: get_rewards" if lay.reward_file else ""), file=head)
    print(f"  score update:  {lay.update_file or 'NOT FOUND'}" + (f" :: {lay.update_qualname}" if lay.update_file else ""), file=head)
    print(f"  defaults:      sample_size={lay.sample_size if lay.sample_size is not None else 'NOT FOUND'}, "
          f"moving_average_alpha={lay.alpha if lay.alpha is not None else 'NOT FOUND'}"
          + (f" ({lay.config_file})" if lay.config_file else ""), file=head)
    if lay.override_note:
        print(f"  note:          {lay.override_note}", file=head)
    done = io.StringIO()
    rc = _safe_write(root, plan(lay, _version(), ci), force, done)
    if rc:
        return rc
    out.write(head.getvalue() + done.getvalue())
    if lay.todos:
        print(f"\n{len(lay.todos)} TODO(incentive-ci) marker(s) to resolve in {TESTS_DIR}/adapter.py:", file=out)
        for t in lay.todos:
            print(f"  - {t}", file=out)
    _next_steps(root, ci, out, "(needs numpy, which the template's reward code imports; commit the files and {where} runs on every pull request)")
    return 0


def main(path: str, force: bool, package: Optional[str] = None, ci: str = "github") -> int:
    try:
        lay = detect(path, package)
    except NoLayout as e:
        print(f"incentive-ci init: {e}\nFor any other layout, name your scoring function: "
              "incentive-ci init --scorer package.module:function", file=sys.stderr)
        return 2
    return write(lay, force, ci=ci)
