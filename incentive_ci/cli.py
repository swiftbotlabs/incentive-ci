"""incentive-ci run <dir> [--economics FILE] [--json FILE] [--mutate NAME] [pytest args...]

Runs the incentive tests in <dir> with the plugin loaded and prints what each strategy earned. Exit code = pytest's (0 = no strategy
that the tests forbid pays). --mutate applies a named mutation of the subnet's rules (e.g. sn13:no_p2p_cap) to show the tests catch it.
"""
from __future__ import annotations

import argparse
import os
import sys


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="incentive-ci")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a subnet's incentive tests")
    r.add_argument("path")
    r.add_argument("--economics", default=None, help="TOML snapshot (default: <path>/economics.toml if present)")
    r.add_argument("--json", default=None)
    r.add_argument("--mutate", default=None, help="apply a named rule mutation (positive control)")
    a, rest = p.parse_known_args(argv)
    import pytest
    from importlib.metadata import entry_points
    installed = any(e.name == "incentive_ci" for e in entry_points(group="pytest11"))
    args = [a.path, "-q", "-p", "no:cacheprovider", "-W", "ignore::pytest.PytestAssertRewriteWarning"] + ([] if installed else ["-p", "incentive_ci.pytest_plugin"])
    econ = a.economics or (os.path.join(a.path, "economics.toml") if os.path.exists(os.path.join(a.path, "economics.toml")) else None)
    if econ:
        args += ["--ic-economics", econ]
    if a.json:
        args += ["--ic-json", a.json]
    if a.mutate:
        os.environ["INCENTIVE_CI_MUTATION"] = a.mutate
        print(f"incentive-ci: MUTATION {a.mutate} applied (expect failures: that is the point)")
    return int(pytest.main(args + rest))


if __name__ == "__main__":
    sys.exit(main())
