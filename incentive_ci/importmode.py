"""Import mode: run a subnet's OWN scoring code offline, with `bittensor` replaced by a stub.

The subnet's scoring file is loaded by path (its package __init__ is not imported), so nothing touches a wallet, a chain or the
network. A method that lives on a validator class (e.g. `BaseValidatorNeuron.update_scores`) is taken out of its file with `ast`
and run on a small stand-in `self`. Everything executed is the subnet's own source text; nothing is rewritten.
"""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import sys
import types
from typing import Callable, Dict, Iterator


class _Log:
    def __getattr__(self, name):
        return lambda *a, **k: None


class _Any:
    """Absorbs any attribute access or call (types and helpers scoring code names but never needs offline)."""

    def __init__(self, *a, **k):
        pass

    def __getattr__(self, name):
        return _Any()

    def __call__(self, *a, **k):
        return _Any()


def bittensor_stub() -> types.ModuleType:
    bt = types.ModuleType("bittensor")
    bt.logging = _Log()
    def __getattr__(name):  # module-level __getattr__ (PEP 562)
        if name.startswith("__"):     # dunders (__file__, __path__, ...) stay missing: inspect and importlib probe them
            raise AttributeError(name)
        return _Any
    bt.__getattr__ = __getattr__  # type: ignore[attr-defined]
    return bt


@contextlib.contextmanager
def stubbed_bittensor() -> Iterator[types.ModuleType]:
    saved = {k: sys.modules[k] for k in list(sys.modules) if k == "bittensor" or k.startswith("bittensor.")}
    stub = bittensor_stub()
    sys.modules["bittensor"] = stub
    try:
        yield stub
    finally:
        sys.modules.pop("bittensor", None)
        sys.modules.update(saved)


def load_file(path: str, name: str) -> types.ModuleType:
    """Load one source file as a module, with bittensor stubbed while it imports."""
    with stubbed_bittensor():
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


def load_method(path: str, qualname: str) -> Callable:
    """Take `Class.method` (or a top-level `function`) out of a source file and return it as a plain function.

    The file's top-level imports are executed first (bittensor stubbed); an import that fails offline is skipped, and only the
    function's own source is executed after that, so the rest of the file (and its package) never runs."""
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src, filename=path)
    parts = qualname.split(".")
    body = tree.body
    node = None
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        for n in body:
            if last and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == part:
                node = n
            elif not last and isinstance(n, ast.ClassDef) and n.name == part:
                body = n.body
                break
        else:
            if not last:
                raise LookupError(f"{qualname}: {part} not found in {path}")
    if node is None:
        raise LookupError(f"{qualname} not found in {path}")
    ns: Dict[str, object] = {"__name__": f"incentive_ci_import:{qualname}"}
    with stubbed_bittensor():
        for n in tree.body:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                try:
                    exec(compile(ast.Module([n], []), path, "exec"), ns)
                except Exception:
                    pass
        node.decorator_list = []
        exec(compile(ast.Module([node], []), path, "exec"), ns)
    return ns[node.name]  # type: ignore[return-value]
