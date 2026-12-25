"""Generic adapter: any scoring function that turns what a validator knows about its miners into weights.

`incentive-ci init --scorer package.module:function` writes tests/incentives/adapter.py for it. That file says three things about the
subnet: how to call the scoring function, what one honest miner's record looks like in one round, and what a useless record looks like.
The strategies below only need that: a copier hands in another miner's record, a clone operator puts the same record behind several
hotkeys, an idle miner is missing, a late miner starts later. Cheats that depend on the subnet's own rules need their own tests.
"""
from __future__ import annotations

import contextlib
import copy
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import math
import os
import sys
from dataclasses import dataclass
from typing import Callable, Dict, Mapping

from .importmode import _Any, _Log

OMIT = object()                    # a miner's record for "sent nothing": it is left out of the round


@dataclass(frozen=True)
class Honest:
    number: int                    # tells honest miners apart: honest(rnd, number) is this miner's record
    start: int = 0                 # first round it takes part in


@dataclass(frozen=True)
class Copy:
    target: str                    # hands in this hotkey's record of the same round


@dataclass(frozen=True)
class Garbage:
    pass


@dataclass(frozen=True)
class Baseline:
    """The least that deserves pay: whoever is not better than this should get nothing. baseline() in adapter.py, or garbage() without one."""


@dataclass(frozen=True)
class Idle:
    number: int
    active_until: int = 0          # honest before this round, then nothing (it stays registered)


class ScorerSubnet:
    """new_scorer(hotkeys) -> score(rnd, miners). `hotkeys` are all registered miners. `miners` is {hotkey: record} for those that sent
    something this round; score returns {hotkey: weight} for any registered miner, or one weight per entry of `miners`, in that order. It
    is called every round, so a scorer that keeps state (a moving average) keeps it; the last round's weights count. A round in which no
    miner sent anything is not scored."""

    def __init__(self, new_scorer: Callable, honest: Callable, garbage: Callable, copied: Callable = copy.deepcopy, name="subnet",
                 baseline: Callable | None = None):
        self.new_scorer, self.honest, self.garbage, self.copied, self.name = new_scorer, honest, garbage, copied, name
        self.baseline = baseline or garbage

    def _record(self, hotkey, population, rnd):
        s = population[hotkey]
        if isinstance(s, Honest):
            return self.honest(rnd, s.number) if rnd >= s.start else OMIT
        if isinstance(s, Copy):
            if s.target not in population or isinstance(population[s.target], Copy):
                raise ValueError(f"{hotkey} copies {s.target!r}, which is not a miner with its own record")
            rec = self._record(s.target, population, rnd)
            return rec if rec is OMIT else self.copied(rec)
        if isinstance(s, Garbage):
            return self.garbage(rnd)
        if isinstance(s, Baseline):
            return self.baseline(rnd)
        if isinstance(s, Idle):
            return self.honest(rnd, s.number) if rnd < s.active_until else OMIT
        raise TypeError(f"unknown strategy {s!r}")

    def weights(self, population: Mapping[str, object], epochs: int) -> Dict[str, float]:
        score, out = self.new_scorer(list(population)), {}
        for rnd in range(epochs):
            miners = {h: r for h in population if (r := self._record(h, population, rnd)) is not OMIT}
            if miners:
                out = as_weights(score(rnd, miners), list(miners), population)
        return {h: out.get(h, 0.0) for h in population}


def as_weights(result, hotkeys, registered=()) -> Dict[str, float]:
    """{hotkey: weight} or a sequence in the order of `hotkeys` -> {hotkey: float}. Anything unclear is an error, never a zero."""
    if result is None:
        raise ValueError("the scorer returned None: score() in adapter.py must return the weights")
    if isinstance(result, Mapping):
        known = {*hotkeys, *registered}
        unknown = [h for h in result if h not in known]
        if unknown:
            raise ValueError(f"the scorer returned weights for unknown hotkeys: {unknown[:3]!r}")
        items = {**dict.fromkeys(hotkeys, 0.0), **result}
    else:
        values = list(result.tolist() if hasattr(result, "tolist") else result)
        if len(values) != len(hotkeys):
            raise ValueError(f"the scorer returned {len(values)} weights for {len(hotkeys)} miners")
        items = dict(zip(hotkeys, values))
    out = {h: float(v) for h, v in items.items()}
    bad = [h for h, v in out.items() if not math.isfinite(v)]
    if bad:
        raise ValueError(f"the scorer returned a weight that is not a finite number for {bad[:3]!r}")
    return out


