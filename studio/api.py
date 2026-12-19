"""Local API serving two small web products on a single trusted origin."""
from contextlib import asynccontextmanager
from dataclasses import asdict
import json
import logging
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .models_engine import LocalModels
from .desk.engine import Desk, redact
from .desk.knowledge import CARDS, BY_ID, TEAMS, VERSION
from .waypoint.catalog import SITES, GATE, INDEX, at, THEMES
from .waypoint.intent import Planner
from .persistence import Store, DEFAULT_DB, ROOT, Conflict, pack
from .review_policy import validate_settings

log=logging.getLogger(__name__)
STATIC=ROOT/"static"


class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True,strict=True)


class Settings(Strict):
    start:str=Field(default="09:30",pattern=r"^[0-9]{2}:[0-9]{2}$")
    minutes:int=Field(default=270,ge=30,le=600)
    budget:int=Field(default=120,ge=0,le=5000)
    pace:Literal["自动","轻松","常规","紧凑"]="自动"
    indoor:bool=False
    required:list[str]=Field(default_factory=list,max_length=10)
    excluded:list[str]=Field(default_factory=list,max_length=10)
    theme:str|None=None

    @model_validator(mode="after")
    def valid(self):
        if self.theme and self.theme not in THEMES:
            raise ValueError("Unknown theme")
        at(self.start)
        need,ban=set(self.required),set(self.excluded)
        if (need|ban)-INDEX.keys() or need & ban:
            raise ValueError("Unknown or conflicting stops")
        return self


class JourneyRequest(Strict):
    text:str=Field(min_length=1,max_length=280)
    settings:Settings=Field(default_factory=Settings)
    parent:str|None=Field(default=None,pattern="^[0-9a-f]{32}$")


class TicketRequest(Strict):
    text:str=Field(min_length=2,max_length=600)


class Trial(Strict):
    minimum:float = Field(ge=0, le=0.28)
    gap:float = Field(ge=0, le=0.04)


class Action(Strict):
    version:int=Field(ge=0,le=1000000)
    action:Literal["confirmed","escalated"]
    group:str
    source:str|None=None
    note:str=Field(default="",max_length=360)

    @model_validator(mode="after")
    def consistent(self):
        if self.group not in TEAMS:
            raise ValueError("Invalid group")
        if self.source and (self.source not in BY_ID or BY_ID[self.source].group!=self.group):
            raise ValueError("Mismatched source")
        if self.action=="confirmed" and not self.source:
            raise ValueError("A confirmed reply needs a source")
        return self


def create_app(db=DEFAULT_DB, models=None):
    @asynccontextmanager
    async def lifespan(app):
        store=Store(db)
        local=models or LocalModels()
        app.state.store=store
        app.state.planner=Planner(local)
        app.state.desk=Desk(local)
        app.state.models=local
        try:
            yield
        finally:
            local.close()

    app=FastAPI(title="WayPoint & TicketDesk",version="1.0.0",lifespan=lifespan,
                docs_url=None,redoc_url=None)

    @app.middleware("http")
    async def local_only(request:Request, call_next):
        origin=request.headers.get("origin")
        host=request.headers.get("host","").lower()
        if (request.url.hostname not in {"127.0.0.1","localhost","testserver"} or
                (origin and origin.lower()!="http://"+host)):
            return JSONResponse({"detail":"仅支持本机同源访问。"},status_code=403)
        if request.method=="POST":
            try:
                size=int(request.headers.get("content-length","-1"))
            except ValueError:
                size=-1
            if not 1<=size<=12800:
                return JSONResponse({"detail":"请求体大小不符合要求。"},status_code=413)
            if request.headers.get("content-type","").split(";")[0].strip()!="application/json":
                return JSONResponse({"detail":"请求需要JSON正文。"},status_code=415)
        response=await call_next(request)
        response.headers.update({
            "X-Content-Type-Options":"nosniff",
            "Cache-Control":"no-store",
            "Content-Security-Policy":"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                      "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"})
        return response

    @app.get("/api/config")
    def config():
        desk=app.state.desk
        return {"sites":[asdict(s) for s in SITES],"gate":asdict(GATE),
                "teams":TEAMS,"cards":[c.export() for c in CARDS],"version":VERSION,
                "dense":desk.encoder is not None,"llm":app.state.models.use_llm,
                "thresholds":asdict(desk.gate),"validation":desk.tuning}

    @app.get("/api/journeys")
    def journeys():
        return app.state.store.history()

    @app.post("/api/journeys")
    def plan(body:JourneyRequest):
        def stream():
            def event(name,info):
                return f"event: {name}\ndata: {pack(info)}\n\n"
            try:
                for name,payload in app.state.planner.events(body.text,body.settings.model_dump()):
                    if name=="result":
                        payload=app.state.store.write_plan(payload,body.parent)
                    yield event(name,payload)
            except (ValueError,KeyError) as err:
                yield event("failure",{"message":str(err.args[0])})
            except Exception:
                log.exception("Planning failed")
                yield event("failure",{"message":"本次规划未完成，请重新检查输入。"})
        return StreamingResponse(stream(),media_type="text/event-stream",
                                 headers={"X-Accel-Buffering":"no"})

    @app.get("/api/tickets")
    def queue():
        return app.state.store.queue()

    @app.post("/api/tickets", status_code=201)
    def triage(body:TicketRequest):
        return app.state.store.add_ticket(app.state.desk.analyze(body.text))

    @app.post("/api/tickets/{uid}/review")
    def review(uid:str,body:Action):
        try:
            decision=body.model_dump(exclude={"version"})
            decision["note"]=redact(body.note)
            decision["kb"]=VERSION
            if body.action=="confirmed":
                if BY_ID[body.source].manual or app.state.store.get_ticket(uid)["sensitive"]:
                    raise HTTPException(422,detail="请将需要专员核实的工单转交人工。")
            return app.state.store.decide(uid,body.version,decision)
        except KeyError:
            raise HTTPException(404,detail="工单不存在。")
        except Conflict as e:
            raise HTTPException(409,detail=str(e))

    @app.get("/api/feedback")
    def feedback():
        return app.state.store.feedback()

    @app.get("/api/benchmark")
    def evaluation():
        path=ROOT/"reports"/"evaluation.json"
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf8"))

    def study_data():
        path = ROOT / "reports" / "review60.json"
        if not path.is_file():
            raise HTTPException(503, detail="尚未生成策略对照数据。")
        return json.loads(path.read_text(encoding="utf8"))

    @app.get("/api/review-study")
    def review_study():
        return study_data()

    @app.post("/api/review-study/validate")
    def study_trial(body:Trial):
        try:
            return validate_settings(study_data()["validation"], body.minimum, body.gap)
        except ValueError:
            raise HTTPException(422, detail="请在验证集参数网格内选择阈值。")

    @app.get("/api/review-study/question/{qid}")
    def study_question(qid:str):
        # A click pre-fills a draft, never sends the ticket or returns the expected label.
        for row in study_data()["rows"]:
            if row["id"] == qid:
                return {"id": qid, "text": row["text"]}
        raise HTTPException(404, detail="示例编号不存在。")

    if (ROOT / "study").is_dir():
        app.mount("/study", StaticFiles(directory=ROOT/"study", html=True), name="study")

    @app.get("/")
    def index():
        if (STATIC/"index.html").is_file():
            return FileResponse(STATIC/"index.html")
        return JSONResponse({"detail":"Run npm ci and npm run build in studio/ui."},status_code=503)
    if (STATIC/"assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC/"assets"), name="assets")
    return app
