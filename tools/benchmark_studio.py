"""Compare local HTTP latencies and verify conflicting reviews on disposable data.

Run from the repository root with the Studio environment and model files.
The Windows portable package can run this script from its AI-Studio folder too.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
from threading import Barrier
import time
from urllib.error import HTTPError
import urllib.request as http


ROOT = Path.cwd()
REPORT = ROOT / "studio" / "reports" / "evaluation.json"


def summarize(values):
    return {
        "n": len(values),
        "median_ms": round(statistics.median(values), 2),
        "p95_ms": round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 2),
        "sample_ms": [round(x, 2) for x in values],
    }


def post_request(url, content):
    return http.Request(
        url,
        data=json.dumps(content, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json"},
    )


def verify_conflict(client, url):
    """Race four writers with the same id and version. Check the public API and audit."""
    request = post_request(url + "api/tickets", {"text": "收货地址填错了，如何更改？"})
    with client.open(request, timeout=30) as response:
        ident = json.load(response)["id"]
    barrier = Barrier(4, timeout=10)

    def race(i):
        req = post_request(
            url + "api/tickets/" + ident + "/review",
            dict(version=0, action="escalated", group="SHIP", note="review-" + str(i)),
        )
        barrier.wait()
        try:
            with client.open(req, timeout=30) as res:
                assert json.load(res)["version"] == 1
                return res.status
        except HTTPError as err:
            err.close()
            return err.code

    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = sorted(pool.map(race, range(4)))
    assert codes == [200, 409, 409, 409], codes
    with client.open(url + "api/feedback", timeout=15) as response:
        audited = json.load(response)
    assert len(audited) == 1 and audited[0]["version"] == 1 and audited[0]["id"] == ident
    return {"concurrent_post_status": codes, "audit_records": len(audited)}


def get_service(process, client):
    first_line = process.stdout.readline()
    match = re.search(r"http://127\.0\.0\.1:\d+/", first_line)
    if not match:
        raise RuntimeError("No Studio URL. Check that dependencies are installed.")
    url = match.group(0)
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError("Local service stopped")
        try:
            with client.open(url + "api/config", timeout=3) as response:
                return url, json.load(response)
        except OSError:
            time.sleep(.15)
    raise RuntimeError("Startup timeout")


def measure(folder, llm, trips, tickets):
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2", TOKENIZERS_PARALLELISM="false")
    db = folder / ("llm.db" if llm else "rules.db")
    cmd = [sys.executable, "-X", "utf8", "-B", "-m", "studio", "--port", "0", "--db", str(db)]
    if not llm:
        cmd.append("--no-llm")
    process = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                               text=True, encoding="utf-8", errors="replace")
    try:
        client = http.build_opener(http.ProxyHandler({}))
        url, config = get_service(process, client)
        if not config["dense"] or config["llm"] != llm:
            raise RuntimeError("This benchmark needs both local models and CPU inference dependencies.")

        def call(kind, text):
            req = post_request(url + "api/" + kind, {"text": text})
            t0 = time.perf_counter()
            with client.open(req, timeout=60) as response:
                raw = response.read()
            elapsed = (time.perf_counter() - t0) * 1000
            if kind == "journeys":
                assert b"event: result" in raw
                record = json.loads([s[6:] for s in raw.splitlines() if s.startswith(b"data: ")][-1])
                assert bool(record["intent"]["llm"]) == llm and record["plan"]["ok"]
            else:
                assert len(json.loads(raw)["top"]) == 3
            return elapsed

        # One warmup is excluded. Round two submits the same strings in the same order.
        call("journeys", "带孩子体验科学，步调轻松，必去星空剧场。")
        results = {
            "journeys_new": summarize([call("journeys", x) for x in trips]),
            "journeys_repeated": summarize([call("journeys", x) for x in trips]),
        }
        if llm:
            call("tickets", "我刚下单，收货地址填错了，没发货之前怎么修改？")
            results["tickets_new"] = summarize([call("tickets", x) for x in tickets])
            results["tickets_repeated"] = summarize([call("tickets", x) for x in tickets])
            results.update(verify_conflict(client, url))
        return results
    finally:
        if process.poll() is None:
            process.terminate()
        process.communicate(timeout=15)


def main():
    data = json.loads(REPORT.read_text(encoding="utf-8"))
    trips = [r["text"] for r in data["travel"]["rows"]]
    tickets = [r["text"] for r in data["hybrid"]["rows"]]
    assert len(set(trips)) == 14 and len(set(tickets)) == 48
    with tempfile.TemporaryDirectory() as temp:
        result = {
            "bge_and_qwen": measure(Path(temp), True, trips, tickets),
            "bge_and_rules": measure(Path(temp), False, trips, tickets),
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
