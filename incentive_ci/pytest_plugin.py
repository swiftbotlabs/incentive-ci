"""pytest plugin: `incentive` fixture + a summary table of what each strategy earned, printed after the run.

Options: --ic-economics PATH (a TOML snapshot: see examples/sn13/economics.toml), --ic-json PATH (write every recorded result).
"""
from __future__ import annotations

import json
from typing import List

import pytest

from .core import Economics, Result, simulate


def pytest_configure(config):
    from .mutants import apply_from_env
    name = apply_from_env()                 # INCENTIVE_CI_MUTATION, set by `incentive-ci run --mutate NAME`
    if name:
        config._ic_mutation = name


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
    out = config.getoption("--ic-json")
    if out:
        with open(out, "w") as f:
            json.dump(_RECORDER.rows, f, indent=1)
