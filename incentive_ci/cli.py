"""incentive-ci run <dir> [--economics FILE] [--json FILE] [--mutate NAME] [pytest args...]
incentive-ci mutants <dir> [--prefix NAME] [--known A,B] [--md FILE]
incentive-ci epoch --netuid N [--network test] [--block B] [-v] [--json FILE]
incentive-ci impact --base-code DIR --head-code DIR --state FILE --epoch FILE --validator UID
incentive-ci init [PATH] [--force] [--package NAME | --scorer package.module:function] [--ci github|gitlab]

run: runs the incentive tests in <dir> with the plugin loaded and prints what each strategy earned. Exit code = pytest's (0 = no
strategy that the tests forbid pays). --mutate applies a named rule mutation (e.g. sn13:no_p2p_cap) to show the tests catch it.

mutants: the mutation report. Runs the tests once per mutation and proposal in the catalogue (incentive_ci/mutants.py) and says,
for each, which tests caught it. A mutation no test catches is a SURVIVOR: a scoring rule a commit could break with CI still green.
Exit code 1 if any survivor is not listed in --known (or a run errors), else 0. Proposals never fail the report: it says which
known issues (strict xfail) they fix and which tests they break. For your own subnet the changes come from <dir>/mutations.py.

epoch: reads one real epoch of any subnet, mainnet or testnet (public node, read-only), and compares what the chain paid with our consensus step. See
incentive_ci/epoch.py. Exit code 0 = match, 1 = miss, 2 = could not be compared.

impact: runs two versions of the scoring code on real miners' numbers and shows who gains and who loses in a real epoch. See
incentive_ci/impact.py.

init: adds Incentive CI to a subnet built from bittensor-subnet-template (tests/incentives + a CI workflow; --ci gitlab: a GitLab CI job). See
incentive_ci/init.py. --scorer: the same for any other layout, around the scoring function you name. See incentive_ci/init_scorer.py.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys


def _pytest_args(path: str, economics: str | None, json_out: str | None) -> list:
    from importlib.metadata import entry_points
    installed = any(e.name == "incentive_ci" for e in entry_points(group="pytest11"))
    # --ic-run turns on the "nothing ran is not a pass" guard (pytest_sessionfinish). It is injected ONLY here, so the
    # guard is restricted to `incentive-ci run`; the plugin is inert in everyone else's pytest. xdist re-passes it to
    # workers, which is harmless (the guard fires only on the controller).
    args = [path, "-q", "--ic-run", "-p", "no:cacheprovider", "-W", "ignore::pytest.PytestAssertRewriteWarning"]
    args += [] if installed else ["-p", "incentive_ci.pytest_plugin"]
    econ = economics or (os.path.join(path, "economics.toml") if os.path.exists(os.path.join(path, "economics.toml")) else None)
    if econ:
        args += ["--ic-economics", econ]
    if json_out:
        args += ["--ic-json", json_out]
    return args


GUIDE = """\
which command for which subnet:

  any subnet, nothing to set up, mainnet or testnet:
    incentive-ci epoch --netuid 13
    incentive-ci epoch --netuid 768 --network test -v

  your subnet, with its own scoring file (any layout):
    cd my-subnet
    incentive-ci init --scorer mysubnet.validator.scoring:compute_weights     writes tests/incentives/ and a CI job
    (fill in the functions marked TODO in tests/incentives/adapter.py: what an honest answer looks like, and a useless one)
    incentive-ci run tests/incentives                                         whom does the scoring pay?
    incentive-ci mutants tests/incentives                                     which rules, listed in mutations.py, does no test guard?

  your subnet, built from bittensor-subnet-template:
    incentive-ci init                                                         finds the scoring by itself

  SN13 only, for now:
    incentive-ci impact                                                       which real miners a change of the scoring hits

every command has its own --help. Docs: https://github.com/swiftbotlabs/incentive-ci"""


def _above(tests: str, file: str) -> str:
    """The scoring file: relative to the adapter's repository, or to a directory above the tests (or its src/). "" when it is in neither."""
    d = os.path.realpath(os.environ.get("INCENTIVE_CI_SUBNET_ROOT") or tests)
    while True:
        for base in (d, os.path.join(d, "src")):
            p = os.path.join(base, *file.split("/"))
            if os.path.isfile(p):
                return os.path.realpath(p)
        if d == os.path.dirname(d):
            return ""
        d = os.path.dirname(d)


