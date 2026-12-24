"""Run the Synth incentive suite (examples/synth/test_incentives.py) on Synth's OWN code, and the rule mutations as one-line text
patches to it.

RUN THIS ONLY INSIDE A SANDBOX: with --adapter real it imports and executes a third-party checkout (mode-network/synth-subnet).
See README.md in this folder. With --adapter port nothing from Synth is imported.

  python -I -u run_real.py --ic <incentive-ci root> --synth <synth-subnet @769abfd> [--site <deps dir>] suite   --out <dir>
  python -I -u run_real.py --ic ... --synth ... mutants --out <dir>      # baseline + each mutation + a no-op control, one subprocess each
  python -I -u run_real.py --ic ... --synth ... selfcheck                # imports, versions, where every module came from
  python -I -u run_real.py --ic ... --adapter port suite --out <dir>     # the port, for the comparison (compare.py)

Outputs (JSON): rows-<tag>.json (case, strategy, hotkeys, share, per_hotkey), averages-<tag>.json (each run's smoothed score per
hotkey, before the softmax), outcomes-<tag>.json (test -> outcome), mutants-<adapter>.json.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

R, MA = "synth/validator/reward.py", "synth/validator/moving_average.py"
# Each mutation is the same rule change as the port's catalogue entry (incentive_ci/ports/synth_mutants.py), as a text patch to
# Synth's own file: (file, exact old text, new text). The old text must occur exactly once, or the run stops.
MUTATIONS = {
    "synth:softmax_sign": [(R, "    scaled_scores = beta * score_values", "    scaled_scores = -beta * score_values")],        # L481
    "synth:miss_fill_lowest": [(R, "    filled_scores = np.where(score_values == -1, percentile95, score_values)",
                                "    filled_scores = np.where(score_values == -1, np.min(score_values[score_values != -1]), "
                                "score_values)")],                                                                         # L470
    "synth:no_outlier_cap": [(R, "    if median > 0:", "    if False:")],                                                   # L444
    "synth:p95_over_capped": [(R, "    uncapped = score_values[(score_values != -1) & ~was_capped]",
                               "    uncapped = score_values[(score_values != -1)]")],                                     # L464
    "synth:no_new_miner_backfill": [(MA, "new_miner_ids = miner_first[miner_first > global_min].index",
                                     "new_miner_ids = miner_first[miner_first < global_min].index")],                     # L68
    "synth:miss_fill_p75": [(R, "        uncapped if uncapped.size else score_values[score_values != -1], 95\n",
                             "        uncapped if uncapped.size else score_values[score_values != -1], 75\n")],             # L466
    "synth:outlier_cap_50x": [(R, "OUTLIER_SCORE_MEDIAN_MULTIPLE = 10.0", "OUTLIER_SCORE_MEDIAN_MULTIPLE = 50.0")],       # L418
    "synth:proposal_miss_scored_as_worst": [(R, "    filled_scores = np.where(score_values == -1, percentile95, score_values)",
                                             "    filled_scores = np.where(score_values == -1, np.max(uncapped if uncapped.size "
                                             "else score_values[score_values != -1]), score_values)")],               # L470
}
PROPOSALS = {"synth:proposal_miss_scored_as_worst"}
# Positive control for the mutation runner: a patch that changes no behaviour (a comment) must come out as a SURVIVOR.
CONTROL = {"control:comment_only": [(R, "# Valid scores are capped (above) but not otherwise compressed; only missed",
                                     "# (comment changed by the control run) Valid scores are capped; only missed")]}


def _setup_paths(a) -> None:
    if a.site:
        import site
        site.addsitedir(os.path.realpath(a.site))
    sys.path.insert(0, a.ic)


def _adapter(a):
    if a.adapter == "port":
        from incentive_ci.adapters.synth import Synth
        return Synth()
    if a.history:
        from examples.synth.real.history import SynthHistory, load_history
        return SynthHistory(load_history(a.synth))
    from incentive_ci.adapters.synth_real import SynthReal, load_synth
    return SynthReal(load_synth(a.synth))


def cmd_suite(a) -> int:
    import pytest
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    adapter = _adapter(a)
    tag = a.tag or a.adapter
    rows = os.path.join(a.out, f"rows-{tag}.json")
    outcomes: dict = {}
    averages: list = []
    swapped: list = []
    inner_weights = adapter.weights

    def recording(population, epochs=10):
        w = inner_weights(population, epochs)
        averages.append({hk: (v if v != float("inf") else None) for hk, v in adapter.averages.items()})
        return w
    adapter.weights = recording

    class Swap:
        def pytest_collection_modifyitems(self, session, config, items):
            for m in {it.module for it in items if getattr(it, "module", None) is not None}:
                if hasattr(m, "SN"):
                    m.SN = adapter
                    swapped.append(m.__name__)
            if len(swapped) != 1 or not items:
                raise pytest.UsageError(f"expected one Synth test module with an SN adapter, got {swapped} ({len(items)} tests)")

    class Outcomes:
        def pytest_runtest_logreport(self, report):
            if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
                nid = report.nodeid.split("::", 1)[-1]
                if hasattr(report, "wasxfail"):
                    outcomes[nid] = "xfailed" if report.skipped else "xpassed"
                elif report.failed and "XPASS(strict)" in str(report.longrepr):
                    outcomes[nid] = "xpassed-strict"
                else:
                    outcomes[nid] = report.outcome

    t0 = time.time()
    rc = int(pytest.main([os.path.join(a.ic, "examples", "synth", "test_incentives.py"), "-p", "incentive_ci.pytest_plugin",
                          "-p", "no:cacheprovider", "-q", "--tb=line", "-rfEx", "--ic-json", rows, "--rootdir", a.ic],
                         plugins=[Swap(), Outcomes()]))
    with open(os.path.join(a.out, f"averages-{tag}.json"), "w") as f:
        json.dump(averages, f)
    with open(os.path.join(a.out, f"outcomes-{tag}.json"), "w") as f:
        json.dump({"adapter": adapter.name, "rc": rc, "seconds": round(time.time() - t0, 1), "outcomes": outcomes}, f, indent=1)
    if not outcomes:
        print("run_real: 0 tests recorded; failing")
        return 2
    return rc


def _patched_copy(src: str, patches, tmp: str) -> str:
    dst = os.path.join(tmp, "synth")
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    for root, dirs, files in os.walk(dst):
        os.chmod(root, 0o755)
        for fn in files:
            os.chmod(os.path.join(root, fn), 0o644)
    for rel, old, new in patches:
        p = os.path.join(dst, rel)
        text = open(p, encoding="utf-8").read()
        if text.count(old) != 1:
            raise RuntimeError(f"patch target occurs {text.count(old)} times in {rel}: {old[:60]!r}")
        open(p, "w", encoding="utf-8").write(text.replace(old, new))
    return dst


def cmd_mutants(a) -> int:
    def one(name, patches):
        with tempfile.TemporaryDirectory(prefix="ic-mut-") as tmp:
            env = {k: v for k, v in os.environ.items() if k != "INCENTIVE_CI_MUTATION"}
            src = a.synth
            if a.adapter == "real" and patches:
                src = _patched_copy(a.synth, patches, tmp)
            elif a.adapter == "port" and name and not name.startswith("control:"):
                env["INCENTIVE_CI_MUTATION"] = name
            tag = f"{a.adapter}-{(name or 'baseline').replace(':', '_')}"
            cmd = [sys.executable, "-I", "-u", os.path.abspath(__file__), "--ic", a.ic, "--synth", src or "", "--adapter",
                   a.adapter] + (["--site", a.site] if a.site else []) + ["suite", "--out", a.out, "--tag", tag]
            p = subprocess.run(cmd, env=env, capture_output=True, text=True)
            try:
                res = json.load(open(os.path.join(a.out, f"outcomes-{tag}.json")))
            except OSError:
                res = {"rc": p.returncode, "outcomes": {}}
            print(f"run_real: {name or 'baseline'}: rc={p.returncode}, {len(res['outcomes'])} tests, {res.get('seconds')} s", flush=True)
            if p.returncode not in (0, 1):
                print(p.stdout[-3000:], p.stderr[-3000:])
            return p.returncode, res["outcomes"]

    rc0, base = one(None, None)
    if rc0 != 0 or not base:
        print(f"run_real: the unmutated suite must pass first (rc {rc0}, {len(base)} tests)")
        return 2
    known = {t for t, o in base.items() if o == "xfailed"}
    report, bad = [], 0
    entries = dict(MUTATIONS)
    if a.adapter == "real":
        entries.update(CONTROL)
    for name, patches in entries.items():
        rc, out = one(name, patches)
        failed = sorted(t for t, o in out.items() if o in ("failed", "xpassed-strict"))
        fixes = [t for t in failed if t in known]
        broke = [t for t in failed if t not in known]
        if name in PROPOSALS:
            verdict = "PROPOSAL" if rc in (0, 1) and out else f"ERROR (exit {rc})"
        elif rc == 1 and broke:
            verdict = "caught"
        elif rc in (0, 1) and out:
            verdict = "SURVIVED"
        else:
            verdict = f"ERROR (exit {rc}, {len(out)} tests)"
        if name.startswith("control:"):
            ok = verdict == "SURVIVED"
            print(f"run_real: positive control {name}: {verdict} ({'as expected' if ok else 'UNEXPECTED: the runner is broken'})")
            bad += not ok
        elif name not in PROPOSALS:
            bad += verdict != "caught"
        else:
            bad += verdict.startswith("ERROR")
        report.append({"entry": name, "verdict": verdict, "failed": broke, "fixes_known_issue": fixes,
                       "patch": [{"file": f, "old": o, "new": n} for f, o, n in (patches or [])] if a.adapter == "real" else None})
    with open(os.path.join(a.out, f"mutants-{a.adapter}.json"), "w") as f:
        json.dump({"adapter": a.adapter, "baseline": base, "entries": report}, f, indent=1)
    muts = [r for r in report if not r["entry"].startswith("control:") and r["entry"] not in PROPOSALS]
    print(f"run_real: {sum(r['verdict'] == 'caught' for r in muts)} of {len(muts)} mutations caught ({a.adapter})")
    return 1 if bad else 0


def cmd_selfcheck(a) -> int:
    import platform
    from incentive_ci.adapters.synth_real import MODULES, STUBBED, SYNTH_COMMIT, load_synth
    sy = load_synth(a.synth)
    out = {"python": platform.python_version(), "synth_commit_expected": SYNTH_COMMIT, "root": sy.root}
    for m in ("numpy", "pandas", "properscoring", "pydantic", "numba"):
        try:
            mod = __import__(m)
            out[m] = getattr(mod, "__version__", "?")
        except ImportError:
            out[m] = None
    out["modules"] = {m: sys.modules[m].__file__ for m in MODULES}
    out["stubbed"] = {m: getattr(sys.modules[m], "__file__", None) for m in STUBBED}
    out["bittensor_is_stub"] = not vars(sys.modules["bittensor"]).get("__file__")
    out["competition"] = {"label": sy.comp.label, "time_increment": sy.comp.time_increment,
                          "scoring_intervals": sy.comp.scoring_intervals, "softmax_beta": sy.comp.softmax_beta}
    # positive control: a rejected answer and a scored one through Synth's own function
    import numpy as np
    real = np.linspace(100.0, 101.0, 289)
    sims = np.tile(real, (10, 1))
    zero = sims.copy()
    zero[0, 5] = 0.0
    out["score_identical_paths"] = float(sy.total_score(sims, real, 300, sy.comp.scoring_intervals, {})[0])
    out["score_zero_price"] = float(sy.total_score(zero, real, 300, sy.comp.scoring_intervals, {})[0])
    print(json.dumps(out, indent=1))
    ok = out["bittensor_is_stub"] and all(v is None for v in out["stubbed"].values()) and out["score_zero_price"] == -1.0 \
        and abs(out["score_identical_paths"]) < 1e-9
    if a.out:
        with open(os.path.join(a.out, "selfcheck.json"), "w") as f:
            json.dump(out, f, indent=1)
    print("selfcheck", "OK" if ok else "FAILED")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ic", required=True, help="incentive-ci root")
    ap.add_argument("--synth", default="", help="synth-subnet checkout at 769abfd (needed for --adapter real)")
    ap.add_argument("--site", default="", help="extra site-packages dir with numpy, pandas, properscoring, pydantic, pytest")
    ap.add_argument("--adapter", choices=("real", "port"), default="real")
    ap.add_argument("--tag", default="")
    ap.add_argument("--history", action="store_true", help="--synth is an older commit: use the adapter in history.py (suite only)")
    ap.add_argument("cmd", choices=("suite", "mutants", "selfcheck"))
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    if a.adapter == "real" and not a.synth:
        ap.error("--adapter real needs --synth")
    a.ic = os.path.realpath(a.ic)
    if a.out:
        os.makedirs(a.out, exist_ok=True)
    _setup_paths(a)
    return {"suite": cmd_suite, "mutants": cmd_mutants, "selfcheck": cmd_selfcheck}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
