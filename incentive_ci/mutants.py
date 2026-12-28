"""Named rule mutations and proposed rule changes for a subnet's scoring code, and the mutation report.

A *mutation* breaks one scoring rule the way a careless commit could (remove a cap, drop a penalty). Running a subnet's incentive tests
under it must fail; if they still pass, no test guards that rule (a "survivor"), which the report lists.
A *proposal* is a rule change someone wants to make (a fix). The report says which tests it fixes (a strict-xfail known issue that now
passes) and which it breaks.

Each entry patches module attributes of a port or adapter for the duration of one test run (one subprocess per entry in the report).
Select one with `incentive-ci run <dir> --mutate NAME` (sets INCENTIVE_CI_MUTATION; the pytest plugin applies it at start-up).

Your own subnet needs no catalogue here: <dir>/mutations.py lists lines of your scoring code and what a careless commit could make of them.
Their names start with "own:". The change is made while the file is imported (scorer.import_scorer); the file itself is never written.
"""
from __future__ import annotations

import ast
import importlib
import os
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

# modules that define entries, imported on demand: prefix -> module
CATALOGUES = {"sn13": "incentive_ci.ports.sn13_mutants", "synth": "incentive_ci.ports.synth_mutants",
              "vanta": "incentive_ci.ports.vanta_mutants",
              "gradients": "incentive_ci.ports.gradients_mutants",
              "nova": "incentive_ci.ports.nova_mutants"}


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


_TEST = re.compile(r"\.py::(.*)$")
_NAME = re.compile(r"[^\s\[]+(?:\[.*?\])?(?= - |$)")


def test_name(line: str) -> str:
    """The test's name in a pytest id or in a "FAILED <id> - <why>" line. What comes before ".py::" is a path and can hold anything: spaces,
    and for a file outside pytest's root on Windows also a drive and "::" ("C::Users::me::test_a.py::test_b")."""
    m = _TEST.search(line)
    rest = m.group(1) if m else line.split("::", 1)[-1]
    n = _NAME.match(rest)
    return n.group(0) if n else rest


class BadList(ValueError):
    pass


def own(path: str) -> Dict[str, dict]:
    """MUTATIONS in <path>/mutations.py -> {"own:name": {"file", "old", "new"}}. The file is read with ast, not run."""
    file = os.path.join(path, "mutations.py")
    if not os.path.isfile(file):
        return {}
    with open(file, encoding="utf-8") as f:
        try:
            tree = ast.parse(f.read())
            found = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and [getattr(t, "id", "") for t in n.targets] == ["MUTATIONS"]]
        except (SyntaxError, ValueError) as e:
            raise BadList(f"{file}: MUTATIONS has to be a plain dictionary of texts ({e})")
    out = {}
    for name, v in (found[0] if found and isinstance(found[0], dict) else {}).items():
        if not (isinstance(name, str) and isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, str) for x in v) and v[1] and v[1] != v[2]):
            raise BadList(f"{file}: {name!r} has to be (file, the code as it is, the code after the change)")
        out["own:" + name] = dict(zip(("file", "old", "new"), v))
    return out


def own_entries(path: str) -> List[Entry]:
    one = lambda text: " ".join(text.split())
    return [Entry(n, f"`{one(e['old'])}` becomes `{one(e['new'])}`".replace("|", "\\|"), e["file"], "mutation") for n, e in own(path).items()]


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
