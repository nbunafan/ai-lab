"""Known-label decisions, validation-only tuning, and real policy entry points."""
from hashlib import sha256
import json
from pathlib import Path
from unittest import TestCase
from uuid import uuid4

from fastapi.testclient import TestClient
from studio.api import create_app
from studio.models_engine import LocalModels
from studio.review_study import holdout, REPORT, ROOT, digest
from studio.review_policy import (choose, decide, outcome, summarize, validate_settings,
                                  acceptance, METHODS, GROUPS, SCORES, GAPS)

DATA = json.loads(REPORT.read_text("utf8"))
ROWS = DATA["rows"]


def review(key):
    return [r for r in ROWS if r["id"] == key][0]


class Policies(TestCase):
    def test_label_integrity(self):
        labels = holdout()
        self.assertEqual(len(labels), 60)
        self.assertEqual([x["text"] for x in labels], [r["text"] for r in ROWS])
        self.assertEqual([x["card"] for x in labels], [r["expected"] for r in ROWS])
        self.assertEqual(sum(r["manual"] for r in ROWS), 28)
        for file, expected in DATA["spec"]["signatures"].items():
            self.assertEqual(digest(ROOT/file), expected)

    def test_every_decision_and_group(self):
        for key in METHODS:
            result = DATA["methods"][key]
            for group in (*GROUPS, "all"):
                subset = [r for r in ROWS if group == "all" or r["kind"] == group]
                stats = summarize(subset, [r[key] for r in subset])
                self.assertEqual(stats, result["total"] if group == "all" else result["by_kind"][group])
                self.assertEqual(stats["wrong"]+stats["correct"]+stats["held"], len(subset))
            for r in ROWS:
                self.assertTrue(all(isinstance(reason, str) and reason for reason in r[key]))
                self.assertTrue(set(r["guards"]).issubset(r[key]))
                if key in ("single", "dual"):
                    spec = DATA["spec"][key]
                    self.assertEqual(decide(r, spec["minimum"], spec["gap"]), r[key])
            goals = acceptance(result["total"], DATA["methods"]["original"]["total"])
            self.assertEqual(goals, result["goals"])
            self.assertFalse(all(goals.values()))

    def test_delta_only(self):
        changes = [r for r in ROWS if r["original"] != r["no_gap"] and not r["no_gap"]]
        self.assertEqual([r["id"] for r in changes], ["H01", "H02", "H10", "O02"])
        self.assertEqual([outcome(r, r["no_gap"]) for r in changes], ["wrong","wrong","correct","wrong"])
        for row in ROWS:
            self.assertEqual([r for r in row["original"] if r != "前两条证据接近"], row["no_gap"])

    def test_same_total_different_mistakes(self):
        a, b = (DATA["methods"][k]["total"] for k in ("original", "dual"))
        self.assertEqual([a[k] for k in ("correct", "wrong", "held")], [22, 7, 31])
        self.assertEqual([b[k] for k in ("correct", "wrong", "held")], [22, 7, 31])
        self.assertEqual((a["unknown_held"], b["unknown_held"]), (17, 16))
        changed = [r["id"] for r in ROWS if bool(r["original"]) != bool(r["dual"])]
        self.assertEqual(changed, ["H19", "O08"])
        self.assertEqual(review("H09")["expected"], "SHIP-03")
        self.assertEqual(review("H09")["top"][0]["id"], "SHIP-01")
        self.assertEqual(outcome(review("H09"), []), "wrong")

    def test_ties_and_zero_coverage(self):
        row = dict(guards=[], top=[{"fusion": .26, "id":"SHIP-02"}], gap=.025,
                   expected="SHIP-02", manual=False)
        self.assertEqual(decide(row, .26, .025), [])
        self.assertEqual(len(decide(row, .27, .03)), 2)
        self.assertIsNone(summarize([row], [["held"]])["precision"])
        row["guards"] = ["人工核实"]
        self.assertEqual(decide(row, 0, 0), ["人工核实"])

    def test_validation_isolation(self):
        for key in ("single", "dual"):
            self.assertEqual(choose(DATA["validation"], key=="dual"), DATA["spec"][key])
        with self.assertRaises(ValueError):
            validate_settings(ROWS[:27], .26, .025)
        with self.assertRaises(ValueError):
            validate_settings(DATA["validation"], .269, .025)


class PolicyAPI(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = ROOT / ".local" / (uuid4().hex+".sqlite")
        cls.client = TestClient(create_app(cls.db, LocalModels(ROOT/".local"/"absent", use_llm=False)))
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        for suffix in ("", "-wal", "-shm"):
            Path(str(cls.db)+suffix).unlink(missing_ok=True)

    def test_web_assets_and_report(self):
        for path in ("/study/", "/study/study.css", "/study/study.js"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertEqual(self.client.get("/api/review-study").json(), DATA)

    def test_parameters_never_change_the_test_set_or_work_queue(self):
        digest_before = sha256(REPORT.read_bytes()).hexdigest()
        self.assertEqual(len(DATA["grid"]), len(SCORES)*len(GAPS))
        for preset in DATA["grid"]:
            body = {k:preset[k] for k in ("minimum","gap")}
            res = self.client.post("/api/review-study/validate", json=body)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), preset)
            self.assertEqual(res.json()["n"], 27)
        self.assertEqual(sha256(REPORT.read_bytes()).hexdigest(), digest_before)
        self.assertEqual(self.client.get("/api/tickets").json(), [])

    def test_invalid_or_test_payloads(self):
        for body in (dict(minimum=.115,gap=0), dict(minimum=.25,gap=.09),
                     dict(minimum=.26,gap=.025,rows=ROWS[:2]),dict(minimum=.27,gap=0,split="test")):
            self.assertEqual(self.client.post("/api/review-study/validate",json=body).status_code,422)

    def test_prefill_only(self):
        before = self.client.get("/api/tickets").json()
        result = self.client.get("/api/review-study/question/H09")
        self.assertEqual(result.json(), {"id":"H09","text":review("H09")["text"]})
        self.assertEqual(self.client.get("/api/review-study/question/V01").status_code,404)
        self.assertEqual(self.client.get("/api/tickets").json(), before)
