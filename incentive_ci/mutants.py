"""Named rule mutations and proposed rule changes for a subnet's scoring code, and the mutation report.

A *mutation* breaks one scoring rule the way a careless commit could (remove a cap, drop a penalty). Running a subnet's incentive tests
under it must fail; if they still pass, no test guards that rule (a "survivor"), which the report lists.
A *proposal* is a rule change someone wants to make (a fix). The report says which tests it fixes (a strict-xfail known issue that now
passes) and which it breaks.

Each entry patches module attributes of a port or adapter for the duration of one test run (one subprocess per entry in the report).
Select one with `incentive-ci run <dir> --mutate NAME` (sets INCENTIVE_CI_MUTATION; the pytest plugin applies it at start-up).
"""
from __future__ import annotations

import importlib
import os
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

# modules that define entries, imported on demand: prefix -> module
CATALOGUES = {"sn13": "incentive_ci.ports.sn13_mutants", "synth": "incentive_ci.ports.synth_mutants"}


@dataclass
class Entry:
    name: str
    rule: str                     # what the entry changes, in one line
    cite: str                     # where the rule lives in the subnet's code
    kind: str                     # "mutation" or "proposal"
    apply: Optional[Callable[[], None]] = None   # None: applied by the test file itself (reads INCENTIVE_CI_MUTATION)


REGISTRY: Dict[str, Entry] = {}


def register(name: str, rule: str, cite: str, kind: str = "mutation"):
    def deco(fn):
        REGISTRY[name] = Entry(name, rule, cite, kind, fn)
        return fn
    return deco


def declare(name: str, rule: str, cite: str, kind: str = "mutation") -> None:
    """An entry that a test file applies itself (no patch here)."""
    REGISTRY[name] = Entry(name, rule, cite, kind, None)


def load(prefix: str) -> List[Entry]:
    mod = CATALOGUES.get(prefix)
    if mod:
        importlib.import_module(mod)
    return [e for n, e in REGISTRY.items() if n.split(":", 1)[0] == prefix]


def apply_from_env() -> Optional[str]:
    name = os.environ.get("INCENTIVE_CI_MUTATION", "")
    if not name:
        return None
    load(name.split(":", 1)[0])
    e = REGISTRY.get(name)
    if e is None:
        # unknown names are left to the test files (e.g. template:reward_always_one); a typo then changes nothing, which the report
        # shows as a survivor, and the CI positive control (exit code must be exactly 1) fails.
        return name
    if e.apply:
        e.apply()
    return name
