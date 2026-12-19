import json
import http.client
from itertools import permutations
from pathlib import Path
import sqlite3
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from app import make_server
from build_demo import build
from reviewlab.metrics import Benchmark, ROOT, scores
from reviewlab.store import Reviews, StaleVersion


def review(**kw):
    return dict({"model": "vote", "actual": 5, "predicted": 4,
                 "note": "检查中性与悲伤的混淆", "state": "reviewing", "version": 0}, **kw)


def make_file(suffix=".sqlite"):
    root = ROOT / ".local" / "tests"
    root.mkdir(exist_ok=True, parents=True)
    return root / (uuid4().hex + suffix)


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.data = Benchmark()

    def test_reference(self):
        result = self.data.compare("lgb", "vote")
        self.assertEqual((result["corrected"], result["regressed"], result["net"]), (780, 641, 139))
        self.assertEqual((result["before"]["correct"], result["after"]["correct"]), (3834, 3973))
        self.assertAlmostEqual(result["pp"], 2.02830876988)
        self.assertAlmostEqual(result["after"]["macro_f1"], 0.541146998281)
        self.assertEqual(result["lost"][5][4], 52)

    def test_all_directions(self):
        self.assertEqual(len(self.data.pairs), 21)
        for a, b in permutations(self.data.models, 2):
            with self.subTest(base=a, candidate=b):
                d, rev = self.data.compare(a, b), self.data.compare(b, a)
                self.assertEqual(d["net"], -rev["net"])
                self.assertEqual(d["fixed"], rev["lost"])
                self.assertEqual(d["after"], self.data.metrics[b])
                self.assertEqual(d["before"], self.data.metrics[a])
                self.assertEqual(sum(map(sum, d["after"]["matrix"])), 6853)
                self.assertEqual(d["corrected"] - d["regressed"], d["net"])
                for row, lost in zip(d["after"]["matrix"], d["lost"]):
                    self.assertTrue(all(p >= q for p, q in zip(row, lost)))

    def test_ranking(self):
        group = self.data.top_errors("vote", 1)[0]
        self.assertEqual([group["actual"], group["predicted"], group["count"]], ["sad", "neutral", 263])
        self.assertAlmostEqual(group["share_of_actual"], 263 / 1147)

    def test_invalid_requests(self):
        for bad in ["unknown", "lgb"]:
            with self.assertRaises(ValueError):
                self.data.compare("lgb", bad)
        for limit in [-1, 0, 43, True]:
            with self.assertRaises(ValueError):
                self.data.top_errors("vote", limit)

    def test_validation(self):
        data = json.loads((ROOT / "data/benchmark.json").read_text(encoding="utf-8"))
        file = make_file(".json")
        pair = data["pairs"]["lgb:vote"]
        pair[0] += 1
        file.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "paired counts"):
            Benchmark(file)
        pair[1] -= 1
        file.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "marginal counts"):
            Benchmark(file)

    def test_zero_support(self):
        self.assertEqual(scores([[2, 0], [0, 0]])["macro_f1"], .5)

    def test_offline(self):
        html = build()
        self.assertNotIn('src="app.js"', html)
        self.assertNotIn('href="style.css"', html)
        self.assertEqual(html, (ROOT / "demo.html").read_text(encoding="utf-8"))
        embedded = html.split('id="snapshots">')[1].split('</script>')[0]
        self.assertEqual(len(json.loads(embedded)["comparisons"]), 42)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.path = make_file()
        self.store = Reviews(self.path, Benchmark())

    def test_update_and_reopen(self):
        one = self.store.save(review())
        two = self.store.save(dict(one, state="done"))
        self.assertEqual(two["version"], 2)
        self.assertEqual(Reviews(self.path, Benchmark()).all(), [two])

    def test_stale_version(self):
        self.store.save(review())
        with self.assertRaises(StaleVersion):
            self.store.save(review(note="overwritten"))
        self.assertEqual(self.store.all()[0]["note"], review()["note"])

    def test_concurrent_creation(self):
        def write(i):
            try:
                self.store.save(review(note=f"user {i}"))
                return True
            except StaleVersion:
                return False
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(write, range(8))), 1)

    def test_records_separated_by_model(self):
        self.store.save(review())
        self.store.save(review(model="rf"))
        self.assertEqual(len(self.store.all()), 2)

    def test_invalid_review(self):
        for d in [review(state="unknown"), review(actual=4), review(note="长"*241),
                  review(predicted=-1), review(actual=True), review(version=-1),
                  review(model="unknown"), review(extra="x"), {}, None, review(note=2)]:
            with self.assertRaises(ValueError):
                self.store.save(d)
        self.assertEqual(self.store.all(), [])


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0, make_file())
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(3)

    def send(self, path, body=None, **headers):
        connection = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request("POST" if body is not None else "GET", path, body=body, headers=headers)
            res = connection.getresponse()
            return res.status, res.read()
        finally:
            connection.close()

    def test_get(self):
        self.assertEqual(self.send("/")[0], 200)
        self.assertEqual(json.loads(self.send("/api/info")[1])["failed"], 325)
        self.assertEqual(json.loads(self.send("/api/compare?base=lgb&candidate=vote")[1])["net"], 139)
        self.assertEqual(self.send("/api/compare?base=lgb&candidate=lgb")[0], 400)

    def test_validation_and_conflict(self):
        h = {"Content-Type": "application/json"}
        path = "/api/reviews"
        self.assertEqual(self.send(path, b"[]")[0], 415)
        self.assertEqual(self.send(path, b"{", **h)[0], 400)
        self.assertEqual(self.send(path, b"a"*4097, **h)[0], 413)
        row = json.dumps(review()).encode()
        self.assertEqual(self.send(path, row, **h)[0], 200)
        self.assertEqual(self.send(path, row, **h)[0], 409)
        self.assertEqual(len(json.loads(self.send(path)[1])), 1)

    def test_local_scope(self):
        self.assertEqual(self.send("/api/info", Host="invalid.example")[0], 403)
        self.assertEqual(self.send("/api/info", Origin="https://example.com")[0], 403)
        self.assertEqual(self.send("/data/benchmark.json")[0], 404)
        self.assertEqual(self.send("/.local/reviews.sqlite")[0], 404)


if __name__ == "__main__":
    unittest.main()
