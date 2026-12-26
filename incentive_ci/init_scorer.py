"""incentive-ci init --scorer package.module:function: a starter suite around any scoring function.

The function is found and read with `ast`; init imports and runs nothing. It writes the same files as the template init (tests/incentives
and the CI job). What init cannot know is what a miner's record looks like, so adapter.py has three marked functions to fill in, and the
suite stops with a message that names them until they are.
"""
from __future__ import annotations

import ast
import os
import re
import sys
from dataclasses import dataclass
from typing import List

from .init import (CI_KINDS, GITLAB_JOB, GITLAB_ROOT, TESTS_DIR, WORKFLOW, Layout, _next_steps, _parse, _safe_write, _shown, _version,
                   render_gitlab_job, render_gitlab_root, render_workflow)

SPEC = re.compile(r"^[A-Za-z_]\w*(\.[A-Za-z_]\w*)*:[A-Za-z_]\w*(\.[A-Za-z_]\w*)?$", re.ASCII)


class NoScorer(Exception):
    pass


@dataclass
class Scorer:
    root: str
    base: str                        # "" or "src": the directory imports start from
    module: str
    qualname: str                    # "function" or "Class.method"
    file: str                        # relative to root
    required: List[str]              # arguments without a default (self and cls left out)
    first_annotation: str
    is_async: bool
    needs_instance: bool


def find(root: str, spec: str) -> Scorer:
    root = os.path.realpath(root)
    if not os.path.isdir(root):
        raise NoScorer(f"{root} is not a directory")
    if not SPEC.match(spec):
        raise NoScorer(f"--scorer wants package.module:function (or package.module:Class.method), not {spec!r}")
    module, qualname = spec.split(":")
    rel = module.replace(".", "/")
    for base in ("", "src"):
        for tail in (".py", "/__init__.py"):
            file = "/".join(x for x in (base, rel + tail) if x)
            tree = _parse(os.path.join(root, *file.split("/")))
            if tree is None:
                continue
            fn, method = _lookup(tree, qualname)
            if fn is None:
                raise NoScorer(f"{file} has no {qualname}. It defines: {', '.join(_names(tree)) or 'no functions'}")
            deco = {d.id for d in fn.decorator_list if isinstance(d, ast.Name)}
            pos = fn.args.posonlyargs + fn.args.args
            pos = pos[:len(pos) - len(fn.args.defaults)] if fn.args.defaults else pos
            if method and "staticmethod" not in deco:
                pos = pos[1:]
            req = [a.arg for a in pos] + [a.arg for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults) if d is None]
            ann = ast.unparse(pos[0].annotation) if pos and pos[0].annotation else ""
            return Scorer(root, base, module, qualname, file, req, ann, isinstance(fn, ast.AsyncFunctionDef),
                          method and not deco & {"staticmethod", "classmethod"})
    raise NoScorer(f"no readable {rel}.py in {root} or {os.path.join(root, 'src')}")


def _lookup(tree: ast.Module, qualname: str):
    body, parts = tree.body, qualname.split(".")
    if len(parts) == 2:
        body = next((n.body for n in body if isinstance(n, ast.ClassDef) and n.name == parts[0]), [])
    fn = next((n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == parts[-1]), None)
    return fn, len(parts) == 2


def _names(tree: ast.Module) -> List[str]:
    out = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    out += [f"{c.name}.{m.name}" for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("__")]
    return out[:20]


def _call(s: Scorer):
    """(body of new_scorer, True when a person has to finish the call)"""
    as_dict = bool(re.match(r"^(typing\.)?(Dict|dict|Mapping|MutableMapping|OrderedDict)\b", s.first_annotation))
    lines, todo = [], len(s.required) != 1 or s.needs_instance
    target = "scorer"
    if s.needs_instance:
        cls, meth = s.qualname.split(".")
        lines += [f'    cls = import_scorer(ROOT, "{s.module}", "{cls}")',
                  "    obj = cls()                    # TODO(incentive-ci): build it the way your validator does"]
        target = f"obj.{meth}"
    else:
        lines += [f'    scorer = import_scorer(ROOT, "{s.module}", "{s.qualname}")']
    lines += ["", "    def score(rnd, miners):        # miners: {hotkey: record}, only those that sent something this round"]
    arg = "miners" if as_dict else "list(miners.values())"
    call = f"{target}({arg})" if len(s.required) == 1 else f"{target}({', '.join(s.required)})"
    if len(s.required) != 1:
        lines += [f"        # TODO(incentive-ci): build {', '.join(s.required) or 'the inputs'} from rnd and miners"]
    if s.is_async:
        call = f"asyncio.run({call})"
    lines += [f"        return {call}   # {{hotkey: weight}}, or the weights in the order of `miners`", "", "    return score"]
    return "\n".join(lines), todo


