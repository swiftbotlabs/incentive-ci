"""The published mainnet table, recomputed offline from the stored inputs (examples/mainnet/). A miss has to stay a miss."""
import contextlib, gzip, http.client, http.server, io, json, os, tempfile, threading, unittest
from unittest import mock

from incentive_ci import epoch as E

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "mainnet")
LIST = json.load(open(os.path.join(H, "LIST.json")))["netuids"]
inputs = lambda n: json.load(gzip.open(os.path.join(H, "inputs", f"{n}.json.gz"), "rt"))
result = lambda n: json.load(open(os.path.join(H, "results", f"{n}.json")))


class MainnetEpochs(unittest.TestCase):
    def test_every_listed_subnet_has_its_published_result(self):
        for n in LIST:
            c, r = E.compare(inputs(n)), result(n)
            self.assertEqual(c["verdict"], r["verdict"], n); self.assertAlmostEqual(c["max_diff"], r["max_diff"], delta=1e-9, msg=n)

    def test_the_only_miss_is_51(self):
        self.assertEqual([n for n in LIST if result(n)["verdict"] != "match"], [51])

    def test_a_wrong_input_is_noticed(self):
        d = inputs(13); u = max(d["weights"], key=lambda i: d["stake"][int(i)]); d["stake"][int(u)] = 0      # the largest validator goes missing
        self.assertEqual(E.compare(d)["verdict"], "miss")

    def test_idle_and_small_validators_carry_no_stake(self):
        d = inputs(13); n = len(E.rows_and_stakes(d)[0]); u = int(next(i for i in d["weights"] if d["validator_permit"][int(i)] and int(i) != d["owner_uid"]))
        self.assertEqual(len(E.rows_and_stakes({**d, "last_update": [0 if i == u else x for i, x in enumerate(d["last_update"])]})[0]), n - 1)
        self.assertEqual(len(E.rows_and_stakes({**d, "stake": [1.0 if i == u else x for i, x in enumerate(d["stake"])]})[0]), n - 1)

    def test_no_vote_for_a_miner_newer_than_the_oldest_waiting_vote(self):
        d = inputs(13); v = max((i for i in d["weights"] if int(i) != d["owner_uid"]), key=lambda i: d["stake"][int(i)]); u = max(dict(map(tuple, d["weights"][v])), key=lambda j: j != d["owner_uid"])
        d["registered_at"][u] = d["last_update"][int(v)] - 10; d["waiting_since"] = {**d.get("waiting_since", {}), v: d["last_update"][int(v)] - 5}; share = lambda x: E.compare(x)["shares"].get(u, 0)
        self.assertGreater(share(d), 0); d["waiting_since"][v] = d["registered_at"][u]; self.assertEqual(share(d), 0)      # the largest validator's vote is gone, so is the median

    def screen(self, d, *args, **kw):
        out, err = io.StringIO(), io.StringIO()
        def read(node, n, block): node.say("reading"); return d
        with mock.patch.object(E, "read", read), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err): rc = E.main(13, *args, **kw)
        return rc, out.getvalue(), err.getvalue()

    def test_what_a_first_time_user_sees(self):
        rc, out, err = self.screen(inputs(13)); self.assertEqual(rc, 0); self.assertIn("reading", err); self.assertNotIn("reading", out)      # status lines never mix with the result
        for text in ("match: largest difference", "3 steps of 1/65535", "node: " + E.ARCHIVE): self.assertIn(text, out)
        self.assertNotIn("steps off", out); rc, out, _ = self.screen(inputs(13), url="http://mine", verbose=True); self.assertIn("node: http://mine", out)
        rows = [l.split() for l in out.split("steps off\n")[1].splitlines()]; c = E.compare(inputs(13))
        self.assertEqual((len(rows), int(rows[0][0])), (5, c["uid"])); self.assertAlmostEqual(abs(float(rows[0][3])) / 65535, c["max_diff"], delta=1e-7)
        self.assertEqual(self.screen(inputs(51))[0], 1)

    def test_json_starts_with_the_result(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "e.json"); self.screen(inputs(51), out=p); d = json.load(open(p)); c = E.compare(inputs(51))
        self.assertEqual((d["verdict"], d["max_diff"], d["max_diff_uid"], d["limit"]), ("miss", c["max_diff"], c["uid"], E.TOL)); self.assertEqual(E.compare(d)["max_diff"], c["max_diff"])      # still a full input

    def test_one_connection_for_all_requests_and_a_new_one_when_it_was_closed(self):
        seen = []
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"])); seen.append(self.client_address); b = b'{"result": 7}'
                self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
                if len(seen) == 3: self.close_connection = True      # hangs up without saying so, like a node with an idle limit
            def log_message(self, *a): pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with mock.patch.object(http.client, "HTTPSConnection", http.client.HTTPConnection), mock.patch.object(E.urllib.request, "getproxies", return_value={}):
                n = E.Node(f"https://127.0.0.1:{srv.server_port}", pause=0); said = []; n.say = said.append
                self.assertEqual([n.rpc("x", []) for _ in range(5)], [7] * 5)
                n.con.close()
        finally: srv.shutdown(); srv.server_close()
        self.assertEqual((len(seen), len(set(seen)), said), (5, 2, []))

    def test_network_option(self):
        from incentive_ci.cli import main
        for args, url in (([], E.ARCHIVE), (["--network", "test"], "https://test.finney.opentensor.ai"), (["--network", "test", "--url", "http://x"], "http://x")):
            with mock.patch.object(E, "main", return_value=0) as m: main(["epoch", "--netuid", "13", *args]); self.assertEqual(m.call_args[0][2], url)



class EmissionShare(unittest.TestCase):
    def test_the_rule_changed_with_runtime_506(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("emission_compare", os.path.join(H, "emission", "compare.py")); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        C = [m.compare(d) for d in m.load()]; self.assertEqual(len(C), 12); text = open(os.path.join(H, "emission", "README.md"), encoding="utf-8").read()
        for c in C:
            before = c["runtime"] < 506
            self.assertEqual(c["older rule"] < c["price alone"], before, c); self.assertEqual(c["their share"] < 1e-6, before, c)
            self.assertLess(min(c["older rule"], c["price alone"]), 0.015); self.assertIn(f"| {c['block']} | {c['runtime']} | {c['older rule']:.2%} | {c['price alone']:.2%} | {c['subnets']} | {c['their share']:.2%} |", text)


if __name__ == "__main__":
    unittest.main()