def run(a, rest) -> int:
    import pytest
    name = a.mutate or os.environ.get("INCENTIVE_CI_MUTATION", "")
    os.environ.pop("INCENTIVE_CI_EDIT", None)
    if name.startswith("own:"):
        from .mutants import BadList, own
        try:
            edits = own(a.path)
        except BadList as e:
            print(f"incentive-ci: {e}", file=sys.stderr)
            return 2
        if name not in edits:
            print(f"incentive-ci: no {name} in {os.path.join(a.path, 'mutations.py')}. There: {', '.join(edits) or 'nothing'}", file=sys.stderr)
            return 2
        os.environ["INCENTIVE_CI_EDIT"] = json.dumps({**edits[name], "path": _above(a.path, edits[name]["file"])})
    if a.mutate:
        os.environ["INCENTIVE_CI_MUTATION"] = a.mutate
        print(f"incentive-ci: MUTATION {a.mutate} applied (expect failures: that is the point)")
    return int(pytest.main(_pytest_args(a.path, a.economics, a.json) + rest))




def _one(path: str, name: str | None):
    env = dict(os.environ)
    env.pop("INCENTIVE_CI_MUTATION", None)
    if name:
        env["INCENTIVE_CI_MUTATION"] = name
    cmd = [sys.executable, "-m", "incentive_ci.cli", "run", path, "-rfEx", "--tb=no"]
    p = subprocess.run(cmd, env=env, capture_output=True, text=True)
    lines = p.stdout.splitlines()
    from .mutants import test_name
    failed, xfailed = ([test_name(x[len(word):]) for x in lines if x.startswith(word)] for word in ("FAILED ", "XFAIL "))
    return p.returncode, failed, xfailed, p.stdout + p.stderr


def mutants(a) -> int:
    from .mutants import BadList, load, own_entries
    prefix = a.prefix or os.path.basename(os.path.normpath(a.path))
    try:
        entries = (own_entries(a.path) if a.prefix in (None, "own") else []) + load(prefix)
    except BadList as e:
        print(f"incentive-ci: {e}", file=sys.stderr)
        return 2
    if not entries:
        print(f"incentive-ci: nothing to try. For your own subnet, list changes of your scoring code in {os.path.join(a.path, 'mutations.py')}:\n"
              '  MUTATIONS = {"no_cap": ("mysubnet/scoring.py", "min(score, CAP)", "score")}\n'
              f"(and there is no built-in list called {prefix!r}; built in are sn13 and synth)", file=sys.stderr)
        return 2
    known = {k for k in (a.known or "").split(",") if k}
    rc0, _, known_issues, out0 = _one(a.path, None)   # strict-xfail tests in the unmutated run = known issues
    if rc0 != 0:
        print(out0)
        print(f"incentive-ci: the unmutated suite must pass first (exit {rc0}): fix what failed, or mark it as known (KNOWN in test_incentives.py, or a strict xfail)")
        return 2
    rows, bad, why = [], 0, {}
    for e in entries:
        rc, failed, _, out = _one(a.path, e.name)
        fixes = [t for t in failed if t in known_issues]   # a strict xfail that now passes fails the run: the change fixes it
        broke = [t for t in failed if t not in fixes]
        if e.kind == "proposal":
            verdict = "PROPOSAL" if rc in (0, 1) else f"ERROR (exit {rc})"
            if rc not in (0, 1):
                bad += 1
        elif rc == 1 and broke:
            verdict = "caught"
        elif rc == 0 or (rc == 1 and not broke):
            verdict = "known survivor" if e.name in known else "SURVIVED"
            if fixes:
                verdict += " (only fixes a known issue)"
            bad += e.name not in known
        else:
            verdict = f"ERROR (exit {rc})"
            bad += 1
            why[e.name] = next((x[:300].replace("|", "\\|") for x in out.splitlines() if x.startswith(("ERROR ", "incentive-ci: "))), "")
        rows.append((e, verdict, broke, fixes))
    lines = [f"# Mutation report: {a.path}", "",
             "| entry | rule changed | where (subnet source) | result | tests that failed |",
             "|---|---|---|---|---|"]
    for e, verdict, broke, fixes in rows:
        what = why.get(e.name) or _short(broke) or "none"
        if fixes and e.kind == "mutation":
            what += f"; fixes known issue: {', '.join(fixes)}"
        if e.kind == "proposal":
            what = f"fixes: {', '.join(fixes) or 'none'}; breaks: {_short(broke) or 'none'}"
        lines.append(f"| `{e.name}` | {e.rule} | {e.cite} | {verdict} | {what} |")
    n_mut = sum(1 for e, *_ in rows if e.kind == "mutation")
    n_caught = sum(1 for e, v, *_ in rows if e.kind == "mutation" and v == "caught")
    lines += ["", f"{n_caught} of {n_mut} mutations caught."]
    text = "\n".join(lines)
    print(text)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    return 1 if bad else 0


