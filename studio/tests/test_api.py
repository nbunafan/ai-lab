from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import unittest
from uuid import uuid4
from fastapi.testclient import TestClient
from studio.api import create_app
from studio.models_engine import LocalModels
from studio.persistence import Store, Conflict


class API(unittest.TestCase):
    def setUp(self):
        folder=Path(__file__).resolve().parents[1]/".local"
        self.db=folder/(uuid4().hex+".sqlite")
        self.app=create_app(self.db,LocalModels(folder/"no-model"))
        self.client=TestClient(self.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        for suffix in ("","-shm","-wal"):
            Path(str(self.db)+suffix).unlink(missing_ok=True)

    def trip(self,body):
        response=self.client.post("/api/journeys",json=body)
        self.assertEqual(response.status_code,200)
        self.assertIn("text/event-stream",response.headers["content-type"])
        return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]

    def test_route_version_chain(self):
        first=self.trip(dict(text="看展览，预算100元"))[-1]
        self.assertTrue(first["plan"]["ok"])
        nxt=self.trip(dict(text="下雨了，预算改成30元，必去青瓷工坊",
                            parent=first["id"],settings=first["settings"]))[-1]
        self.assertFalse(nxt["plan"]["ok"])
        history=self.client.get("/api/journeys").json()
        self.assertEqual(history[0]["parent"],first["id"])
        self.assertEqual(history[1]["settings"]["budget"],100)

    def test_no_orphans(self):
        rows=self.trip(dict(text="看展览",parent="0"*32))
        self.assertIn("不存在",rows[-1]["message"])
        self.assertEqual(self.client.get("/api/journeys").json(),[])

    def test_bad_inputs_do_not_write(self):
        for bad in ({"required":["aa"]},{"pace":"fast"},{"budget":-3},{"start":"25:15"},
                    {"required":["space"],"excluded":["space"]},{"minutes":"240"}):
            self.assertEqual(self.client.post("/api/journeys",json={"text":"出行","settings":bad}).status_code,422)
        self.assertIn("需", self.trip(dict(text="改为15分钟"))[-1]["message"])
        self.assertFalse(self.client.get("/api/journeys").json())
        self.assertEqual(self.client.post("/api/tickets",json={"text":" "}).status_code,422)
        r=self.client.post("/api/tickets",content="x"*13000,headers={"content-type":"application/json"})
        self.assertEqual(r.status_code,413)

    def test_review_and_revision(self):
        row=self.client.post("/api/tickets",json={"text":"怎么修改收货地址，编号99887766"}).json()
        self.assertNotIn("99887766",row["text"])
        url="/api/tickets/"+row["id"]+"/review"
        draft=dict(version=0,action="confirmed",group="SHIP",source="SHIP-02",note="内部核对")
        self.assertEqual(self.client.post(url,json=draft).status_code,200)
        self.assertEqual(self.client.post(url,json=draft).status_code,409)
        self.assertEqual(self.client.post(url,json={**draft,"version":1,"group":"ITEM"}).status_code,422)
        feedback=self.client.get("/api/feedback")
        self.assertNotIn("内部核对",feedback.text)
        self.assertNotIn("修改收货地址",feedback.text)
        self.assertEqual(len(feedback.json()),1)
        self.assertEqual(Store(self.db).queue()[0]["version"],1)

    def test_concurrent_review_is_atomic(self):
        store=Store(self.db)
        ticket=store.add_ticket(dict(text="test",group="PAY",top=[{"id":"PAY-02"}],suggestion=None))
        def save_once(num):
            action=dict(action="escalated",group="PAY",source="PAY-02",note=str(num))
            try:
                return store.decide(ticket["id"],0,action)["version"]
            except Conflict:
                return "conflict"
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(save_once,range(4)))
        self.assertEqual(results.count(1),1)
        self.assertEqual(results.count("conflict"),3)
        self.assertEqual(len(store.feedback()),1)

    def test_manual_review_required(self):
        row=self.client.post("/api/tickets",json={"text":"重复扣款两次怎么查"}).json()
        url="/api/tickets/"+row["id"]+"/review"
        choice=dict(version=0,action="confirmed",group="PAY",source="PAY-02")
        self.assertEqual(self.client.post(url,json=choice).status_code,422)
        self.assertEqual(self.client.post(url,json={**choice,"action":"escalated"}).status_code,200)

    def test_local_access_only(self):
        self.assertEqual(self.client.get("/api/config",headers={"Host":"invalid.example"}).status_code,403)
        self.assertEqual(self.client.get("/api/config",headers={"Origin":"http://invalid.example"}).status_code,403)
        self.assertEqual(self.client.get("/api/config").status_code,200)
        self.assertEqual(self.client.get("/.local/studio.sqlite").status_code,404)
        self.assertEqual(self.client.get("/models/qwen.gguf").status_code,404)
