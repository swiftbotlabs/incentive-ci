"""pytest plugin: `incentive` fixture + a summary table of what each strategy earned, printed after the run.

Options: --ic-economics PATH (a TOML snapshot: see examples/sn13/economics.toml), --ic-json PATH (write every recorded result).
"""
from __future__ import annotations

import argparse
import json
import os
from typing import List

import pytest

from .core import Economics, Result, simulate
from .mutants import test_name
from .scorer import install_edit

# Other tools read this file (Subnet Red Team Kit ships an adapter for it). A row may get new fields; `case`, `strategy`, `hotkeys`, `share` and
# `per_hotkey` stay as they are. Anything else needs a new version here.
RUN_SCHEMA = "incentive-ci/run-v1"

install_edit()                              # only with `--mutate own:NAME`: before any conftest.py is imported

_RAN = {"n": 0}                             # tests whose body executed (passed/failed/xfailed/xpassed); a genuine skip has no call phase


def pytest_configure(config):
    from .mutants import apply_from_env
    name = apply_from_env()                 # INCENTIVE_CI_MUTATION, set by `incentive-ci run --mutate NAME`
    if name:
        config._ic_mutation = name


def pytest_sessionstart(session):
    # Reset the ran-count at the start of every session so a second `pytest.main()` in the same process (a nested or
    # sequential `incentive-ci run`) counts only its own tests. Under xdist this runs on the controller before any
    # worker report arrives; each worker has its own process and its own (unread) counter.
    _RAN["n"] = 0


def pytest_runtest_logreport(report):
    # A call-phase report means the test body ran. xfail/xpass still run their body (and are meaningful guards), so they count as "ran".
    # A test skipped by importorskip (whole module) or pytest.skip() in setup never reaches the call phase, so it is NOT counted here.
    if report.when == "call":
        _RAN["n"] += 1


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    """A mutation in a file that the tests never import proves nothing: that is an error, not a rule that no test guards."""
    from . import scorer
    if os.environ.get(scorer.EDIT) and not scorer.edited and exitstatus in (0, 1):
        why = scorer.problems[0] if scorer.problems else f"the scoring never imported {json.loads(os.environ[scorer.EDIT])['file']} through import_scorer"
        print(f"\nERROR mutation not applied: {why}")
        session.exitstatus = 3
    # A green run in which no test body ran is not a pass: e.g. incentive-ci is not importable so every generated file's
    # importorskip skipped the whole suite, or everything was skipped/deselected. (exit 5 = nothing collected is already non-zero.)
    # This guard fires ONLY for our own `incentive-ci run` (which injects --ic-run): it must stay completely inert in anyone
    # else's pytest session, where our plugin is loaded via the pytest11 entry point. It never fires on --collect-only (editors
    # run that constantly), and under xdist it fires once on the controller (which receives every worker's reports, so _RAN is
    # the true total), never inside a worker.
    elif (exitstatus == 0 and _RAN["n"] == 0
          and session.config.getoption("ic_run", False)
          and not session.config.option.collectonly
          and not os.environ.get("PYTEST_XDIST_WORKER")):
        print("\nincentive-ci: no incentive tests ran (is incentive-ci installed? are there tests?) — not a pass")
        session.exitstatus = 1


def pytest_addoption(parser):
    g = parser.getgroup("incentive-ci")
    g.addoption("--ic-economics", default=None, help="TOML with miner_tao_per_day, registration_tao, horizon_days, source")
    g.addoption("--ic-json", default=None, help="write all recorded results as JSON here")
    # Hidden flag that `incentive-ci run` injects into its pytest args (see cli._pytest_args). It turns on the "no test
    # body ran -> not a pass" guard in pytest_sessionfinish and nothing else. It is a command-line option, so it is scoped
    # to that one pytest.main() invocation (no process-global leak) and xdist re-passes it to workers; the guard itself is
    # still restricted to the controller. In any other project's pytest run the flag is absent and defaults to False.
    g.addoption("--ic-run", dest="ic_run", action="store_true", default=False, help=argparse.SUPPRESS)