def _short(tests) -> str:
    """test_x[1], test_x[3] -> test_x (2 cases)"""
    base = {}
    for t in tests:
        base.setdefault(t.split("[", 1)[0], []).append(t)
    return ", ".join(f"{b} ({len(v)} cases)" if len(v) > 1 else b for b, v in sorted(base.items()))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="incentive-ci", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=GUIDE,
                                description="Tests whom a Bittensor subnet's scoring code pays.")
    from .init import _version
    p.add_argument("--version", action="version", version=f"incentive-ci {_version()}")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a subnet's incentive tests")
    r.add_argument("path", help="the tests, e.g. tests/incentives (written by: incentive-ci init)")
    r.add_argument("--economics", default=None, help="TOML snapshot (default: <path>/economics.toml if present)")
    r.add_argument("--json", default=None)
    r.add_argument("--mutate", default=None, help="apply a named rule mutation (positive control), e.g. own:no_cap from <path>/mutations.py")
    m = sub.add_parser("mutants", help="mutation report: which scoring rules no test guards")
    m.add_argument("path", help="the tests, e.g. tests/incentives; the changes to try are read from mutations.py in it")
    m.add_argument("--prefix", default=None, help="a built-in list: sn13 or synth (default: the directory name)")
    m.add_argument("--known", default=None, help="comma-separated survivors already accepted (do not fail the report)")
    m.add_argument("--md", default=None, help="also write the report as Markdown here")
    i = sub.add_parser("init", help="write a starter suite and a CI job for your subnet: --scorer for any layout, nothing for the subnet template")
    i.add_argument("path", nargs="?", default=".", help="the subnet repository (default: .)")
    i.add_argument("--force", action="store_true", help="overwrite files written by an earlier init")
    i.add_argument("--package", default=None, help="the subnet package dir, if more than one looks like the template's")
    i.add_argument("--scorer", default=None, metavar="MODULE:FUNCTION", help="for any layout: the function that turns miner "
                   "records into weights, e.g. mysubnet.validator.scoring:compute_weights")
    i.add_argument("--ci", default="github", choices=["github", "gitlab"],
                   help="where the push check runs: a GitHub Actions workflow (default) or a GitLab CI job")
    e = sub.add_parser("epoch", help="compare one real epoch of any subnet, mainnet or testnet, with our consensus step (read-only)")
    e.add_argument("--netuid", type=int, required=True)
    e.add_argument("--block", type=int, default=None, help="use the newest epoch at or before this block (default: now)")
    e.add_argument("--network", default="finney", choices=["finney", "test"], help="finney = mainnet (default), test = testnet (recent epochs only)")
    e.add_argument("--url", default=None, help="another node, e.g. of your own chain (old blocks need an archive node)")
    e.add_argument("-v", "--verbose", action="store_true", help="also show the five miners with the largest differences")
    e.add_argument("--json", default=None, help="write the verdict, the largest difference and everything that was read to this file")
    x = sub.add_parser("impact", help="which real miners gain and lose if the scoring code changes (SN13 only, for now)")
    for f in ("--base-code", "--head-code", "--base", "--head", "--state", "--time", "--md"):
        x.add_argument(f, default=None)
    x.add_argument("--epoch", default=None, help="a file from: incentive-ci epoch --json (without it: one validator's weights only)")
    x.add_argument("--validator", type=int, default=None, help="uid of the validator whose numbers are in --state")
    x.add_argument("--title", default="Scoring change: who gains, who loses")
    a, rest = p.parse_known_args(argv)
    if a.cmd == "impact":
        if rest:
            p.error(f"unknown arguments: {rest}")
        from .impact import main as impact_main
        return impact_main(a)
    if a.cmd == "epoch":
        if rest:
            p.error(f"unknown arguments: {rest}")
        from .epoch import NODES, main as epoch_main
        return epoch_main(a.netuid, a.block, a.url or NODES[a.network], a.json, a.verbose)
    if a.cmd == "init":
        if rest:
            p.error(f"unknown arguments: {rest}")
        if a.scorer and a.package:
            p.error("--package is for the subnet template; --scorer names the function itself")
        if a.scorer:
            from .init_scorer import main as scorer_main
            return scorer_main(a.path, a.scorer, a.force, a.ci)
        from .init import main as init_main
        return init_main(a.path, a.force, a.package, a.ci)
    if a.cmd == "mutants":
        if rest:
            p.error(f"unknown arguments: {rest}")
        return mutants(a)
    return run(a, rest)


if __name__ == "__main__":
    sys.exit(main())