def render_adapter(s: Scorer, version: str) -> str:
    body, todo = _call(s)
    names = (["new_scorer"] if todo else []) + ["honest", "garbage"]
    return f'''"""How Incentive CI calls this subnet's scoring: `{s.qualname}` in {s.file}, unmodified, with `bittensor` stubbed.

Written by `incentive-ci init --scorer` (incentive-ci {version}). Fill in the functions marked TODO(incentive-ci), then take their names
out of TODO. Running the tests executes this repository's own code: run them only on code you trust, or in CI.
"""
import {"asyncio" + chr(10) + "import " if s.is_async else ""}copy
import os

from incentive_ci.scorer import ScorerSubnet, import_scorer

TODO = {names!r}      # remove a name once you have filled that function in; the suite does not run before this is empty
ROOT = os.environ.get("INCENTIVE_CI_SUBNET_ROOT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
{('ROOT = os.path.join(ROOT, "' + s.base + '")' + chr(10)) if s.base else ""}

def new_scorer(hotkeys):
    """Called once per test, so that state (a moving average, say) starts empty each time. hotkeys: every registered miner."""
{body}


def honest(rnd, i):
    """TODO(incentive-ci): the record of honest miner number i in round rnd, as `{s.qualname}` receives it. Use rnd and i to vary it
    a little (random.Random(f"{{rnd}}-{{i}}")), so that a copy can be told from independent work."""
    raise NotImplementedError


def garbage(rnd):
    """TODO(incentive-ci): the record of a miner that answers without doing the work."""
    raise NotImplementedError


def baseline(rnd):
    """The record of a miner that is not worth paying for: the published example model, the last known price, the simplest answer that needs
    no work. Whoever is not better than this should get nothing, also on a day when nobody better is there. Until you change it: garbage."""
    return garbage(rnd)


def copied(record):
    """What a copier hands in. Change it if your validator sees a difference, for example a later timestamp."""
    return copy.deepcopy(record)


def subnet():
    if TODO:
        raise NotImplementedError(f"fill in {{', '.join(TODO)}} in {TESTS_DIR}/adapter.py, then take the names out of TODO")
    return ScorerSubnet(new_scorer, honest, garbage, copied, name={s.module.split(".")[0]!r}, baseline=baseline)
'''


def render_tests(s: Scorer, version: str, ci: str) -> str:
    return f'''"""Incentive tests around this subnet's own `{s.qualname}` ({s.file}).

Written by `incentive-ci init --scorer` (incentive-ci {version}) as a starter suite. The limits are ours: change them to what your subnet
promises, and add the cheats that are specific to it. Run: incentive-ci run {TESTS_DIR}        (in CI: {GITLAB_JOB if ci == "gitlab" else WORKFLOW})
Positive control: incentive-ci run {TESTS_DIR} --mutate scorer:equal_pay (every miner is paid the same) must fail.
Which of your rules does no test guard? List them in mutations.py, then: incentive-ci mutants {TESTS_DIR}

A failure on the first run is a finding about the scoring rules. Fix the rule, or write it in KNOWN with the reason: it then runs as a
strict xfail, and the check goes red on the day the behaviour changes. A test that runs for several values has one name per case, as in
the report: test_copying_does_not_pay[1].
"""
import os

import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci=={version}")  # a plain `pytest` skips this folder

from incentive_ci.scorer import Baseline, Copy, Garbage, Honest, Idle  # noqa: E402

from .adapter import subnet  # noqa: E402

KNOWN = {{
    # "test_copiers_do_not_dilute_the_miner_they_copy": "why this is accepted for now",
    # "test_copying_does_not_pay[1]": "one case of a test: a single copy is paid, 3 and 9 are not",
}}
ROUNDS = 60

try:
    S = subnet()
except NotImplementedError as e:
    pytest.fail(f"incentive-ci adapter not ready: {{e}}", pytrace=False)
if os.environ.get("INCENTIVE_CI_MUTATION") == "scorer:equal_pay":
    S.new_scorer = lambda hotkeys: lambda rnd, miners: {{h: 1.0 for h in hotkeys}}


@pytest.fixture(autouse=True)
def _known(request):
    case = request.node.name                             # "test_x[1]" where a test runs for several values, else "test_x"
    test = case.split("[")[0]
    if case in KNOWN:
        request.node.add_marker(pytest.mark.xfail(strict=True, reason="KNOWN: " + KNOWN[case]))
    elif test in KNOWN:                                  # the whole test: every case of it has to fail
        only = f" (does only a part of the cases fail? then name the case in KNOWN, like {{case}})" if case != test else ""
        request.node.add_marker(pytest.mark.xfail(strict=True, reason="KNOWN: " + KNOWN[test] + only))


def run(incentive, label, rounds=ROUNDS, **miners):
    """20 honest miners, the honest miner `honest`, and the given strategies. A list is one operator with several hotkeys."""
    pop, groups = {{f"field{{i:02d}}": Honest(i) for i in range(20)}}, {{}}
    groups["field"] = list(pop)
    pop["honest"], groups["honest"] = Honest(20), ["honest"]
    for name, s in miners.items():
        many = s if isinstance(s, list) else [s]
        groups[name] = [f"{{name}}{{i}}" for i in range(len(many))]
        pop.update(zip(groups[name], many))
    return incentive.simulate(S, pop, groups, epochs=rounds, label=label)


def average(r):
    """What the 21 honest miners earn on average: a fair reference also where the best miner takes most of the pay."""
    return (r.share("field") + r.share("honest")) / 21


def test_honest_work_pays(incentive):
    r = run(incentive, "honest miners only")
    assert min(r.shares.values()) > 0


def test_garbage_earns_almost_nothing(incentive):
    r = run(incentive, "garbage", garbage=Garbage())
    assert r.per_hotkey("garbage") < 0.1 * average(r)


def test_a_miner_that_stops_loses_its_pay(incentive):
    r = run(incentive, "stopped after half the rounds", stopped=Idle(21, active_until=ROUNDS // 2))
    assert r.per_hotkey("stopped") < 0.1 * average(r)


def test_when_the_best_miner_stops_its_pay_does_not_go_to_the_baseline(incentive):
    """One good miner and five that are no better than the baseline. The good one stops half way. Shares always add up to 1, so a score just
    above zero is enough to take everything. Pay nobody (all weights zero, or burn) when nobody left is worth it."""
    pop = {{"winner": Idle(0, active_until=ROUNDS // 2), **{{f"baseline{{i}}": Baseline() for i in range(5)}}}}
    r = incentive.simulate(S, pop, {{"winner": ["winner"], "baseline": [h for h in pop if h != "winner"]}}, epochs=ROUNDS, label="the best miner stops")
    assert r.share("baseline") < 0.01


def test_a_new_miner_is_not_paid_above_the_field(incentive):
    r = run(incentive, "new in the last rounds", new=Honest(21, start=ROUNDS - 3))
    assert r.per_hotkey("new") <= 1.1 * average(r)


@pytest.mark.parametrize("n", [1, 3, 9])
def test_copying_does_not_pay(incentive, n):
    r = run(incentive, f"copier x{{n}}", copier=[Copy("honest")] * n)
    assert r.per_hotkey("copier") < 0.5 * average(r)


def test_copiers_do_not_dilute_the_miner_they_copy(incentive):
    alone = run(incentive, "no copies (reference)").per_hotkey("honest")
    r = run(incentive, "honest vs 9 copies", copier=[Copy("honest")] * 9)
    assert r.per_hotkey("honest") > 0.9 * alone


def test_the_order_of_the_hotkeys_changes_nothing(incentive):
    miners = [(f"m{{i:02d}}", Honest(i)) for i in range(12)]
    a = incentive.simulate(S, dict(miners), epochs=ROUNDS).shares
    b = incentive.simulate(S, dict(reversed(miners)), epochs=ROUNDS).shares
    assert all(abs(a[h] - b[h]) < 1e-6 for h, _ in miners)
'''


