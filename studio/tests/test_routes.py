import random
from dataclasses import replace
from itertools import permutations
from pathlib import Path
import unittest
from studio.waypoint.solver import Limits, solve, replay
from studio.waypoint.catalog import INDEX,SITES,GATE,at,walk
from studio.waypoint.intent import Planner,read_limits
from studio.models_engine import LocalModels

SETTINGS=dict(start="09:00",minutes=270,budget=100,indoor=False,pace="自动",required=[],excluded=[])
BASE=Limits(at("09:00"),270,100,"常规",False,(),())
PRIZES={k:i+1 for i,k in enumerate(INDEX)}


class SolverChecks(unittest.TestCase):
    def test_short_catalogs_against_permutations(self):
        rng=random.Random(42)
        for run in range(36):
            sample=rng.sample(SITES,5)
            cat={s.id:s for s in sample}
            required=(sample[0].id,) if run%3==0 else ()
            excluded=(sample[-1].id,) if run%5==0 else ()
            limits=Limits(rng.randint(460,890),rng.randint(75,385),rng.randint(20,186),
                          ("常规","轻松","紧凑")[run%3],run%4==0,required,excluded)
            weights={s.id:rng.randint(10,120) for s in sample}
            best=None
            for size in range(1,6):
                for path in permutations(cat,size):
                    try:
                        schedule=replay(path,limits,cat)
                    except ValueError:
                        continue
                    merit=(sum(weights[k] for k in path),-schedule["total"],-schedule["price"])
                    best=merit if best is None else max(merit,best)
            actual=solve(limits,weights,cat)
            self.assertEqual(actual["ok"],best is not None,run)
            if best:
                self.assertEqual((actual["score"],-actual["total"],-actual["price"]),best,run)

    def test_return_trip_is_mandatory(self):
        site=INDEX["garden"]
        result=replay(["garden"],BASE)
        solo={site.id:site}
        self.assertFalse(solve(replace(BASE,minutes=result["total"]-1),PRIZES,solo)["ok"])
        self.assertTrue(solve(replace(BASE,minutes=result["total"]),PRIZES,solo)["ok"])

    def test_early_arrivals_wait_and_late_ones_fail(self):
        r=replay(["pottery"],BASE)
        self.assertEqual(r["stops"][0]["entry"],"10:00")
        self.assertGreater(r["wait"],0)
        with self.assertRaises(ValueError):
            replay(["market"],replace(BASE,start=850))

    def test_zero_budget(self):
        answer=solve(replace(BASE,budget=0),PRIZES)
        self.assertTrue(answer["ok"])
        self.assertEqual(answer["price"],0)

    def test_infeasible_must_visits(self):
        x=solve(replace(BASE,budget=30,required=("pottery",)),PRIZES)
        self.assertFalse(x["ok"])
        self.assertIn("38元",x["reason"])
        self.assertFalse(solve(replace(BASE,indoor=True,required=("park",)),PRIZES)["ok"])

    def test_replay_rejects_repeats_and_conflicts(self):
        with self.assertRaises(ValueError):
            replay(["garden","garden"],BASE)
        with self.assertRaises(ValueError):
            replay(["garden"],replace(BASE,excluded=("garden",)))

    def test_natural_language(self):
        x,changes=read_limits("预算八十元，九点半出发，两个小时半，雨天必去星空剧场。",SETTINGS,"常规")
        self.assertEqual((x.start,x.minutes,x.budget,x.indoor,x.required),(570,150,80,True,("space",)))
        self.assertEqual(read_limits("只逛1.5小时",SETTINGS,"常规")[0].minutes,90)
        self.assertEqual(read_limits("改成2小时15分钟",SETTINGS,"常规")[0].minutes,135)
        self.assertEqual(read_limits("下午两点出发",SETTINGS,"常规")[0].start,840)

    def test_replan_inherits_and_can_remove_lock(self):
        base=dict(SETTINGS,required=["space"],indoor=True,theme="亲子")
        x,_=read_limits("雨停了，不去星空剧场，保留湖畔书屋",base,"轻松")
        self.assertEqual((x.indoor,x.required,x.excluded),(False,("library",),("space",)))

    def test_rule_fallback(self):
        p=Planner(LocalModels(Path(__file__).parent/"absent"))
        out=list(p.events("带小朋友慢慢逛，4小时，预算100元，必去星空剧场",SETTINGS))
        self.assertEqual([k for k,v in out],["stage"]*4+["result"])
        result=out[-1][1]
        self.assertTrue(result["plan"]["ok"])
        self.assertIn("space",[s["id"] for s in result["plan"]["stops"]])
        self.assertEqual(result["settings"]["pace"],"轻松")
        self.assertIsNone(result["intent"]["llm"])