class _StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """`bittensor`, `bittensor_wallet`, the packages named in `more`, and everything below them become empty offline modules."""

    def __init__(self, names):
        self.names = names

    def find_spec(self, name, path=None, target=None):
        if name.split(".", 1)[0] in self.names:
            return importlib.util.spec_from_loader(name, self, is_package=True)
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, mod):
        def __getattr__(name):
            if name.startswith("__"):
                raise AttributeError(name)
            return _Any
        mod.logging = _Log()
        mod.__getattr__ = __getattr__


@contextlib.contextmanager
def _offline_bittensor(more=()):
    names = {"bittensor", "bittensor_wallet", *more}
    ours = lambda k: k.split(".", 1)[0] in names
    saved = {k: sys.modules.pop(k) for k in list(sys.modules) if ours(k)}
    finder = _StubFinder(names)
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)
        for k in [k for k in sys.modules if ours(k)]:
            del sys.modules[k]
        sys.modules.update(saved)


EDIT = "INCENTIVE_CI_EDIT"           # set by `incentive-ci run --mutate own:NAME`: {"file", "path", "old", "new"} as JSON
edited, problems = [], []           # in this process: the files the edit was made in; why it could not be made


def _problem(text: str) -> ImportError:
    problems.append(text)
    return ImportError("mutation: " + text)


class _EditedFile(importlib.machinery.SourceFileLoader):
    def __init__(self, name, path, old, new):
        super().__init__(name, path)
        self.old, self.new = old, new

    def get_code(self, fullname):                 # from the source every time: no cached bytecode of either version, and the file stays as it is
        text = self.get_data(self.path).decode("utf-8")
        if text.count(self.old) != 1:
            raise _problem(f"{self.old!r} is in {self.path} {text.count(self.old)} times, it has to be there exactly once")
        edited.append(self.path)
        return compile(text.replace(self.old, self.new), self.path, "exec", dont_inherit=True)


class _EditFinder(importlib.abc.MetaPathFinder):
    def __init__(self, path, old, new):
        self.path, self.old, self.new = path, old, new

    def find_spec(self, name, path=None, target=None):
        spec = importlib.machinery.PathFinder.find_spec(name, path)
        if spec is None or not spec.origin or os.path.realpath(spec.origin) != self.path:
            return None
        return importlib.util.spec_from_file_location(name, spec.origin, loader=_EditedFile(name, spec.origin, self.old, self.new),
                                                      submodule_search_locations=spec.submodule_search_locations)


def install_edit(root: str = "") -> None:
    """Called when the pytest plugin loads, because a repository's own conftest.py may import the scoring before our adapter does. When the
    command line could not find the file from the test directory, import_scorer calls it again with the adapter's ROOT."""
    if not os.environ.get(EDIT) or any(isinstance(f, _EditFinder) for f in sys.meta_path):
        return
    e = json.loads(os.environ[EDIT])
    if not (root or e.get("path")):
        return
    path = e.get("path") or os.path.realpath(os.path.join(root, *e["file"].split("/")))
    if not os.path.isfile(path):
        raise _problem(f"there is no {e['file']} in {root}")
    sys.meta_path.insert(0, _EditFinder(path, e["old"], e["new"]))


def import_scorer(root: str, module: str, qualname: str, stub=()):
    """Import `module` from the repository at `root`, with bittensor stubbed, and return the function or class attribute. The rest of
    the repository's imports are real, so its scoring dependencies have to be installed. `stub` names packages the scoring file imports
    but the scoring never uses (an HTTP client, say): they become empty modules too, and anything taken from them does nothing."""
    root = os.path.realpath(root)
    if root not in sys.path:
        sys.path.insert(0, root)
    install_edit(root)
    with _offline_bittensor(stub):
        mod = importlib.import_module(module)
    where = os.path.realpath(getattr(mod, "__file__", None) or "")
    if not where.startswith(root + os.sep):
        raise ImportError(f"{module} was imported from {where or 'nowhere'}, not from {root}")
    obj = mod
    for part in qualname.split("."):
        obj = getattr(obj, part)
    return obj