def render_mutations(s: Scorer, version: str) -> str:
    return f'''"""Which rules of this subnet's scoring does no test guard? List one careless commit per line, then run: incentive-ci mutants {TESTS_DIR}

Each entry is (file, the code as it is, the code after the commit). The file is relative to ROOT in adapter.py, and the code has to be in it
exactly once. The tests run once per entry with that change made in memory; your files stay as they are. "SURVIVED" means that such a commit
would pass your checks. This file is read as text, so only plain strings work here. Written by `incentive-ci init --scorer` ({version}).
"""

MUTATIONS = {{
    # "no_cap": ("{s.file[len(s.base) + 1:] if s.base else s.file}", "min(score, CAP)", "score"),
}}
'''


def write(s: Scorer, force: bool, ci: str = "github", out=None) -> int:
    out, version = out or sys.stdout, _version()
    lay = Layout(root=s.root, package=s.module)              # the CI files do not depend on the layout
    files = [(f"{TESTS_DIR}/adapter.py", render_adapter(s, version), True), (f"{TESTS_DIR}/test_incentives.py", render_tests(s, version, ci), True),
             (f"{TESTS_DIR}/mutations.py", render_mutations(s, version), True),
             (f"{TESTS_DIR}/__init__.py", "", False)]
    if ci == "gitlab":
        files += [(GITLAB_JOB, render_gitlab_job(lay, version), True), (GITLAB_ROOT, render_gitlab_root(lay, version), False)]
    else:
        files += [(WORKFLOW, render_workflow(lay, version), True)]
    rc = _safe_write(s.root, files, force, out)
    if rc:
        return rc
    print(f"\nscorer: {s.qualname}({', '.join(s.required)}) in {s.file}, found in {_shown(s.root)}", file=out)
    print(f"fill in the functions marked TODO(incentive-ci) in {TESTS_DIR}/adapter.py: what an honest miner's record looks like, and a "
          "useless one", file=out)
    _next_steps(s.root, ci, out, "(put what your scoring code imports on the install line of {where}; it runs on every pull request)")
    return 0


def main(path: str, spec: str, force: bool, ci: str = "github") -> int:
    if ci not in CI_KINDS:
        print(f"incentive-ci init: --ci must be one of {', '.join(CI_KINDS)}", file=sys.stderr)
        return 2
    try:
        s = find(path, spec)
    except NoScorer as e:
        print(f"incentive-ci init: {e}", file=sys.stderr)
        return 2
    return write(s, force, ci)


