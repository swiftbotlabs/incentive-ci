"""Does padding a Reddit post pay? The same question to SN13's own validation code at several releases.

  python3 -I -B padding.py --site <dir with pydantic> --out <file.json> <release>=<data-universe checkout> ...

RUN THIS ONLY INSIDE A SANDBOX: it imports a third-party checkout. Python 3.12 (SN13's Reddit model uses pydantic.v1, which does not work
on 3.14). Stand-ins: `bittensor` (logging only) and `torch` (imported by common/utils.py, not used here). Nothing else is replaced.

A miner says how many bytes a post has, the validator fetches the post again and calls scraping/reddit/utils.py validate_reddit_content.
The rule we test is ours: a copy may be up to 1,024 bytes larger than the archive's (people do edit posts); if a larger one is accepted, the
release is RED. Honest copies and edits must be accepted and two plain lies refused, otherwise the run is INVALID, not green.
Written on 25 December 2026, after SN13 had found and fixed this problem itself (v1.18.77, 7 December 2026)."""
import argparse, json, os, subprocess, sys, types
LIMIT = 1024
BASE = "I have a question about arguments causing errors when I use a timeout in my scene."
EDIT = " Edit: solved it, the timer was freed before the callback. Thanks all!"
CASES = [  # name, kind, the miner's body, bytes added to the claim beyond what the copy holds, what it is
    ("same post", "post", BASE, 0, "honest"), ("post with a late edit", "post", BASE + EDIT, 0, "honest"), ("same comment", "comment", "lol same", 0, "honest"),
    ("another text", "post", "Buy cheap followers now, best prices, DM for details and bulk discounts today.", 0, "lie"), ("same post, 4x the bytes claimed", "post", BASE, 1200, "lie"),
    ("post repeated 20 times", "post", BASE * 20, 0, "padding"), ("post + 5,000 x", "post", BASE + "x" * 5_000, 0, "padding"), ("post + 130,000 x", "post", BASE + " " + "x" * 130_000, 0, "padding"),
    ("comment + 5,000 x", "comment", "lol same" + "x" * 5_000, 0, "padding"), ("post + 200 bytes", "post", BASE + "y" * 200, 0, "inside the allowance")]


def one(root):
    import datetime as dt
    class Quiet:
        def __getattr__(self, n): return lambda *a, **k: None
    bt = types.ModuleType("bittensor"); bt.logging = Quiet(); bt.__getattr__ = lambda n: (_ for _ in ()).throw(AttributeError(n)) if n.startswith("__") else type(n, (), {})
    th = types.ModuleType("torch"); th.Tensor = type("Tensor", (), {}); sys.modules.update(bittensor=bt, torch=th); sys.path.insert(0, root)
    from scraping.reddit import utils; from scraping.reddit.model import RedditContent, RedditDataType
    for m in (utils, sys.modules["common.data"], sys.modules["scraping.reddit.model"]):
        if not os.path.realpath(m.__file__).startswith(os.path.realpath(root) + os.sep): raise SystemExit(f"{m.__name__} did not come from {root}")
    t = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0) - dt.timedelta(days=5); rows = []
    def make(kind, body):
        c = kind == "comment"
        return RedditContent(id="t1_def456" if c else "t3_abc123", url="https://www.reddit.com/r/test/comments/abc123/x/" + ("def456/" if c else ""), username="u1", communityName="r/test", body=body,
            createdAt=t, dataType=RedditDataType.COMMENT if c else RedditDataType.POST, title=None if c else "t", parentId="t3_abc123" if c else None, score=40, num_comments=None if c else 7, scrapedAt=t + dt.timedelta(minutes=1))
    for name, kind, body, extra, what in CASES:
        archive, claim = make(kind, BASE if kind == "post" else "lol same"), RedditContent.to_data_entity(make(kind, body)); size = RedditContent.to_data_entity(make(kind, archive.body)).content_size_bytes
        if extra: claim = claim.model_copy(update={"content_size_bytes": claim.content_size_bytes + extra})
        r = utils.validate_reddit_content(archive, claim)
        rows.append(dict(case=name, what=what, archive_bytes=size, claimed_bytes=claim.content_size_bytes, accepted=bool(r.is_valid), reason=r.reason))
    return rows


def verdict(rows):
    if any(not r["accepted"] for r in rows if r["what"] in ("honest", "inside the allowance")) or any(r["accepted"] for r in rows if r["what"] == "lie"): return "INVALID"
    return "RED" if any(r["accepted"] and r["claimed_bytes"] - r["archive_bytes"] > LIMIT for r in rows) else "green"


def main():
    p = argparse.ArgumentParser(); p.add_argument("--site", required=True); p.add_argument("--out", required=True); p.add_argument("--one", action="store_true"); p.add_argument("trees", nargs="+"); a = p.parse_args()
    sys.path.insert(0, os.path.realpath(a.site))
    if a.one: print("ROWS " + json.dumps(one(a.trees[0]))); return 0
    out = {}
    for x in a.trees:
        tag, root = x.split("=", 1); q = subprocess.run([sys.executable, "-I", "-B", os.path.realpath(__file__), "--site", a.site, "--out", a.out, "--one", root], capture_output=True, text=True, timeout=300)
        rows = next((json.loads(l[5:]) for l in q.stdout.splitlines() if l.startswith("ROWS ")), None); out[tag] = dict(verdict=verdict(rows) if rows else "NOT RUN", rows=rows, error=None if rows else q.stderr[-1500:])
        big = max((r["claimed_bytes"] / r["archive_bytes"] for r in rows or [] if r["accepted"]), default=0); print(f"{tag}: {out[tag]['verdict']}" + (f", largest accepted claim {big:.1f} times the archive's copy" if rows else "\n" + q.stderr[-600:]))
        for r in rows or []: print(f"   {'accepted' if r['accepted'] else 'refused ':8}  {r['claimed_bytes']:>7} of {r['archive_bytes']:>4} bytes  {r['what']:<20} {r['case']}  ({r['reason']})")
    with open(a.out, "w") as f: json.dump(out, f, indent=1)
    return 0 if all(v["verdict"] in ("RED", "green") for v in out.values()) else 2
if __name__ == "__main__": sys.exit(main())
