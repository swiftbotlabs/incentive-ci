"""Run the SN13 incentive suite (examples/sn13/test_incentives.py) on SN13's OWN code, and the rule mutations as small
text patches to it.

RUN THIS ONLY INSIDE A SANDBOX: with --adapter real it imports and executes a third-party checkout (macrocosm-os/data-universe).
See README.md in this folder for the sandbox we used and the exact command. With --adapter port nothing from SN13 is imported.

  python -I -u run_real.py --ic <incentive-ci root> --du <data-universe @588031c> [--site <deps dir>] suite   --out <dir>
  python -I -u run_real.py --ic ... --du ... mutants --out <dir>          # baseline + each mutation, one subprocess each
  python -I -u run_real.py --ic ... --du ... selfcheck                    # imports, versions, storage-isolation control

Outputs (JSON): rows-<tag>.json (case, strategy, hotkeys, share, per_hotkey), outcomes-<tag>.json (test -> outcome), mutants.json.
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

# Each mutation is the same rule change as the port's catalogue entry (incentive_ci/ports/sn13_mutants.py), written as a text patch to
# SN13's own file: (file, exact old text, new text). The old text must occur exactly once, or the run stops.
MS = "rewards/miner_scorer.py"
MUTATIONS = {
    "sn13:no_p2p_cap": [(MS, "p2p_capped = min(p2p_component, service_component) if service_component > 0 else 0.0",
                         "p2p_capped = p2p_component")],                                                         # L242
    "sn13:p2p_alone_counts": [(MS, "p2p_capped = min(p2p_component, service_component) if service_component > 0 else 0.0",
                               "p2p_capped = min(p2p_component, service_component) if service_component > 0 else p2p_component")],
    "sn13:no_size_split": [("storage/validator/sqlite_memory_validator_storage.py",
                            "(mi.contentSizeBytes * mi.contentSizeBytes * 1.0\n                         / NULLIF(TotalContent.bucketTotalBytes, 0)) AS scorableBytes",
                            "(mi.contentSizeBytes * 1.0) AS scorableBytes")],                                     # L277-278
    "sn13:no_spot_check_failures": [(MS, "result.is_valid * result.content_size_bytes_validated",
                                     "True * result.content_size_bytes_validated")],                             # L733
    "sn13:linear_credibility": [(MS, "_CREDIBILITY_EXP = 2.5", "_CREDIBILITY_EXP = 1.0")],                         # L49
    "sn13:no_growth_penalty": [(MS, "if previous_raw_score > 0 and score > previous_raw_score:", "if False:")],    # L664
    "sn13:no_age_limit": [("rewards/data_value_calculator.py", "data_age_in_hours = current_time_bucket_id - time_bucket_id",
                           "data_age_in_hours = 0")],                                                            # L104
    "sn13:s3_uncapped": [(MS, "return min(s3_boost, od_component * 2) * s3_cred", "return s3_boost * s3_cred")],  # L213
    "sn13:no_bucket_size_limit": [("common/data_v2.py", "if not 0 <= size_bytes <= constants.DATA_ENTITY_BUCKET_SIZE_LIMIT_BYTES:",
                                   "if not 0 <= size_bytes:"),                                                     # L57
                                  ("common/data_v2.py", "if not 0 <= scorable_bytes <= constants.DATA_ENTITY_BUCKET_SIZE_LIMIT_BYTES:",
                                   "if not 0 <= scorable_bytes:")],                                                # L61
    "sn13:softer_credibility": [(MS, "_CREDIBILITY_EXP = 2.5", "_CREDIBILITY_EXP = 2.0")],                         # L49
    "sn13:start_trusted": [(MS, "    STARTING_CREDIBILITY = 0\n", "    STARTING_CREDIBILITY = 1\n")],               # L43
    "sn13:fast_trust_recovery": [(MS, "        cred_alpha: float = 0.15,", "        cred_alpha: float = 0.6,")],     # L77
    "sn13:no_ageing_inside_limit": [("rewards/data_value_calculator.py",
                                     "return 1.0 - (data_age_in_hours / (2 * self.model.max_age_in_hours))", "return 1.0")],   # L113
    "sn13:bucket_limit_190mb": [("common/constants.py", "DATA_ENTITY_BUCKET_SIZE_LIMIT_BYTES = utils.mb_to_bytes(128)",
                                 "DATA_ENTITY_BUCKET_SIZE_LIMIT_BYTES = utils.mb_to_bytes(190)")],                 # L7
    "sn13:s3_validation_ignored": [(MS, "return min(s3_boost, od_component * 2) * s3_cred",
                                    "return min(s3_boost, od_component * 2)")],                                  # L213
}
# Positive control for the mutation runner: a patch that changes no behaviour (a comment) must come out as a SURVIVOR.
CONTROL = {"control:comment_only": [(MS, "# P2P cap: P2P can't exceed S3 + OD", "# P2P cap (comment changed by the control run)")]}


def _setup_paths(a) -> None:
    if a.site:
        import site
        site.addsitedir(os.path.realpath(a.site))
    sys.path.insert(0, a.ic)


def _adapter(a):
    if a.adapter == "port":
        from incentive_ci.adapters.sn13 import SN13
        return SN13()
    from examples.sn13.real.adapter_real import RealSN13, load_sn13
    return RealSN13(load_sn13(a.du), lookup=a.lookup)


def cmd_suite(a) -> int:
    import pytest
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"    # load our plugin once, explicitly, wherever this runs
    inner = _adapter(a)
    calls: list = []

    class Recording:        # records the raw weight vector of every run (shares go through consensus, which quantises to 1/65535)
        name = inner.name

        def weights(self, population, epochs):
            w = inner.weights(population, epochs)
            calls.append(w)
            return w

    adapter = Recording()
    tag = a.tag or f"{a.adapter}-{a.lookup}"
    rows = os.path.join(a.out, f"rows-{tag}.json")
    outcomes: dict = {}
    swapped: list = []

    class Swap:
        def pytest_collection_modifyitems(self, session, config, items):
            for m in {it.module for it in items if getattr(it, "module", None) is not None}:
                if hasattr(m, "SN"):
                    m.SN = adapter
                    swapped.append(m.__name__)
            if len(swapped) != 1 or not items:
                raise pytest.UsageError(f"expected one SN13 test module with an SN adapter, got {swapped} ({len(items)} tests)")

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
    rc = int(pytest.main([os.path.join(a.ic, "examples", "sn13", "test_incentives.py"), "-p", "incentive_ci.pytest_plugin",
                          "-p", "no:cacheprovider", "-q", "--tb=line", "-rfEx", "--ic-json", rows, "--rootdir", a.ic],
                         plugins=[Swap(), Outcomes()]))
    with open(os.path.join(a.out, f"weights-{tag}.json"), "w") as f:
        json.dump(calls, f)
    with open(os.path.join(a.out, f"outcomes-{tag}.json"), "w") as f:
        json.dump({"adapter": getattr(adapter, "name", a.adapter), "rc": rc, "seconds": round(time.time() - t0, 1),
                   "outcomes": outcomes}, f, indent=1)
    if not outcomes:
        print("run_real: 0 tests recorded; failing")
        return 2
    return rc


def _patched_copy(du: str, patches, tmp: str) -> str:
    dst = os.path.join(tmp, "du")
    shutil.copytree(du, dst, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    for root, dirs, files in os.walk(dst):
        os.chmod(root, 0o755)
        for fn in files:
            os.chmod(os.path.join(root, fn), 0o644)
    for rel, old, new in patches:
        p = os.path.join(dst, rel)
        src = open(p, encoding="utf-8").read()
        if src.count(old) != 1:
            raise RuntimeError(f"patch target occurs {src.count(old)} times in {rel}: {old[:60]!r}")
        open(p, "w", encoding="utf-8").write(src.replace(old, new))
    return dst


def cmd_mutants(a) -> int:
    def one(name, patches):
        with tempfile.TemporaryDirectory(prefix="ic-mut-") as tmp:
            env_mut = None
            du = a.du
            if a.adapter == "real" and patches:
                du = _patched_copy(a.du, patches, tmp)
            elif a.adapter == "port" and name and not name.startswith("control:"):
                env_mut = name
            tag = (name or "baseline").replace(":", "_")
            cmd = [sys.executable, "-I", "-u", os.path.abspath(__file__), "--ic", a.ic, "--du", du or "", "--adapter", a.adapter,
                   "--lookup", a.lookup] + (["--site", a.site] if a.site else []) + ["suite", "--out", a.out, "--tag",
                                                                                    f"{a.adapter}-{tag}"]
            env = {k: v for k, v in os.environ.items() if k != "INCENTIVE_CI_MUTATION"}
            if env_mut:
                env["INCENTIVE_CI_MUTATION"] = env_mut
            p = subprocess.run(cmd, env=env, capture_output=True, text=True)
            try:
                res = json.load(open(os.path.join(a.out, f"outcomes-{a.adapter}-{tag}.json")))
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
        if rc == 1 and broke:
            verdict = "caught"
        elif rc in (0, 1) and out:
            verdict = "SURVIVED"
        else:
            verdict = f"ERROR (exit {rc}, {len(out)} tests)"
        if name.startswith("control:"):
            ok = verdict == "SURVIVED"
            print(f"run_real: positive control {name}: {verdict} ({'as expected' if ok else 'UNEXPECTED: the runner is broken'})")
            bad += not ok
        else:
            bad += verdict != "caught"
        report.append({"entry": name, "verdict": verdict, "failed": broke, "fixes_known_issue": fixes,
                       "patch": [{"file": f, "old": o, "new": n} for f, o, n in (patches or [])] if a.adapter == "real" else None})
    with open(os.path.join(a.out, f"mutants-{a.adapter}.json"), "w") as f:
        json.dump({"adapter": a.adapter, "baseline": base, "entries": report}, f, indent=1)
    n = sum(1 for r in report if not r["entry"].startswith("control:"))
    c = sum(1 for r in report if not r["entry"].startswith("control:") and r["verdict"] == "caught")
    print(f"run_real: {c} of {n} mutations caught ({a.adapter})")
    return 1 if bad else 0


def cmd_selfcheck(a) -> int:
    import platform
    from examples.sn13.real.adapter_real import SN13_COMMIT, RealSN13, load_sn13
    sn = load_sn13(a.du)
    import pydantic
    import torch
    print(f"python {platform.python_version()}, torch {torch.__version__}, pydantic {pydantic.VERSION}")
    marker = os.path.join(a.du, ".SN13_COMMIT")
    commit = open(marker).read().strip() if os.path.exists(marker) else "unknown"
    print(f"SN13 checkout commit marker: {commit} ({'matches' if commit == SN13_COMMIT else 'DOES NOT MATCH'} {SN13_COMMIT})")
    for m in ("rewards.miner_scorer", "storage.validator.sqlite_memory_validator_storage", "rewards.data_value_calculator"):
        print(f"imported {m} from {os.path.relpath(sys.modules[m].__file__, sn.root)}")
    # Storage isolation, with a positive control: a run that leaves its connection open must be detected by the next run.
    s1 = sn.Storage()
    r = RealSN13(sn)
    s1.upsert_compressed_miner_index(r._compressed({(2, "x", 1000): 10}), "leftover", 0.0)
    s2 = sn.Storage()
    leak_seen = RealSN13._rows(s2) > 0
    s2.continuous_connection_do_not_reuse.close()
    s1.continuous_connection_do_not_reuse.close()
    from incentive_ci.adapters.sn13 import Honest
    w = r.weights({"a": Honest(bytes=1000, service=10.0)}, 2)            # must start empty and run
    print(f"storage isolation: leftover rows detected while a connection stays open = {leak_seen}; clean run after close = {w['a'] > 0}")
    # The 128 MB bucket limit, on SN13's own path: intake (vali_utils.get_miner_index_from_response = CompressedMinerIndex
    # .model_validate_json) accepts an oversize bucket, the storage keeps it, and read_miner_index raises.
    big = r._compressed({(2, "big", 1000): 200_000_000})
    intake_ok = sn.CompressedMinerIndex.model_validate_json(big.model_dump_json()) is not None
    s3 = sn.Storage()
    try:
        s3.upsert_compressed_miner_index(big, "big", 0.0)
        stored = RealSN13._rows(s3) > 0
        try:
            s3.read_miner_index("big")
            read_raises = False
        except ValueError:
            read_raises = True
    finally:
        s3.continuous_connection_do_not_reuse.close()
    print(f"oversize bucket (200 MB): accepted at intake = {intake_ok}; stored = {stored}; read_miner_index raises = {read_raises}")
    ok = commit == SN13_COMMIT and leak_seen and w["a"] > 0 and intake_ok and stored and read_raises
    print("selfcheck", "OK" if ok else "FAILED")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ic", required=True, help="incentive-ci root (the folder with incentive_ci/ and examples/)")
    ap.add_argument("--du", default="", help="data-universe checkout at 588031c (needed for --adapter real)")
    ap.add_argument("--site", default="", help="extra site-packages dir with torch + pydantic + pytest")
    ap.add_argument("--adapter", choices=("real", "port"), default="real")
    ap.add_argument("--lookup", choices=("unit", "shipped"), default="unit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("suite"); s.add_argument("--out", required=True); s.add_argument("--tag", default="")
    m = sub.add_parser("mutants"); m.add_argument("--out", required=True)
    sub.add_parser("selfcheck")
    a = ap.parse_args(argv)
    a.ic = os.path.realpath(a.ic)
    if a.du:
        a.du = os.path.realpath(a.du)
    if a.adapter == "real" and not a.du:
        ap.error("--adapter real needs --du")
    _setup_paths(a)
    if getattr(a, "out", None):
        os.makedirs(a.out, exist_ok=True)
        a.out = os.path.realpath(a.out)
    return {"suite": cmd_suite, "mutants": cmd_mutants, "selfcheck": cmd_selfcheck}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