def load_economics(path: str | None) -> Economics | None:
    if not path:
        return None
    import tomllib
    with open(path, "rb") as f:
        d = tomllib.load(f)
    tao_day = d.get("miner_tao_per_day")
    if tao_day is None:  # derive: network TAO/day x subnet share x miner share
        tao_day = d["network_tao_per_day"] * d["subnet_emission_share"] * d.get("miner_share", 0.41)
    return Economics(float(tao_day), float(d["registration_tao"]), float(d.get("horizon_days", 30)), d.get("source", ""))


class Recorder:
    def __init__(self, economics: Economics | None):
        self.economics = economics
        self.rows: List[dict] = []

    def simulate(self, adapter, population, groups=None, epochs=60, label="", validators=1) -> Result:
        r = simulate(adapter, population, groups, epochs, validators)
        for g in (groups or {}):
            row = {"case": label, "strategy": g, "hotkeys": len(groups[g]), "share": r.share(g), "per_hotkey": r.per_hotkey(g)}
            if self.economics:
                row["tao_per_day"] = self.economics.tao_per_day(r.share(g))
                row["payback_days_per_hotkey"] = self.economics.payback_days(r.per_hotkey(g))
            self.rows.append(row)
        return r


_RECORDER: Recorder | None = None


@pytest.fixture(scope="session")
def incentive(request) -> Recorder:
    global _RECORDER
    if _RECORDER is None:
        _RECORDER = Recorder(load_economics(request.config.getoption("--ic-economics")))
    return _RECORDER


def _escape(text: str, prop: bool = False) -> str:
    """GitHub workflow-command escaping: a test name must not be able to end the line or start another command."""
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def _github_page(tr, econ) -> None:
    """In GitHub Actions: name each failed test on the run page (annotations) and put the earnings table in the job summary, so the
    result can be read without opening the log."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    failed = [(test_name(r.nodeid), r) for r in tr.stats.get("failed", []) + tr.stats.get("error", [])]
    for name, r in failed:
        crash = getattr(getattr(r, "longrepr", None), "reprcrash", None)
        why = crash.message.splitlines()[0] if crash and crash.message else str(getattr(r, "longrepr", "")).strip()[:200] or "failed"
        tr.write_line(f"::error title={_escape('incentive-ci: ' + name, True)}::{_escape(why)}")
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    cell = lambda x: str(x).replace("|", "\\|").replace("\n", " ").replace("<", "&lt;")
    lines = ["### Incentive CI: " + (f"{len(failed)} failed" if failed else "all incentive tests hold"), ""]
    lines += [f"- `{name.replace('`', '')}`" for name, _ in failed] + ([""] if failed else [])
    lines += ["| case | strategy | hotkeys | share | per hotkey |" + (" TAO/day |" if econ else ""),
              "|---|---|---:|---:|---:|" + ("---:|" if econ else "")]
    for r in _RECORDER.rows:
        lines.append(f"| {cell(r['case'])} | {cell(r['strategy'])} | {r['hotkeys']} | {r['share']:.5f} | {r['per_hotkey']:.5f} |"
                     + (f" {r['tao_per_day']:.4f} |" if econ else ""))
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    if not _RECORDER or not _RECORDER.rows:
        return
    tr = terminalreporter
    tr.section("incentive-ci: what each strategy earned")
    econ = _RECORDER.economics
    head = f"{'case':<34} {'strategy':<14} {'hotkeys':>7} {'share':>9} {'per hotkey':>11}"
    if econ:
        head += f" {'TAO/day':>9} {'payback h':>10}"
    tr.write_line(head)
    for r in _RECORDER.rows:
        line = f"{r['case'][:34]:<34} {r['strategy'][:14]:<14} {r['hotkeys']:>7} {r['share']:>9.5f} {r['per_hotkey']:>11.5f}"
        if econ:
            pb = r["payback_days_per_hotkey"]
            line += f" {r['tao_per_day']:>9.4f} {('never' if pb is None else f'{pb*24:.2f}'):>10}"
        tr.write_line(line)
    if econ:
        tr.write_line(f"economics: {econ.miner_tao_per_day:.2f} TAO/day to all miners, registration {econ.registration_tao} TAO"
                      f" ({econ.source})")
    _github_page(tr, econ)
    out = config.getoption("--ic-json")
    if out:
        with open(out, "w") as f:
            json.dump({"schema": RUN_SCHEMA, "rows": _RECORDER.rows}, f, indent=1)
