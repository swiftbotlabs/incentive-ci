"""Replay REAL changes: run today's incentive suite on Synth's own scoring code at each commit that touched it, oldest first.

RUN THIS ONLY INSIDE A SANDBOX (it executes a third-party checkout at several commits). `--checkouts` holds one directory per commit,
named by its short hash, made outside the sandbox with `git archive <commit>`; `--commits` is a JSON list of {"commit", "date", "subject"}.

  python -I -B -u replay.py --ic <incentive-ci root> --checkouts <dir> --commits <json> [--site <deps>] --out <dir>

Writes replay.json and replay.md. Each commit is one subprocess of run_real.py. A commit is `green` (every test as on the pinned
commit), `red` (named tests fail) or `not run` (the adapter could not call that commit's code; this is never counted as green).
What it can show: the suite was written from the rules at the pinned commit, so a red commit means "these tests would have failed on
that code", not that we would have thought of the test at the time. Exit 0 if every commit ran, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys


def verdict(rc: int, outcomes: dict, expected: int):
    """-> (result, failed tests, known issues that pass at this commit)"""
    if rc not in (0, 1) or len(outcomes) != expected:
        return "not run", [], []
    failed = sorted(t for t, o in outcomes.items() if o not in ("passed", "xfailed", "xpassed-strict"))
    gone = sorted(t for t, o in outcomes.items() if o == "xpassed-strict")
    return ("red" if failed or gone else "green"), failed, gone


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ic", required=True)
    ap.add_argument("--checkouts", required=True)
    ap.add_argument("--commits", required=True)
    ap.add_argument("--site", default="")
    ap.add_argument("--tests", type=int, default=8, help="how many tests the suite has; a run with another number does not count")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_real.py")
    res, bad = [], 0
    for c in json.load(open(a.commits)):
        tag = "replay-" + c["commit"]
        path = os.path.join(a.out, f"outcomes-{tag}.json")
        if os.path.exists(path):
            os.remove(path)                                        # never read an earlier run's result
        cmd = [sys.executable, "-I", "-B", "-u", runner, "--ic", a.ic, "--synth", os.path.join(a.checkouts, c["commit"]), "--history",
               "--tag", tag, "--out", a.out] + (["--site", a.site] if a.site else []) + ["suite"]
        p = subprocess.run(cmd, capture_output=True, text=True)
        with open(os.path.join(a.out, f"{tag}.log"), "w") as f:
            f.write(p.stdout + p.stderr)
        outcomes = json.load(open(path))["outcomes"] if os.path.exists(path) else {}
        what, failed, gone = verdict(p.returncode, outcomes, a.tests)
        bad += what == "not run"
        res.append({**c, "result": what, "failed": failed, "known_issue_absent": gone, "rc": p.returncode, "tests": len(outcomes)})
        print(f"replay: {c['commit']} {c['date']} {what} {', '.join(failed + gone)}", flush=True)
    with open(os.path.join(a.out, "replay.json"), "w") as f:
        json.dump(res, f, indent=1)
    lines = ["| commit | date | change | result | tests that failed |", "|---|---|---|---|---|"]
    for r in res:
        what = ", ".join(f"`{t}`" for t in r["failed"]) or "none"
        if r["known_issue_absent"]:
            what += "; known issue absent here: " + ", ".join(f"`{t}`" for t in r["known_issue_absent"])
        lines.append(f"| `{r['commit']}` | {r['date']} | {r['subject'].replace('|', '/')} | {r['result']} | {what} |")
    with open(os.path.join(a.out, "replay.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"replay: {len(res)} commits, {sum(r['result'] == 'red' for r in res)} red, "
          f"{sum(r['result'] == 'green' for r in res)} green, {bad} not run")
    return 1 if bad or not res else 0


if __name__ == "__main__":
    sys.exit(main())
