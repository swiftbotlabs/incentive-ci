"""pytest plugin: `incentive` fixture + a summary table of what each strategy earned, printed after the run.

Options: --ic-economics PATH (a TOML snapshot: see examples/sn13/economics.toml), --ic-json PATH (write every recorded result).
"""
from __future__ import annotations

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


def pytest_configure(config):
    from .mutants import apply_from_env
    name = apply_from_env()                 # INCENTIVE_CI_MUTATION, set by `incentive-ci run --mutate NAME`
    if name:
        config._ic_mutation = name


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    """A mutation in a file that the tests never import proves nothing: that is an error, not a rule that no test guards."""
    from . import scorer
    if os.environ.get(scorer.EDIT) and not scorer.edited and exitstatus in (0, 1):
        why = scorer.problems[0] if scorer.problems else f"the scoring never imported {json.loads(os.environ[scorer.EDIT])['file']} through import_scorer"
        print(f"\nERROR mutation not applied: {why}")
        session.exitstatus = 3


def pytest_addoption(parser):
    g = parser.getgroup("incentive-ci")
    g.addoption("--ic-economics", default=None, help="TOML with miner_tao_per_day, registration_tao, horizon_days, source")
    g.addoption("--ic-json", default=None, help="write all recorded results as JSON here")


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
